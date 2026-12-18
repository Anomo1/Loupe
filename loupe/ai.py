"""CLIP ViT-L/14: image and text embeddings for relevance, examples and look-alike duplicates."""
import os
import shutil
import threading

import numpy as np

MODEL = "openai/clip-vit-large-patch14"
from .store import HOME
LOCAL = HOME / "data" / "model"  # shared by test data folders too


class Clip:
    def __init__(self, on_status=None):
        self.status = "off"
        self.detail = ""
        self.model = None
        self.proc = None
        self.device = "cpu"
        self._lock = threading.Lock()
        self._on_status = on_status or (lambda s, d: None)
        self._text_cache = {}

    def _set(self, status, detail=""):
        self.status, self.detail = status, detail
        self._on_status(status, detail)

    def start(self):
        if self.status in ("loading", "ready"):
            return
        self._set("loading", "Loading the matching model")
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            if any((LOCAL / d / "done").exists() for d in ("fp16", "fp32")):
                os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the local copy needs no network
            import torch
            from transformers import CLIPModel, CLIPProcessor
            cuda = torch.cuda.is_available()
            self.device = "cuda" if cuda else "cpu"
            self._set("loading", "Loading the matching model" + (" on the GPU" if cuda else " on the CPU (slower)"))
            local = LOCAL / ("fp16" if cuda else "fp32")
            dtype = torch.float16 if cuda else torch.float32
            model = None
            if (local / "done").exists():
                try:
                    model = CLIPModel.from_pretrained(str(local), dtype=dtype, attn_implementation="sdpa")
                    self.proc = CLIPProcessor.from_pretrained(str(local))
                except Exception as e:  # a broken copy: drop it and load the original again
                    print(f"local model copy failed, reloading: {e}", flush=True)
                    shutil.rmtree(local, ignore_errors=True)
                    model = None
            if model is None:
                self._set("loading", "Getting the matching model (1.7 GB, only the first time)")
                os.environ.pop("HF_HUB_OFFLINE", None)
                model = CLIPModel.from_pretrained(MODEL, dtype=dtype, attn_implementation="sdpa")
                self.proc = CLIPProcessor.from_pretrained(MODEL)
                try:  # a half-size copy on the app's own drive loads faster next time; marked done only when complete
                    tmp = local.with_name(local.name + ".part")
                    shutil.rmtree(tmp, ignore_errors=True)
                    model.save_pretrained(str(tmp))
                    self.proc.save_pretrained(str(tmp))
                    (tmp / "done").write_text("ok", encoding="utf-8")
                    shutil.rmtree(local, ignore_errors=True)
                    os.replace(tmp, local)
                except Exception as e:
                    print(f"could not keep a local model copy: {e}", flush=True)
            self.model = model.to(self.device).eval()
            self.torch = torch
            self.image_emb([__import__("PIL.Image", fromlist=["Image"]).new("RGB", (64, 64))])  # warm up
            self._set("ready", "GPU" if cuda else "CPU")
        except Exception as e:
            self.model = None
            self._set("failed", f"{type(e).__name__}: {str(e)[:160]}")

    @property
    def ready(self):
        return self.status == "ready"

    def _norm(self, t):
        t = t.float()
        return (t / t.norm(dim=-1, keepdim=True)).cpu().numpy().astype(np.float32)

    def image_emb(self, imgs):
        torch = self.torch
        with self._lock, torch.inference_mode():
            px = self.proc(images=imgs, return_tensors="pt")["pixel_values"].to(self.device, self.model.dtype)
            pooled = self.model.vision_model(pixel_values=px).pooler_output
            return self._norm(self.model.visual_projection(pooled))

    def text_emb(self, texts):
        key = tuple(texts)
        if key in self._text_cache:
            return self._text_cache[key]
        torch = self.torch
        with self._lock, torch.inference_mode():
            tok = self.proc(text=list(texts), return_tensors="pt", padding=True, truncation=True, max_length=77)
            tok = {k: v.to(self.device) for k, v in tok.items() if k in ("input_ids", "attention_mask")}
            pooled = self.model.text_model(**tok).pooler_output
            out = self._norm(self.model.text_projection(pooled))
        self._text_cache[key] = out
        return out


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

    def __init__(self, clip, query, without=(), pos=None, neg=None, strictness="normal", skip_wm=False):
        self.clip = clip
        self.twm = clip.text_emb(WM) if skip_wm else None
        self.twm_ok = clip.text_emb(WM_OK) if skip_wm else None
        self.strict = strictness if strictness in self.LIKE else "normal"
        self.tq = None
        if query:
            prompts = [f"a photo of {query}", f"{query}", f"an image of {query}", f"art of {query}"]
            t = clip.text_emb(prompts).mean(axis=0)
            self.tq = t / np.linalg.norm(t)
        # CLIP reads printed words, so a text page that says the query scores as on topic: junk that names the query wins there.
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
            sq = float(self.tq @ e)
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


_AES = None
_AES_ERR = None
_AES_LOCK = threading.Lock()


def load_aesthetic():
    """Loads the look-score weights once (slow the first time: run it in a thread). A failure is kept, not retried."""
    global _AES, _AES_ERR
    with _AES_LOCK:
        if _AES is None and _AES_ERR is None:
            try:
                import torch
                p = LOCAL / "aesthetic-l14.pth"
                if not p.exists():
                    _download_aesthetic(p)
                sd = torch.load(str(p), map_location="cpu", weights_only=True)
                w = np.eye(768, dtype=np.float64)
                b = np.zeros(768, np.float64)
                for i in (0, 2, 4, 6, 7):
                    W = sd[f"layers.{i}.weight"].double().numpy()
                    bb = sd[f"layers.{i}.bias"].double().numpy()
                    w, b = W @ w, W @ b + bb
                _AES = (w[0].astype(np.float32), float(b[0]))
            except Exception as e:
                _AES_ERR = f"{type(e).__name__}: {e}"
        return _AES is not None


AES_URL = "https://github.com/christophschuhmann/improved-aesthetic-predictor/raw/main/sac%2Blogos%2Bava1-l14-linearMSE.pth"


def _download_aesthetic(p):
    """About 3.7 MB, Apache-2.0 (LAION improved aesthetic predictor). Fetched once, saved atomically."""
    import urllib.request
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".part")
    req = urllib.request.Request(AES_URL, headers={"User-Agent": "Loupe"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
        got = 0
        while True:
            b = r.read(1 << 16)
            if not b:
                break
            got += len(b)
            if got > 20 * 1048576:
                raise ValueError("look-score weights larger than expected")
            out.write(b)
    if got < 1_000_000:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"look-score weights too small ({got} bytes)")
    os.replace(tmp, p)


def aes_error():
    return _AES_ERR or ""


def aesthetic(embs):
    """LAION improved aesthetic predictor (Apache-2.0) on normalised CLIP ViT-L/14 embeddings: about 1 to 10, higher looks better.

    Its layers are all linear (no activations), so they collapse into one weight vector and a bias."""
    if not load_aesthetic():
        raise RuntimeError(_AES_ERR)
    v, b = _AES
    return np.asarray(embs, np.float32) @ v + b
