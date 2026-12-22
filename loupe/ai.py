"""CLIP ViT-L/14: image and text embeddings for relevance, examples and look-alike duplicates.

Runs on ONNX Runtime with DirectML, so any graphics card works (NVIDIA, AMD, Intel) and a PC without one uses the processor.
"""
import hashlib
import os
import shutil
import threading
import time
import urllib.error
import urllib.request

import numpy as np
from PIL import Image

from .english import readings
from .store import APP, MODEL_DIR
from .tokens import Tokens

LOCAL = MODEL_DIR
REV = "c307790166907339eed5a9a53a249af534102536"
HOSTS = [f"https://{h}/Xenova/clip-vit-large-patch14/resolve/{REV}/" for h in ("huggingface.co", "hf-mirror.com")]
FILES = {  # name: (bytes, SHA-256). Same weights as openai/clip-vit-large-patch14, half precision.
    "tokenizer.json": (2224081, "72ed5c96db5729294468543e4bc75fce14ca63f58e37300290189ba1c1e52b85"),
    "onnx/text_model_fp16.onnx": (247784246, "643d385d6adbc4b9067f3f94384cc63a8409accb1bfd414496d17df84b161032"),
    "onnx/vision_model_fp16.onnx": (608690866, "6e6b9e280b73bdc432b6c3b1c05f33596bbe5570f6825f1174eaa207fc1d22dc"),
}
TOTAL = sum(n for n, _ in FILES.values())
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)


def missing():
    """Files of the model that are not here yet. A finished file has its real name only after its checksum was right."""
    return [f for f, (n, _) in FILES.items() if not (LOCAL / f).is_file() or (LOCAL / f).stat().st_size != n]


def fetch_model(progress, stop=lambda: False, hosts=None, tries=8):
    """Downloads what is missing. Goes on where it stopped, checks every file, and tries the second address when the first fails."""
    hosts = hosts or HOSTS
    todo = missing()
    have = TOTAL - sum(FILES[f][0] for f in todo)
    need = sum(FILES[f][0] for f in todo)
    LOCAL.mkdir(parents=True, exist_ok=True)
    if todo and shutil.disk_usage(LOCAL).free < need + 300 * 1048576:
        raise OSError(f"The matching model needs {need // 1048576 + 300} MB of free space on the drive of {LOCAL}")
    for f in todo:
        size, sha = FILES[f]
        out, part = LOCAL / f, LOCAL / (f + ".part")
        out.parent.mkdir(parents=True, exist_ok=True)
        fails = 0
        while True:
            got = part.stat().st_size if part.exists() else 0
            if got > size:
                part.unlink()
                got = 0
            try:
                if got < size:
                    head = {"User-Agent": "Loupe"}
                    if got:
                        head["Range"] = f"bytes={got}-"
                    with urllib.request.urlopen(urllib.request.Request(hosts[fails % len(hosts)] + f, headers=head), timeout=30) as r:
                        if got and r.status != 206:
                            got = 0
                        with open(part, "ab" if got else "wb") as fh:
                            while b := r.read(1 << 18):
                                if stop():
                                    return False
                                got += len(b)
                                if got > size:
                                    raise ValueError("more data than expected")
                                fh.write(b)
                                progress(have + got, TOTAL)
                if got < size:
                    raise OSError("the connection ended too early")
                h = hashlib.sha256()
                with open(part, "rb") as fh:
                    while b := fh.read(1 << 20):
                        h.update(b)
                if h.hexdigest() != sha:
                    part.unlink()
                    raise ValueError("the downloaded file was damaged")
                os.replace(part, out)
                have += size
                break
            except (OSError, ValueError, urllib.error.URLError) as e:
                fails += 1
                if fails >= tries or stop():
                    raise
                print(f"model download: {type(e).__name__}: {e}, trying again", flush=True)
                time.sleep(min(20, 1.5 ** fails))
    return True


def prepare(im):
    """Pixels the way the model was trained: shortest side 224, the middle square, its own mean and spread."""
    im = im if im.mode == "RGB" else im.convert("RGB")
    w, h = im.size
    k = 224 / min(w, h)
    im = im.resize((224, max(224, int(h * k))) if w <= h else (max(224, int(w * k)), 224), Image.BICUBIC)
    w, h = im.size
    x, y = (w - 224) // 2, (h - 224) // 2
    return ((np.asarray(im.crop((x, y, x + 224, y + 224)), np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)


PROBE = "a photo of a red car"  # look.npz has the right answer


def probe_picture():
    """A picture made by arithmetic, to check that this PC's graphics driver gives the right answer."""
    y, x = np.mgrid[0:224, 0:224]
    return Image.fromarray(np.stack([(x * 5 + y) % 256, (x * y // 30) % 256, ((x // 28 + y // 28) % 2) * 255], -1).astype(np.uint8))


class Clip:
    def __init__(self, on_status=None):
        self.status, self.detail, self.device = "off", "", "cpu"
        self.done = self.total = 0      # bytes of the first download, 0 when there is none
        self.vis = self.txt = self.tokens = None
        self.batch, self.words_on = 16, "cpu"
        self.closing = False
        self._lock, self._slock = threading.Lock(), threading.Lock()
        self._tlock = self._lock  # words and pictures take turns: DirectML crashes the program when both run at the same moment
        self._on_status = on_status or (lambda s, d: None)
        self._text_cache = {}

    def _set(self, status, detail=""):
        self.status, self.detail = status, detail
        self._on_status(status, detail)

    def view(self):
        return {"status": self.status, "detail": self.detail, "done": self.done, "total": self.total}

    def start(self):
        with self._slock:
            if self.status in ("loading", "ready"):
                return
            self.status = "loading"
        self._set("loading", "Loading the matching model")
        threading.Thread(target=self._load, daemon=True).start()

    def _progress(self, done, total):
        now = time.monotonic()
        self.done, self.total = done, total
        if now - getattr(self, "_told", 0) > 0.4:
            self._told = now
            self._set("loading", "Getting the matching model (only the first time)")

    def _session(self, name, gpu):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        if gpu:
            o.enable_mem_pattern = False
            how = [("DmlExecutionProvider", {"performance_preference": "high_performance", "device_filter": "gpu"})]
        else:  # the full optimiser cannot read half precision files on the processor; the basic one gives the same scores
            o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            o.add_session_config_entry("session.intra_op.allow_spinning", "0")
            how = ["CPUExecutionProvider"]
        return ort.InferenceSession(str(LOCAL / name), o, providers=how)

    def _open_pictures(self):
        want = np.load(APP / "look.npz")["probe"]
        import onnxruntime as ort
        if "DmlExecutionProvider" in ort.get_available_providers() and os.environ.get("LOUPE_CPU") != "1":
            try:
                self.vis, self.device = self._session("onnx/vision_model_fp16.onnx", True), "gpu"
                if self.vis.get_providers()[0] != "DmlExecutionProvider":
                    raise RuntimeError("no graphics card that can do this")
                got = self._run_pictures([probe_picture()])[0]
                if not float(got @ want) > 0.995:  # also catches NaN
                    raise RuntimeError("the graphics driver gave a wrong answer")
                return
            except Exception as e:
                print(f"matching on the graphics card is not possible, using the processor: {e}", flush=True)
        self.vis, self.device, self.batch = None, "cpu", 4
        self.vis = self._session("onnx/vision_model_fp16.onnx", False)

    def _open_words(self):
        """On the graphics card this is several times faster, and the processor would need 1 GB of memory more."""
        if self.device == "gpu":
            try:
                self.txt, self.words_on = self._session("onnx/text_model_fp16.onnx", True), "gpu"
                if not float(self._run_words([PROBE])[0] @ np.load(APP / "look.npz")["words"]) > 0.995:
                    raise RuntimeError("the graphics driver gave a wrong answer")
                return
            except Exception as e:
                print(f"reading words on the graphics card is not possible, using the processor: {e}", flush=True)
        self.txt = None
        self.txt, self.words_on = self._session("onnx/text_model_fp16.onnx", False), "cpu"

    def _run_words(self, texts):
        out = self._norm(np.concatenate([self.txt.run(["text_embeds"], {"input_ids": np.array([self.tokens(t)], np.int64)})[0] for t in texts]))
        if not np.isfinite(out).all():
            raise RuntimeError("not a number")
        return out

    def _load(self):
        try:
            if missing():
                if not fetch_model(self._progress, lambda: self.closing):
                    return
            self.done = self.total = 0
            self._set("loading", "Loading the matching model")
            self.tokens = Tokens(LOCAL / "tokenizer.json")
            with self._lock:
                self._open_pictures()
            with self._tlock:
                self._open_words()
            self._set("ready", "GPU" if self.device == "gpu" else "CPU")
            for old in ("fp16", "fp32"):  # the copy that versions up to 0.3 kept for PyTorch
                if (LOCAL / old / "done").is_file():
                    shutil.rmtree(LOCAL / old, ignore_errors=True)
        except Exception as e:
            self.vis = None
            self.done = self.total = 0
            print(f"matching model: {type(e).__name__}: {e}", flush=True)
            self._set("failed", f"{type(e).__name__}: {str(e)[:200]}")

    @property
    def ready(self):
        return self.status == "ready"

    @staticmethod
    def _norm(a):
        a = np.asarray(a, np.float32)
        return a / np.linalg.norm(a, axis=-1, keepdims=True)

    def _run_pictures(self, imgs):
        x = np.stack([prepare(i) for i in imgs])
        return self._norm(self.vis.run(["image_embeds"], {"pixel_values": x})[0])

    def image_emb(self, imgs):
        out, k = [], 0
        while k < len(imgs):
            with self._lock:  # one batch at a time, so a search and the PC pictures take turns
                try:
                    e = self._run_pictures(imgs[k:k + self.batch])
                    if not np.isfinite(e).all():
                        raise RuntimeError("not a number")
                except Exception as err:
                    if self.device != "gpu":
                        raise
                    print(f"graphics card failed with {self.batch} pictures: {err}", flush=True)
                    if self.batch > 2:  # most often its memory is full
                        self.batch //= 2
                        continue
                    self.device, self.batch = "cpu", 4
                    self.vis = self._session("onnx/vision_model_fp16.onnx", False)
                    self._set("ready", "CPU")
                    continue
            out.append(e)
            k += len(e)
        return np.concatenate(out)

    def text_emb(self, texts):
        key = tuple(texts)
        with self._tlock:
            if key not in self._text_cache:
                if len(self._text_cache) > 500:
                    self._text_cache.clear()
                try:
                    self._text_cache[key] = self._run_words(texts)
                except Exception as e:
                    if self.words_on != "gpu":
                        raise
                    print(f"graphics card failed with words: {e}", flush=True)
                    self.txt = None
                    self.txt, self.words_on = self._session("onnx/text_model_fp16.onnx", False), "cpu"
                    self._text_cache[key] = self._run_words(texts)
            return self._text_cache[key]


JUNK = ["a screenshot of a website", "a page of text", "a logo on a plain background", "an advertisement banner with text",
        "a blank placeholder image", "a meme with big text", "a screenshot of a phone app", "a document scan", "an icon"]


# Stock previews carry watermarks. Measured in tests/watermark_check.py (56 watermarked, 80 clean):
# a margin over +0.02 catches about 43% of watermarked previews and dropped none of the clean ones.
WM = ["a stock photo with a watermark across it", "an image covered by a transparent watermark logo",
      "a preview image with repeated watermark text"]
WM_OK = ["a photo", "a clean photograph", "an image"]


class Judge:
    """Decides relevance for one run. Thresholds were measured, see tests/calibrate.py."""
    LIKE = {"loose": 0.55, "normal": 0.62, "strict": 0.70}   # image-image cosine to the liked examples
    FLOOR = {"loose": 0.14, "normal": 0.165, "strict": 0.20}  # image-text cosine to the query
    SAME = 0.95                                              # image-image cosine treated as the same picture
    WM_CUT = 0.02
    TEXT_MARGIN = 0.045  # query-named text-page prompt beating the query by this much = a text page (tests/junk_margin.py)

    def __init__(self, clip, query, without=(), pos=None, neg=None, strictness="normal", skip_wm=False, english=""):
        self.clip = clip
        self.twm = clip.text_emb(WM) if skip_wm else None
        self.twm_ok = clip.text_emb(WM_OK) if skip_wm else None
        self.strict = strictness if strictness in self.LIKE else "normal"
        self.tq = None
        if query:
            # The model learned from English. Words in another language are judged by their own text and by the English
            # translation, whichever fits better, so a poor translation can never make a search worse.
            rows = []
            for q in readings(query, english):
                t = clip.text_emb([f"a photo of {q}", q, f"an image of {q}", f"art of {q}"]).mean(axis=0)
                rows.append(t / np.linalg.norm(t))
            self.tq = np.stack(rows)
        # CLIP reads printed words, so a text page that says the query scores as on topic: junk that names the query wins there.
        query = english or query
        qjunk = [f"a page of text about {query}", f"an article about {query} with paragraphs of text",
                 f"a screenshot of a website about {query}", f"a logo that says {query}"] if query else []
        self.tqj = clip.text_emb(qjunk) if qjunk else None
        junk = JUNK + [w for w in without if w]
        self.n_junk = len(JUNK)
        self.tj = clip.text_emb(junk)
        self.n_without = len([w for w in without if w])
        self.pos = None
        if pos is not None and len(pos):
            c = np.asarray(pos, np.float32).mean(axis=0)
            self.pos = c / np.linalg.norm(c)
            self.pos_each = np.asarray(pos, np.float32)
        self.neg = np.asarray(neg, np.float32) if neg is not None and len(neg) else None

    def judge(self, e):
        """Returns (ok, reason, score). e is a normalised embedding.

        Words and examples add up: an image must match the words (when there are words) AND look like the liked
        examples (when there are any). Examples never replace the word check.
        """
        sj = self.tj @ e
        sq = None
        if self.tq is not None:
            sq = float((self.tq @ e).max())
            if sq < self.FLOOR[self.strict]:
                return False, "off_topic", sq
            if float(sj[:self.n_junk].max()) > sq + 0.01:
                return False, "off_topic", sq
            if self.tqj is not None and float((self.tqj @ e).max()) - sq > self.TEXT_MARGIN:
                return False, "off_topic", sq
            if self.n_without and float(sj[self.n_junk:].max()) > sq + 0.01:
                return False, "without_word", sq
        elif self.n_without and float(sj[self.n_junk:].max()) > 0.22:
            return False, "without_word", 0.0
        sp = None
        if self.pos is not None:
            sp = float(max(self.pos @ e, (self.pos_each @ e).max()))
            if sp < self.LIKE[self.strict]:
                return False, "off_topic", sp
        if self.neg is not None:
            sn = float((self.neg @ e).max())
            if (sp is not None and sn > sp) or (sp is None and sn > self.LIKE[self.strict] + 0.08):
                return False, "unlike_example", sn
        score = (sq if sq is not None else 0.0) * 4 + (sp if sp is not None else 0.0)
        if self.twm is not None and float((self.twm @ e).max()) - float((self.twm_ok @ e).max()) > self.WM_CUT:
            return False, "watermarked", score
        return True, "", score


_LOOK = None
_LOOK_ERR = ""


def load_aesthetic():
    """The look score: one weight vector and a bias, worked out once from the LAION predictor (its layers are all linear)."""
    global _LOOK, _LOOK_ERR
    if _LOOK is None and not _LOOK_ERR:
        try:
            d = np.load(APP / "look.npz")
            _LOOK = (d["v"], float(d["b"]))
        except Exception as e:
            _LOOK_ERR = f"{type(e).__name__}: {e}"
    return _LOOK is not None


def aes_error():
    return _LOOK_ERR


def aesthetic(embs):
    """LAION improved aesthetic predictor (Apache-2.0) on normalised CLIP ViT-L/14 embeddings: about 1 to 10, higher looks better."""
    if not load_aesthetic():
        raise RuntimeError(_LOOK_ERR)
    v, b = _LOOK
    return np.asarray(embs, np.float32) @ v + b
