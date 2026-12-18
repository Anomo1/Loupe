# Loupe: who needs bulk images, and what would remove their steps

Researched 2026-12-18. Coverage is partial: several lanes were blocked (see the search log). Nothing here is comprehensive.

**Decision served:** which audience Loupe should be built for first, and which features to build next, in what order.
**Stop rule:** about 40 tool calls, or when every group has at least one first-hand source (designers and wallpaper collectors did not reach that bar; flagged below).

Labels: **Fact** = read on the primary page. **Quote** = exact words, with a link. **Inference** = my reading, not stated by a source.

---

## 1. AI artists building LoRA / fine-tune datasets (strongest evidence)

**Job:** turn "a concept" (a character, a style, an object) into 15 to a few hundred clean, captioned, deduplicated training images, then train.

**Steps today (from the posts below):** gather images by hand or with scrapers (gallery-dl, web scraping), delete duplicates and near-duplicates, reject blurry or low-res shots, find and crop or inpaint watermarks and burned-in text, crop to the subject (usually faces, often square), caption each image (WD14 tags, Florence-2, JoyCaption, BLIP, by hand), write `.txt` sidecars, check counts and resolution buckets, train.

**Pains, in their words:**
- "the dataset prep is by far the most annoying part. Cropping images by hand" ... "it takes forever" ([r/StableDiffusion, 45 points](https://www.reddit.com/r/StableDiffusion/comments/1ri9u8r/got_lazy_made_an_app_for_lora_dataset/))
- "The biggest pain point was never training itself - it was dataset prep." (alvdansen, three years of LoRA training, [r/StableDiffusion, 78 points, 38 comments](https://www.reddit.com/r/StableDiffusion/comments/1rd587k/opensourced_a_video_dataset_curation_toolkit_for/))
- Same post: they "drop a reference image into a folder, CLIP matches it against every scene", which found 162 useful scenes out of about 1,700. **Inference:** this is Loupe's example-image judge, built independently by experienced trainers. Strong signal the core idea is right.
- "No watermark, timestamp, interface element, or accidental border contaminates the concept." and "Images are not stretched into squares." ([offlinecreator LoRA dataset checklist](https://offlinecreator.com/guide/lora-dataset-quality-checklist))
- Captions matter: wrong VLM captions "seem to completely prevent Krea 2 from learning certain features" ([r/StableDiffusion, 36 points](https://www.reddit.com/r/StableDiffusion/comments/1v10prf/question_to_krea_2_lora_trainers_how_do_you/))

**Behaviour evidence (people built tools for this; this is demand, not interest):**
- LoRA Dataset Studio, 462 GitHub stars: scraping (Reddit, Pexels, open web, gallery URLs), duplicate and near-duplicate groups, blur/noise/small-image/black-bar flags with auto-reject, watermark detection then crop or LaMa inpaint, captions in prose or booru tags, Kohya-style `.txt` export ([GitHub](https://github.com/perfectgf/lora-dataset-studio), [r/StableDiffusion post, 78 points](https://www.reddit.com/r/StableDiffusion/comments/1vtiq46/i_built_a_free_selfhosted_app_that_does/), [r/comfyui, 69 points](https://www.reddit.com/r/comfyui/comments/1w1m8yy/i_present_lora_dataset_studio_a_free_selfhosted/))
- TagGUI, 1.4k stars: captioner and tag manager with WD Tagger, Florence-2, CogVLM, LLaVA ([GitHub](https://github.com/jhc13/taggui))
- Also: LoRA Dataset Architect (MediaPipe face auto-crop to squares, quality score slider), IMG Dataset Refiner v4.4.6 ([post](https://www.reddit.com/r/StableDiffusion/comments/1u86bvi/img_dataset_refiner_v446_is_here_custom_ai/)), pixel-curator (perceptual-hash dedupe, CLIP text filter to drop watermarks/text overlays, WD14 + Florence-2 sidecars, HTML review report, [r/comfyui](https://www.reddit.com/r/comfyui/comments/1x5bhav/from_1000s_of_raw_images_to_a_trainingready/)), Media Compost ([r/comfyui](https://www.reddit.com/r/comfyui/comments/1x2eo13/github_mediacompostmediacompost_turns_a_pile_of/)).

**What this means for Loupe (inference):** the curation half is crowded and free. Almost all of these tools start from "a folder of images you already have". Sourcing exactly N good images from keywords is the step they mostly leave to the user, and it is the step Loupe already does. Loupe wins by owning sourcing and handing over a training-ready folder, not by re-building a trainer.

**Features that remove their steps:** subject-aware crop to 1:1 or bucket ratios (face/person/object), watermark and text-overlay detection with reject (inpaint later), blur and min-resolution reject, aesthetic score, perceptual dedupe within the run and across history (Loupe has this), captions (WD14 tags + Florence-2 prose) as `.txt` sidecars, trigger word injection, export in Kohya/ai-toolkit layout (`N_concept/` folders), face-similarity to the example images, a review grid to keep/reject fast, a manifest with counts.

## 2. Designers and art directors (mood boards, reference sets)

**Evidence is thin here: r/graphic_design searches returned HTTP 422 from the Reddit archive. Treat this section as low confidence.**

**Job:** collect a visual direction (images, colours, textures) fast, present it to a client.

**Tools they pay for (fact):** Eagle, "Pay once, no subscription", claims "450,000+ users", with browser-extension batch save, colour search, duplicate finder, "Look-Alikes" similar-image search, and source URL kept per asset ([eagle.cool](https://en.eagle.cool/)). Also Milanote, Pinterest, PureRef.

**Pains:**
- Pinterest bulk download: "my board has 17340 photos and i can only download 3000 of them"; "this requires being logged in, import cookies" (r/DataHoarder thread l5fgfx, [via Arctic Shift](https://arctic-shift.photon-reddit.com/api/comments/tree?link_id=l5fgfx&limit=40))
- gallery-dl could not fetch "All Pins" boards until a fix ([gallery-dl #2855](https://www.gitmemories.com/mikf/gallery-dl/issues/2855)); users confused by originals being much bigger than the browser copy (~92 KB vs ~4 MB, [gallery-dl #9240](https://github.com/mikf/gallery-dl/issues/9240)). **Inference:** people want the original, but also predictable sizes.
- Juggling tools: "Tired of juggling PureRef, Milanote, Pinterest, and finding references in folder hell?" ([r/3Dmodeling](https://www.reddit.com/r/3Dmodeling/comments/1w2b1jj/tired_of_juggling_pureref_milanote_pinterest_and/))

**Features:** colour-palette search and palette extraction per image, "more like this" from one image, board export (PureRef, Eagle library import, a contact-sheet PDF for the client), source URL and author per image, original-resolution fetch from Pinterest boards with no cap.

## 3. Illustrators and 3D artists collecting references (PureRef users)

**Job:** find accurate references (pose, lighting, fabric, mechanical detail, orthographic views) before starting a piece.

**Pains:**
- "finding good reference images has become a parttime job" ... Google results are "either AIgenerated garbage, stock photo watermarks, or completely unrelated" ... "stitching together three or four imperfect images just to approximate one decent reference" ([r/ArtistLounge, 59 points, 33 comments](https://www.reddit.com/r/ArtistLounge/comments/1uk02i0/does_anyone_else_feel_like_finding_good_reference/))
- "Google image search ... has become genuinely painful to use"; Pinterest "pulls you into a scroll hole"; "loses an hour just trying to find the right hand pose reference" ([r/ArtistLounge](https://www.reddit.com/r/ArtistLounge/comments/1udzycs/do_you_ever_feel_like_the_reference_gathering/))
- Searching faces: "got a bunch of gen a-i recommendations which is obviously a no-go" ([r/ArtistLounge](https://www.reddit.com/r/ArtistLounge/comments/1vz1sb7/site_that_allows_you_to_mix_and_match_facial/))
- Rights worry for competitions: a horse drawn from Pinterest, "found nothing" on copyright or owner ([r/ArtistLounge](https://www.reddit.com/r/ArtistLounge/comments/1vhl60s/art_comp_and_reference_photo/))
- Money spent: a 4K hard-surface reference pack sold with "orthographic views" got 89 points ([r/3Dmodeling](https://www.reddit.com/r/3Dmodeling/comments/1wi7s9n/highdetail_4k_mechanical_industrial_reference/)).

**PureRef facts:** you can paste or drag a URL and PureRef "opens every image it can find on that page"; web images are always embedded in the save file; an "Open source" action opens an image's original location ([PureRef handbook](https://www.pureref.com/handbook/images/)).

**Features:** an "exclude AI-generated images" filter (the loudest new pain), "no watermark" filter, high-res only, export straight to a PureRef board (or a folder PureRef can open in one drag), view/angle steering through example images, source link kept per image.

## 4. ML researchers building datasets (img2dataset, LAION style)

**Job:** many thousands to millions of images per class or caption, cleaned of duplicates, broken files and outliers.

**Tools (fact):** img2dataset, "Can download, resize and package 100M urls in 20h on one machine", resize modes incl. `center_crop` and `keep_ratio`, filters on min size, max area and aspect ratio, outputs `files`, `webdataset`, `parquet`, `tfrecord`, and it skips images whose server sends `X-Robots-Tag: noai` by default ([GitHub](https://github.com/rom1504/img2dataset)). fastdup, about 1.9k stars, finds "duplicates/near-duplicates, outliers, mislabels, broken images, and low-quality images" ([GitHub](https://github.com/visual-layer/fastdup)). CleanVision does the same audit ([docs](http://cleanvision.readthedocs.io)). LAION filtered by resolution, watermark likelihood and aesthetic score ([waxy.org](https://waxy.org/2022/08/exploring-12-million-of-the-images-used-to-train-stable-diffusions-image-generator/)).

**Pain:** Google scraping libraries break ("icrawler ... does not work for Google", [r/computervision](https://www.reddit.com/r/computervision/comments/fwo3jt/q_need_guidance_for_scraping_images_from/)). r/datasets and r/learnmachinelearning searches were rate-limited, so this pain list is thin.

**Inference:** at the million scale they use img2dataset, not a desktop app. Loupe fits the small end: a class of 200 to 5,000 images for a classifier or a fine-tune. Features: per-class folders, a CSV/parquet manifest with URL, licence, hash and score, webdataset export, opt-out header respect (trust, see below).

## 5. Content creators, video editors, wallpaper collectors

**Job:** B-roll stills and backgrounds that are safe to publish; wallpapers at exact resolutions.

**Pains (editors):** "a site that doesn't have 2 pages of licensing rules" ... "I've been searching about 3-4 hours" ([r/editors](https://www.reddit.com/r/editors/comments/1jbibpm/best_site_for_stock_footagetemplates_that_doesnt/)); premium footage at "$750-$950 per clip" ([r/editors](https://www.reddit.com/r/editors/comments/1smcj6m/best_stock_footage_vs_cost/)); people stack Storyblocks and Envato subscriptions (several r/editors threads). **Fact:** they spend money, and licence clarity is the buying reason.

**Wallpapers:** r/wallpapers search did not return; no first-hand evidence collected. Low confidence.

**Features:** a "safe to publish" mode that only uses sources with a clear licence (Openverse, Wikimedia, Pexels, Pixabay, Unsplash) and writes a credits file; exact-resolution and aspect filters (16:9 4K, 9:16 for Shorts); upscaling for near misses.

**API constraints to respect (snippet-level, verify before building):** Unsplash API guidelines require using the hotlinked URLs it returns ([Unsplash help](https://help.unsplash.com/en/articles/2511271-guideline-hotlinking-images)); a third-party blog says Pexels paused new API keys in 2026 ([pexafy](https://pexafy.com/blog/pexels-api-key-paused-alternative/), unverified).

## 6. Teachers and researchers

**Pain:** "the biggest time suck is the search for copyright-free images. I find sites that say copyright free but NOPE." ([r/Teachers](https://www.reddit.com/r/Teachers/comments/hrsl1n/teaching_4th_grade_history_online_this_school/)); repeated "can I use images in my PowerPoint" questions ([r/Teachers](https://www.reddit.com/r/Teachers/comments/9vzuod/question_on_copyright_images_in_powerpoints/)). **Fact:** Openverse indexes "over 800 million" openly licensed items with no key needed ([openverse.org](https://openverse.org/)).

**Features:** licence filter, an auto-built attribution slide or credits text, safe-search on by default, "N images for a slideshow" with no duplicates.

---

## What makes people trust and keep a tool like this

- **Local and private, no account.** Builders lead with it: "Totally local/private ... No APIs, no accounts" ([LoRA Dataset Architect](https://www.reddit.com/r/StableDiffusion/comments/1ri9u8r/got_lazy_made_an_app_for_lora_dataset/)). Every tool in group 1 is self-hosted.
- **Honest judgement.** LDS says anything it "cannot judge says 'unsure' rather than inventing a verdict" ([post](https://www.reddit.com/r/StableDiffusion/comments/1vtiq46/i_built_a_free_selfhosted_app_that_does/)). Non-destructive edits with an `.orig` backup.
- **Source and licence per image.** Eagle keeps the source link; teachers, editors and competition artists all ask "can I use this?".
- **Completeness.** The DataHoarder complaints are about caps and missing pins. A tool that promises N must deliver N, or say exactly why not.
- **Pay once.** Eagle and Bulk Image Downloader ($39.95, sale $29.95, [site](https://bulkimagedownloader.com/)) are one-time purchases. **Inference:** this audience dislikes subscriptions for desktop tools.
- **Respect opt-outs.** img2dataset respects `noai` headers by default after public pushback ([HN thread](https://news.ycombinator.com/item?id=35681085)). Doing the same protects Loupe's reputation.

---

## Ranked features (groups that need it x how painful)

Score = groups needing it (of 6) x pain (1 to 3). Effort: S = days, M = 1 to 2 weeks, L = more.

| # | Feature | Groups | Pain | Score | Effort |
|---|---|---|---|---|---|
| 1 | Watermark / text-overlay / UI-screenshot detection and reject | 1,2,3,4,5 | 3 | 15 | M (CLIP text probe first = S, detector later) |
| 2 | AI-generated image filter (exclude, or only-AI) | 1,2,3,5,6 | 3 | 15 | M |
| 3 | Source URL, author and licence per image + credits/attribution file | 2,3,4,5,6 | 3 | 15 | S |
| 4 | Quality gate: min resolution, blur, JPEG damage, aesthetic score | 1,2,3,4,5 | 3 | 15 | S |
| 5 | "Licence-safe only" source mode (Openverse, Wikimedia, Pexels, Pixabay) | 4,5,6 | 3 | 9 | S |
| 6 | Subject-aware crop to 1:1 / bucket ratios (face, person, object) | 1,4,5 | 3 | 9 | M |
| 7 | Captions: WD14 tags + Florence-2 prose as `.txt` sidecars, trigger word | 1,4 | 3 | 6 (but group 1 is the beachhead) | M |
| 8 | Training-folder export (Kohya `10_concept/`, ai-toolkit, webdataset, CSV manifest) | 1,4 | 3 | 6 | S |
| 9 | "More like this" from one image (reverse search across sources) | 1,2,3 | 2 | 6 | M |
| 10 | Fast keep/reject review grid with keyboard, auto-refill to N | 1,2,3,4 | 2 | 8 | S |
| 11 | Colour-palette search and palette extraction | 2,3,5 | 2 | 6 | S |
| 12 | Pinterest board/profile import with no cap, original resolution | 1,2,3 | 2 | 6 | M |
| 13 | PureRef / Eagle export | 2,3 | 2 | 4 | S |
| 14 | Face/person filters (count people, face similarity to examples, no-face) | 1,3,6 | 2 | 6 | M |
| 15 | Exact resolution / aspect targets + upscaling of near misses | 1,5 | 2 | 4 | M |
| 16 | Respect `noai` / robots opt-outs by default | 1,4 | 1 | 2 (trust, not pain) | S |

## Best first audience: AI artists building LoRA datasets

Why: the strongest behaviour evidence of any group (at least six people built and published tools for this in the period sampled, posts at 45 to 78 points, a 462-star and a 1.4k-star repo), they run local GPUs on Windows like Loupe, they need exactly N deduped images of one concept, and they already use CLIP reference matching, which is Loupe's core. The gap in their stack is sourcing: the curation tools start from a folder.

**Pre-mortem (inference):** what would kill it in six months: (1) LoRA Dataset Studio adds better scraping and Loupe looks like a subset; beat it by being the best at sourcing plus a one-click hand-off (`.txt` sidecars + Kohya layout) that works with every trainer, not competing on training. (2) Pinterest or Google blocks scraping; beat it with many sources and licence-safe APIs so no single source is fatal. (3) The scraping-ethics backlash; beat it by respecting `noai` headers and showing source and licence per image. (4) Interest in LoRA training cools as one-image methods improve; beat it by keeping groups 3 and 5 (artists, creators) as the second audience, served by the same filters.

---

## Search log

- SearXNG (12 queries, then 10, 6 and 4): Google, DuckDuckGo, Qwant, Naver suspended; Brave rate-limited. Results came from Yandex, Bing and Mojeek and were very noisy (WhatsApp, Genshin, LinkedIn spam). Snippets were used only as pointers.
- Arctic Shift (Reddit archive): worked for r/StableDiffusion (title "lora dataset", comments "cropping images"), r/3Dmodeling, r/ArtistLounge, r/computervision, r/editors, r/Teachers, r/comfyui, and the r/DataHoarder thread l5fgfx comment tree. **Blocked:** r/DataHoarder title "pinterest", r/graphic_design ("moodboard", "pinterest") returned HTTP 422; r/datasets, r/learnmachinelearning, r/wallpapers, r/blender searches timed out or were not reached. Comments full-text search was very slow (timeouts).
- Primary pages read: LoRA Dataset Studio, TagGUI, img2dataset and fastdup READMEs; gallery-dl #9240 and #2855; PureRef handbook; Eagle homepage; Bulk Image Downloader homepage; offlinecreator checklist.
- **Failed:** civitai.com article 1746 (HTTP 403), academia.stackexchange.com (fetch refused), artificialguy.com (empty page).
- Falsifying queries run: "bulk image downloader useless duplicates low quality", "why not just use Google Images dataset scraping", "dataset scraping problems". They returned no usable first-hand critique (engine noise). The real counter-evidence found: the LoRA curation space is already crowded with free local tools, and at million-image scale ML researchers use img2dataset rather than a desktop app.
- Not covered: Discord communities (where many LoRA trainers talk), YouTube comments, Civitai article bodies, designer forums outside Reddit, wallpaper collectors.
