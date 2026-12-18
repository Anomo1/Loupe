# Loupe: how to get 10x to 100x faster and better

Research date: 2026-12-18. Machine: i9-11900F, RTX 4060 Ti 8 GB, driver 621.24, Loupe venv (Python 3.10.11, torch 2.13.0+cu130, transformers 5.12.1, curl_cffi 0.15.0).

Labels used below: **[measured]** = I ran it on this PC today (scratch scripts, not kept), **[source]** = read on the linked primary page, **[inference]** = my reasoning from those, **[estimate]** = a number I have not measured.

## The short version

The biggest win is not a faster model or a faster network. It is **judging candidates on the small preview image the source already gives you, and downloading the original only for the winners**. Today every candidate is downloaded in full (up to 40 MB), decoded in full and embedded, and 40 to 60% of that work is thrown away. My measurements show the preview is good enough to judge on (474 px Pinterest previews give query scores that correlate 0.976 with the full image), it is 10 to 20x smaller, and it decodes about 18x faster.

The second win is **startup**: 18.6 s of the 21 s cold start is Python importing things Loupe never uses (scikit-learn, pandas, torchvision, torch._dynamo), because the venv sees every package in the system Python.

The third win is a **better model**: SigLIP 2 at the same size as the current CLIP ViT-L/14 is far better at matching words to pictures (COCO text-to-image recall 54.7 vs 36.5).

---

## 1. Rejecting before downloading

### 1a. Judge on the source's preview first (recommended, biggest win)

What I measured [measured, `thumbtest.py` and `thumbtest2.py`]:

| Check (Pinterest, 3 queries, 122 pins) | 474x preview | 236x preview |
|---|---|---|
| Pearson correlation of the CLIP query score, preview vs original | **0.976** | 0.898 |
| Mean absolute score difference (Loupe's `TEXT_MARGIN` is 0.045) | **0.0047** | 0.0177 |
| Largest score difference | 0.0275 | 0.0478 |
| Median image-to-image cosine, preview vs original | 0.987 | 0.915 |
| pHash Hamming distance, preview vs original (60 pins) | n/a | max 2, median 0 |

| Cost per candidate | Original | 236x preview |
|---|---|---|
| Bytes (60 pins) | 18.6 MB total, 0.79 s | 0.95 MB total, 0.13 s |
| Pillow decode | 28.9 ms | 1.6 ms |
| CLIPProcessor preprocessing | 8.4 ms | 1.7 ms |
| JPEG `draft()` decode of the original at 448 px | 23.9 ms (only 17% saved) | n/a |

Conclusions:
- **Use 474x (or the closest equivalent) for judging, not 236x.** At 474 px the score error is a tenth of Loupe's own text margin, so keep/reject decisions barely change. 236x is too noisy for the relevance cut (median-split agreement only 0.69 vs 0.87), but it is good enough for pHash duplicate checks (max 2 bits off).
- The pipeline becomes: search results -> metadata filter (dimensions, aspect, file size from the result) -> fetch preview -> pHash dedup + CLIP judge on preview -> download original only for accepted candidates -> final pHash and size check on the original.
- Expected gain [inference]: original downloads drop from roughly 1.7 to 2.5 per kept image down to about 1.05 to 1.1; bytes fetched drop by 60 to 90%; CPU decode and preprocessing time per judged candidate drop about 10x. For a 100-image run that is the difference between judging about 200 originals (about 7 s of single-thread decode + preprocess) and about 200 previews (about 0.7 s).
- Risk: some sources have no preview (Flickr returned none in my probe, Commons and Openverse returned nothing for "red fox" in that run), and some previews are crops (Pinterest 236x is not cropped, I checked the sizes: 236x419 for a 1080x1920 original). Keep the current full path as a fallback per source.
- Effort: **M** (an extra stage in `engine.py`, per-source preview URL in `sources.py`; `Candidate.thumb` already exists).

Pinterest size variants [measured, same pin]: `236x` 16 KB (236x419), `474x` 43 KB (474x842), `736x` 76 KB (736x1308), `originals` 116 KB (1080x1920), `1200x` 129 KB (served at 1080x1920). All returned 200 in about 0.01 s from the CDN (warm). Rewriting the path segment is enough; `sources.py` already reads `orig`, `736x` and `236x` from the API, so `474x` is one regex.

### 1b. Use the dimensions the API already gives

Pinterest, Wallhaven, DeviantArt and Safebooru all returned width and height in the search result in my probe [measured, `probe.py`]; Flickr returned 0x0. Rejecting "too small" from metadata costs zero bytes. **Effort S, gain: every metadata-rejected candidate is a download saved.** This is probably already partly done; make it a hard gate before any network call.

### 1c. Read real dimensions from the first bytes (HTTP Range)

[measured, `probe.py` and `thumbtest.py`]
- `Range: bytes=0-32767` returned **206 Partial Content** with a `Content-Range` total size on i.pinimg.com, wixmp.com (DeviantArt), w.wallhaven.cc and safebooru.org. live.staticflickr.com **ignored Range** and sent the whole file (200).
- Pillow could read the dimensions from the first **1 KB in 26 of 30** Pinterest originals, **4 KB in 28 of 30**, 16 KB in 28 of 30 (the rest are probably progressive JPEGs or PNGs with big metadata before the size).
- The `Content-Range` header also gives the **total file size**, which is a cheap quality signal (a 6.6 MB PNG wallpaper vs a 30 KB JPEG at the same size).
- Library: `imagesize` (MIT) reads JPEG, JPEG 2000, PNG, GIF, TIFF, SVG, Netpbm, WebP, BMP, AVIF, HEIC from a file-like object and skips pixel data; for URLs it asks for 8 KiB first, then 64 KiB blocks [source: github.com/shibukawa/imagesize_py]. Pillow's `Image.open` (lazy, no decode) already does the same job and is in the venv.
- Use it only where the source gives no dimensions (Flickr-like sites, generic SearXNG/Bing hits). Fetch 4 KB with Range, parse, then either reject or continue the same request. **Effort S, gain: kills "too small" rejects for about 1 to 4 KB instead of the whole file.**
- Risk: servers that ignore Range send everything; set a byte cap on the read and treat a 200 as "keep going".

### 1d. Per-CDN URL rewriting (fetch the right size, not the biggest)

[measured] Pinterest (`/236x/`, `/474x/`, `/736x/`, `/originals/`), Wallhaven (`th.wallhaven.cc/small/` thumb in the API vs `w.wallhaven.cc/full/` 6.3 to 6.8 MB PNGs) and Flickr (`_b` = 1024 px in the URLs Loupe gets now; Flickr's documented suffixes include larger sizes) all expose size in the URL. A small table of rewrite rules per host lets Loupe (a) fetch a preview to judge, (b) fetch the size the user asked for instead of always the largest. Effort **S** per host.

---

## 2. Startup (21 s today)

### 2a. What the 18.6 s actually is [measured, `python -X importtime`]

`import torch` alone: **8.2 to 8.4 s**. `from transformers import CLIPModel, CLIPProcessor` after torch: **24 to 27 s** in my runs today (the app's log says 18.6 s for both; the PC was busier during my test). Inside the transformers import, the slow parts were packages Loupe does not need:

| Module (cumulative) | Time | Pulled in by |
|---|---|---|
| `sklearn` | 4.9 s | `transformers.generation.candidate_generator` (imports `sklearn.metrics` if installed) |
| `torchvision` | 2.4 s | `transformers.image_utils` (imports `torchvision.io` if installed) |
| `pandas` | 1.7 s | sklearn |
| `torch._dynamo.trace_rules` | 3.6 s | torch internals |
| `transformers.dependency_versions_check` | 3.9 s | transformers itself |

Cause: `venv/pyvenv.cfg` has `include-system-site-packages = true`, so transformers finds scikit-learn, pandas and torchvision in the system Python and imports them.

### 2b. Options, ranked

| Option | Cold start to model ready | Inference speed (CLIP L/14 vision, batch 64) | Effort | Risk |
|---|---|---|---|---|
| Today: torch + transformers, eager attention | 21 s (app log) | 124 img/s [measured] | none | none |
| Same, but `attn_implementation="sdpa"` | same | **176 img/s** [measured] (+42%) | S (one argument) | none |
| **Clean venv** without system packages (torch, transformers, no sklearn/pandas/torchvision) | est. 10 to 13 s [estimate: 21 s minus the ~7 to 9 s of measured sklearn/torchvision/pandas imports] | 176 img/s | S | the venv grows by about 3 GB (own torch copy); check it with `python -X importtime` |
| **ONNX Runtime DirectML**, CLIP vision exported to fp16 ONNX (608 MB) | **2.05 s** [measured: import 0.48 s + session 1.57 s] | **99 img/s** [measured] (fp32 export: 39 img/s) | M (export script, own preprocessing in numpy, text tower exported too) | 44% slower per image than torch sdpa; DirectML is in maintenance mode at Microsoft [I believe, not verified today] |
| ONNX Runtime CUDA EP (`onnxruntime-gpu` 1.23.2, CUDA 12.9 + cuDNN 9 wheels) | import + `preload_dlls()` 1.0 s, session created | **did not finish a batch-64 run within 240 s** on my test, GPU sat at 0% [measured] | L | 3.9 GB of CUDA wheels; needs debugging; ORT 1.27+ targets CUDA 13 [source: onnxruntime.ai CUDA EP page], but pip only offered 1.23.2 for Python 3.10 |
| **Persistent model process** (start once, keep the model in VRAM, talk over a local pipe) | 0 s for every run after the first; the app window can open in under 1 s while the model loads in parallel with the first search | unchanged | M | uses about 1 GB VRAM while idle; must die with the app |
| TensorRT | not tested | NVIDIA's own engine; usually the fastest [inference] | L | long engine builds per GPU and per driver |

Note on the existing venv: both `onnxruntime` (CPU, 1.20.1) and `onnxruntime-gpu` (1.23.2) are installed in the system Python, and the CPU one wins: `get_available_providers()` returns only `Azure` and `CPU` [measured]. The two packages install into the same `onnxruntime` folder and whichever is installed last overwrites the other [source: docs.ultralytics.com/integrations/amd]. Any ONNX path needs its own clean venv.

Falsifying evidence: "Why is DirectML 2x as slow as CUDA on Nvidia 1080 GTX" (github.com/microsoft/onnxruntime/discussions/14353) matches my 99 vs 176 img/s result, and adds that DirectML slows down again when the batch size changes. Pad batches to a fixed size if DirectML is used.

**Recommendation:** do three things, in this order: (1) open the window and start searching immediately, load the model in a background thread or process (searches take seconds anyway, so the model is ready before the first candidates); (2) clean venv without system site packages; (3) `sdpa` attention. Keep torch; ONNX DirectML only wins if cold start matters more than throughput, which a persistent process makes moot.

---

## 3. Better models (all fit in 8 GB)

### 3a. Relevance (words to picture)

| Model | Params (image tower or total) | ImageNet zero-shot | COCO text-to-image R@1 | Source |
|---|---|---|---|---|
| **OpenAI CLIP ViT-L/14 (Loupe today)** | 428M total, 175 GFLOPs | 75.5 | 36.5 | SigLIP 2 paper Table 1; open_clip results CSV |
| EVA-CLIP L/14 | 428M | 79.8 | 47.5 | SigLIP 2 paper |
| DFN ViT-L/14 (dfn2b) | 428M | 81.4 (open_clip) / 82.2 (paper) | 59.6 (DFN is tuned on COCO, not comparable) | both |
| DFN ViT-H/14 (dfn5b) | 986M, 382 GFLOPs | 83.4 | n/a | open_clip CSV |
| SigLIP So400m/14 (v1) | 877M | 82.0 | 50.8 | both |
| **SigLIP 2 B/16 @256** | 86M image | 79.1 | 53.2 | arXiv 2502.14786 |
| **SigLIP 2 L/16 @256** | 303M image | 82.5 | 54.7 | arXiv 2502.14786 |
| **SigLIP 2 So400m/14 @224** | 400M image | 83.2 | 55.1 | arXiv 2502.14786 |
| SigLIP 2 So400m/16 @384 | 400M image | 84.1 | 56.0 | arXiv 2502.14786 |
| MobileCLIP2-S2 | 35.7M image + 63.4M text | 77.2 | n/a | github.com/apple/ml-mobileclip |
| MobileCLIP2-B | 86.3M + 63.4M | 79.4 | n/a | same |
| MobileCLIP2-S4 | 321.6M + 123.6M | 81.9 | n/a | same |

Apple's latency table for MobileCLIP2 [source, measured by Apple on an iPhone, not on this GPU]: S2 image tower 3.6 ms, B 10.4 ms, L/14 57.9 ms. So MobileCLIP2-S2 is about 16x cheaper than an L/14 image tower for about the same ImageNet score as SigLIP 2 B/16.

Picks:
- **Quality pick: SigLIP 2 L/16 @256** (same size class as today's L/14, so similar speed [inference], and +18 points COCO text-to-image recall). Loads in transformers natively [I believe since 4.49; not re-checked today].
- **Speed pick for Fast mode: SigLIP 2 B/16 @256** (86M image tower, about a quarter of the FLOPs of L/14 [inference from 41 vs 175 GFLOPs for ViT-B/16 vs ViT-L/14 in the open_clip CSV], and still better than today's model on every number above).
- MobileCLIP2: very fast, but the weights are under the Apple ML Research Model terms of use, not an open licence [source]. Check those terms before shipping.
- Risk for any switch: SigLIP scores use a sigmoid, so every threshold Loupe has calibrated (`Judge.TEXT_MARGIN` 0.045, junk margins, example weighting) must be recalibrated with `tests/calibrate.py` and `tests/junk_margin.py`. Effort **M**.
- Falsifying evidence: a Hugging Face forum thread says SigLIP 2 image-to-image search sometimes returns visually similar rather than contextually related images (discuss.huggingface.co/t/.../190937). That matters for "examples" mode, less for word queries. Test both on Loupe's own calibration set before switching.

### 3b. Look-alike and duplicate detection

- **SSCD** (Meta, MIT): ResNet-50 descriptor of 512 dims, made for copy detection. For `sscd_disc_mixup`, cosine above **0.75 = copy at 90% precision** [source: github.com/facebookresearch/sscd-copy-detection]. Input: short edge 288 or a fixed 320x320. Far better than CLIP for "same picture, cropped/recoloured/re-watermarked", which is exactly what Pinterest reposts are. Effort **M**, one more small model (ResNet-50 is cheap).
- CLIP is a poor duplicate judge here: two **different** Pinterest images from the same query reach cosine 0.929 at the 99th percentile [measured], so a CLIP-only near-duplicate cut either misses copies or kills distinct images.

### 3c. Quality, watermark, safety, captions

| Job | Model | Facts | Cost on this GPU |
|---|---|---|---|
| Aesthetics | LAION improved aesthetic predictor (v2) | MLP on CLIP ViT-L/14 embeddings, Apache-2.0 [source] | **free**: Loupe already has the L/14 embedding, the MLP is microseconds [inference] |
| Aesthetics, wider domains | aesthetic-predictor-v2-5 | SigLIP-based, scores 1 to 10, "5.5+ is great", **AGPL-3.0** [source] | one extra SigLIP pass unless Loupe moves to SigLIP; AGPL licence is a real constraint for a product |
| Technical quality (blur, noise, compression) | pyiqa: MUSIQ, TOPIQ-NR, CLIP-IQA+, LIQE, ARNIQA, Q-Align, NIMA | all listed in IQA-PyTorch's model card; the page gives **no speed numbers** [source] | TOPIQ-NR / CLIP-IQA+ are small CNN/CLIP heads [inference]; Q-Align is an LLM-sized model, too slow for bulk [inference] |
| Blur, no model | variance of the Laplacian on the 474 px preview | classic, about 1 ms per image in numpy/scipy [estimate] | CPU |
| Watermark | LAION-5B-WatermarkDetection | `timm` `efficientnet_b3a`, 2 classes, 256x256 input, MIT [source: repo example_use.py] | small CNN, batchable with the CLIP pass [inference] |
| NSFW | Falconsai/nsfw_image_detection | ViT-based, Apache-2.0 [source; card gives no accuracy or size] | one ViT-B pass [inference]; or a linear probe on the existing CLIP embedding, which costs nothing |
| Captions / tags | Florence-2-base 0.23B, -large 0.77B, MIT, needs `trust_remote_code` [source] | about 165 ms per caption on an L4 [source: arXiv 2612.11176, Table 33] | too slow for every candidate; use it only on the kept N for filenames, alt text and search-in-results |

Recommendation: watermark + aesthetic + blur on the **preview**, all in the same GPU batch as CLIP, gives a "best first" ranking for free. Captions only for kept images.

---

## 4. Duplicate detection at scale (100k+ images)

- **Exact**: SHA-256 on bytes (already in `imaging.py`).
- **Perceptual hash**: keep pHash on the preview (max 2 bits off vs the original [measured]) to reject reposts **before** downloading. Add **PDQ** (Meta's DCT hash with a quality score): match at Hamming distance **<= 31**, discard hashes with quality **<= 49** [source: facebook/ThreatExchange pdq README]. PDQ is 256 bits [I believe; the README page I read did not state it]. Python: `pdqhash` (faustomorales) or `python-threatexchange` [source]. Effort **S**.
- **Embedding search**: `faiss-cpu` 1.15.0 and `simsimd` 6.5.16 are already installed in the system Python [measured]. For 100k vectors of 768 dims, an exact `IndexFlatIP` holds 307 MB fp32 (154 MB fp16) and a brute-force query is about 77 million multiply-adds, well under a millisecond-scale cost per query on this CPU [inference]. HNSW (hnswlib 0.9.0 stable, `ip`/`cosine`/`l2`, add + mark_deleted + save/load [source]) only pays off past about a million vectors [inference]. **Recommendation: faiss `IndexFlatIP` over normalised embeddings, persisted next to the SQLite DB, so "never download what I already have" works across runs and across the PC index.** PDQ's own faiss matcher is "proven up to 4000 images/sec" [source].
- Threshold guidance: SSCD cosine 0.75 for copies [source]; for CLIP-family embeddings, my measurement says do not use a cosine cut below about 0.95 for "duplicate" on Pinterest (different pins reach 0.93) [measured, inference].

---

## 5. Network throughput

What Loupe has: two `AsyncSession(impersonate="chrome", max_clients=48)`, 12 download workers, 4 per host.

- HTTP/2 is already in use: every response in my probe reported `http_version 3`, which is libcurl's code for HTTP/2 [measured; the mapping 3 = HTTP/2 is from libcurl's enum, I believe]. The curl_cffi docs say `http_version` "defaults to http2" [source: curl-cffi.readthedocs.io api]. With HTTP/2, 4 streams per host share one connection, so per-host limits can go up for big CDNs (i.pinimg.com answered 60 originals in 0.79 s and 60 previews in 0.13 s with 24 to 32 concurrent requests [measured]).
- **Share DNS and TLS sessions** across pooled handles with `CurlShare(dns=True, ssl_session=True)` passed as `curl_share` [source: curl_cffi API page]. Saves one DNS lookup and a full TLS handshake per new connection. Effort **S**. Careful: Loupe pins addresses with `CURLOPT_RESOLVE` for its private-address guard; check that a shared DNS cache cannot bypass that pin (test with `tests/live_sources.py`).
- Raise the 12 workers. img2dataset runs **256 threads per process** by default and reaches **1,280 to 1,350 images/s on one machine** (about 130 MB/s), with timeout 10 s and 0 retries [source: github.com/rom1504/img2dataset]. For a desktop app, 32 to 64 concurrent requests split across hosts is a reasonable target [inference]; the limit is the polite per-host cap, not the PC.
- Polite caps: Pinterest blocks scrapers with reCAPTCHA and per-IP rate limits [source: scrapfly.io blog]; no published numbers. Make per-host limits adaptive: start at 4, raise to 8 to 16 on big CDNs (pinimg, wixmp, wallhaven) while latency stays flat, halve on any 429 or 403 and respect `Retry-After`. CDNs (i.pinimg.com) and the search API (www.pinterest.com) need separate budgets: the CDN is cheap, the API is what gets you blocked.
- Lower the per-image timeout from 25 s to about 10 s for previews (img2dataset uses 10 s) and race a second source rather than waiting.

## 6. How img2dataset is fast, and what carries over

[source: img2dataset README] Shards of 10,000 URLs; N processes (one per core), each with M threads (default 256) that only download; resizing happens in the parent thread of each process, so at most N resizes run at once; each process writes its own tar file, one open file per core; a local caching DNS resolver (bind9 or knot) because the OS resolver is "usually not enough"; timeout 10 s, retries 0.

What applies to Loupe [inference]:
1. **Split I/O from CPU.** Downloads stay in asyncio; decode, pHash and preprocessing move to a process pool (Pillow decode releases the GIL only partly). Today one thread decodes 29 ms per original; 8 cores would make that about 4 ms of wall time.
2. **No retries on the hot path.** A failed candidate is replaced by the next one; there are always more candidates than needed.
3. **DNS caching** (CurlShare, above) instead of a resolver daemon.
4. **Batch writes.** One SQLite transaction per batch of results, not per image.
5. What does not carry over: millions of domains and terabytes; Loupe's bottleneck is a few hosts and politeness.

## 7. UI for 10,000+ thumbnails

- **Virtualised justified grid**: compute row layout from aspect ratios only (flickr/justified-layout, MIT, takes an array of aspect ratios and returns box positions [source]), and mount DOM nodes only for the visible rows plus overscan (the approach StitchVue describes for its Windows gallery [source: github.com/PavelKull/StitchVue README snippet]). Loupe already knows width and height of each image, so the layout needs no image loads. Effort **M**, vanilla JS is fine.
- **Decode off the main thread**: `createImageBitmap()` decodes from a Blob off the main thread [source: MDN, Chrome blog]; or simply `<img decoding="async" loading="lazy">` with explicit width and height. Serve 420 px thumbnails (Loupe already makes them in `thumb_bytes`) as WebP from the local server with long cache headers.
- **Batch SSE updates**: send new results every 100 to 200 ms as one message, append with one DocumentFragment, so 10k results do not cause 10k layouts.

---

## Ranked plan: biggest speed and quality wins first

| # | Change | Expected gain | Evidence | Effort |
|---|---|---|---|---|
| 1 | Judge on 474 px previews, download originals only for accepted candidates | 60 to 90% fewer bytes, about 10x less decode CPU per judged candidate, 100-image run est. 22 s -> 6 to 10 s | measured r = 0.976, 0.0047 score error, 18.6 MB vs 0.95 MB, 28.9 vs 1.6 ms decode | M |
| 2 | Start searching while the model loads (window first, model in background), then a persistent model process | perceived cold start 21 s -> about 1 s to first search results; model ready before the first candidates | measured import breakdown | M |
| 3 | Clean venv without system site packages | model ready est. 21 s -> 10 to 13 s | measured sklearn 4.9 s + torchvision 2.4 s + pandas 1.7 s inside the transformers import | S |
| 4 | pHash (and PDQ) on 236x preview before any original download | reposts rejected for about 16 KB each instead of the full file | measured max 2 bits difference preview vs original | S |
| 5 | Metadata and Range-header size gate (1 to 4 KB) before downloads | "too small" rejects cost almost nothing | measured: 206 on 4 of 5 CDNs, dims from 4 KB in 28 of 30 | S |
| 6 | `attn_implementation="sdpa"` | +42% GPU throughput (124 -> 176 img/s) | measured | S |
| 7 | Switch to SigLIP 2 (L/16 @256 for Best, B/16 @256 for Fast) and recalibrate thresholds | much better relevance (COCO text-to-image 36.5 -> 54.7 / 53.2); B/16 is about 4x fewer FLOPs | SigLIP 2 paper Table 1 | M |
| 8 | SSCD copy detection + faiss `IndexFlatIP` index persisted across runs | catches cropped and recoloured reposts CLIP misses; "never twice" across runs | SSCD README (0.75 = 90% precision); measured CLIP 0.93 p99 between different pins | M |
| 9 | Decode, hash and preprocess in a process pool; more download concurrency with adaptive per-host limits and CurlShare DNS/TLS cache | 4 to 8x more CPU throughput on 8 cores; fewer handshakes | img2dataset design; curl_cffi CurlShare docs | M |
| 10 | Quality ranking on previews: LAION aesthetic MLP (free on the L/14 embedding), Laplacian blur, LAION watermark EfficientNet-B3 | "best first" results and fewer watermarked or blurry keeps | repo sources above | S to M |
| 11 | Virtualised justified grid with async decoding and batched SSE | smooth at 10k+ results | flickr/justified-layout, MDN | M |
| 12 | Florence-2-base captions on kept images only | searchable results, better filenames | Florence-2 card; 165 ms/caption on L4 | M |

Targets after items 1 to 9 [estimate, to be measured with `tests/run_cli.py`]:

| Metric | Today | Target |
|---|---|---|
| Cold start to window | part of 21 s | under 1.5 s |
| Cold start to model ready | 21 s | under 10 s (clean venv), 0 s on runs after the first (persistent process) |
| Time to first image on screen | after model load + first batch | under 3 s (previews shown as they arrive, judged in the background) |
| 100 images, Fast | 22 s | 5 to 8 s |
| 100 images, Best | 41 s | 10 to 15 s |
| 1,000 images, Fast | not measured (linear: about 220 s) | 40 to 70 s (the limit becomes source pagination and politeness, not the GPU: 1,000 previews at 176 img/s is under 6 s of GPU) |

How to prove each step: `tests/run_cli.py "<words>" 100` and `... 1000`, logging per-stage time (search, preview fetch, judge, original fetch, save) before and after each change.

---

## Search and measurement log

Local measurements (all on this PC, 2026-12-18; scratch scripts, not kept):
- `python -X importtime` on `import torch` and `from transformers import CLIPModel, CLIPProcessor` (twice each); import chain analysis for sklearn, pandas, torchvision.
- `probe.py`: 7 Loupe sources for "red fox", Range 0-32767 on each CDN.
- `thumbtest.py`, `thumbtest2.py`: 60 and 122 Pinterest pins across "red fox", "brutalist architecture", "vintage car interior"; size variants, Range byte counts, CLIP score agreement, pHash, decode and preprocess times, GPU throughput.
- `export.py`: eager vs sdpa throughput; ONNX export (opset 17).
- `ortrun.py`: onnxruntime-directml 1.23.0 in a scratch venv (fp32 and fp16 ONNX); onnxruntime-gpu 1.23.2 [cuda,cudnn] in a scratch venv on D:.

Pages opened (primary sources):
- open_clip results CSV (github.com/mlfoundations/open_clip, docs/openclip_results.csv)
- github.com/apple/ml-mobileclip
- arxiv.org/html/2502.14786 (SigLIP 2 paper)
- github.com/rom1504/img2dataset
- github.com/facebook/ThreatExchange/blob/main/pdq/README.md
- github.com/shibukawa/imagesize_py
- github.com/christophschuhmann/improved-aesthetic-predictor
- github.com/LAION-AI/LAION-5B-WatermarkDetection (README and example_use.py)
- curl-cffi.readthedocs.io/en/latest/api.html (first 100k characters)
- onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- github.com/chaofengc/IQA-PyTorch docs/ModelCard.md
- huggingface.co/microsoft/Florence-2-base
- huggingface.co/Falconsai/nsfw_image_detection
- github.com/facebookresearch/sscd-copy-detection
- github.com/discus0434/aesthetic-predictor-v2-5
- github.com/flickr/justified-layout
- github.com/nmslib/hnswlib
- github.com/SmilingWolf/SW-CV-ModelZoo

Searches (SearXNG): 16 parallel queries first, of which 12 returned nothing (Google, DuckDuckGo, Qwant, Naver suspended, Bing/Brave timeouts), then 6 queries on Bing/Yandex/GitHub/arXiv including falsifying ones: "onnxruntime DirectML slower than CUDA" (found ORT discussion 14353, confirms), "SigLIP2 vs CLIP image retrieval worse" (found a HF forum report on image-to-image), "PDQ vs pHash near duplicate benchmark" (no head-to-head found), "Pinterest BaseSearchResource rate limit 429" (no published limits), "Q-Align inference speed" (nothing usable), "virtualized justified image grid" (StitchVue).

Could not reach or not verified:
- No measured speed for SigLIP 2, MobileCLIP2, SSCD, the watermark model, NSFW model or pyiqa metrics on this GPU (not installed; I did not download new model weights).
- ONNX Runtime CUDA EP: session created but a batch-64 run did not finish in 240 s with the GPU at 0%; cause not found (likely a provider fallback or cuDNN algorithm search). Not debugged further.
- TensorRT: not tested.
- open_clip import time: open_clip is not installed in the venv; not measured.
- PDQ bit length and LAION aesthetic MLP layers are from memory, not from the pages I opened (marked "I believe").
- Pinterest, Flickr and other sources' rate limits: no official numbers exist publicly for the internal API.
- SearXNG engines were mostly suspended or timing out during this session, so web coverage is thinner than normal; most facts come from primary pages opened directly.
