# Loupe competitor feature inventory (2026-12-18)

Decision served: which features to add so Loupe becomes the one app people use for bulk images.
Stop rule: about 40 tool calls, then write up. Coverage is a sample, not comprehensive (see search log).

Legend: **Fact** = read on the cited page. *Inference* = my reasoning, marked as such.
Loupe baseline (from the brief, not re-checked in code): keyword search over 17+ sources, like/not-like example images steering a CLIP ViT-L/14 judge, five dedupe layers (sha256, pHash, CLIP cosine) against run, history and PC folders, Fast/Best, pause/stop/get more/continue, rejection ledger, zoom viewer, remove with undo, zip to Downloads, settings.

## 1. Per-tool tables

### Bulk Image Downloader (BID)
| Field | Value |
|---|---|
| Features Loupe lacks | Queue Manager for unattended batch jobs on many URLs; browser extensions (Chrome, Firefox, Edge, Opera) that send the current page to the app; thumbnail-to-full-size link following on galleries and forums; filters out ads, pop-ups and redirects; preview thumbnails or full size before download |
| Price / model | $29.95 sale (normal $39.95), free trial; AlternativeTo lists it as freemium, one-time $30 perpetual |
| Platform | Windows + browser extensions |
| Most praised | Works on almost any gallery and is updated often: "One of the few image / gallery downloaders that works on a lot sites" (AlternativeTo review, Jan 2018) |
| Complaints | Queue manager crashes, freezes on galleries of 2000+ photos (AlternativeTo, Jul 2017); r/DataHoarder: stopped at 545 of 4,073 items with no way to set a start page; Instagram stops at about 60 posts; links vanish from queue; cannot rename files; user wants to export direct URLs to a text file instead of downloading |
| Sources | https://bulkimagedownloader.com/ , https://alternativeto.net/software/bulk-image-downloader/about , r/DataHoarder via arctic-shift (see log) |

### Imageye (Chrome extension)
| Field | Value |
|---|---|
| Features Loupe lacks | Grabs all images on the page you are looking at (incl. Instagram, Facebook, Pinterest, Twitter); filter by size, type, layout (orientation); convert WebP/JPEG/PNG on download; side panel and dark mode; Pro: Deep Scan for complex pages, Smart Filtering, Gallery View |
| Price / model | Free core, paid Pro (price not shown) |
| Platform | Chrome extension |
| Users / rating | 2,000,000 users, 4.83 from 16,888 ratings (chrome-stats, 2026-12-18) |
| Most praised | One click, no setup: testimonial "Imageye does all the heavy lifting for me"; chrome-stats summary of reviews: easy and convenient, saves time |
| Complaints | Some reviews mention incomplete site coverage and format trouble (chrome-stats summary, no quotes) |
| Sources | https://www.imageye.net/ , https://chrome-stats.com/d/agionbommeaifngbhincahgmoflcikhm |

### Fatkun Batch Download Image
| Field | Value |
|---|---|
| Features Loupe lacks | Batch grab from all open tabs at once (Alt+A); filter by resolution or link |
| Price / model | Not stated |
| Platform | Chrome extension, **removed from the Chrome Web Store on 2024-04-24** (falsifier: it is effectively dead) |
| Users / rating | about 800,000 users, 4.25 from 2,797 ratings (at removal) |
| Most praised | "Only useful tool for batch-extracting image links" (chrome-stats review summary) |
| Complaints | Privacy, data collection, embedded ads on sites; random file ordering and wrong numbering after an update; Alt+A sometimes saves duplicates |
| Sources | https://chrome-stats.com/d/nnjjahlikiabnchcpehcpkdeckfgnohf |

### Image Downloader (PactInteractive, Chrome/Edge/Brave)
| Field | Value |
|---|---|
| Features Loupe lacks | Works on the active page; filter by URL; save to a subfolder; rename on download; one-click single download; background download |
| Price / model | Free, open source (1k GitHub stars) |
| Platform | Chrome, Edge, Brave |
| Most praised | Not found on pages opened (Chrome Web Store blocked by consent redirect) |
| Sources | https://github.com/PactInteractive/image-downloader , https://github.com/PactInteractive/image-downloader/blob/master/USERGUIDE.md |

### Download All Images (several extensions share the name)
| Field | Value |
|---|---|
| Features Loupe lacks | Regex filter on file names; blacklist; min/max file size and width/height; choose what to do with unknown size/extension; gallery with checkboxes and bulk rename; custom zip name and directory; saves the image link list for later; copy all links to clipboard (search summary) |
| Price / model | Free |
| Platform | Chrome, Firefox, Edge |
| Most praised | Speed: pages with up to 160 images saved "almost instantly" (webextension.org guide) |
| Sources | https://webextension.org/blog/2022/04/17/download-all-images-extension.html |

### WFDownloader App
| Field | Value |
|---|---|
| Features Loupe lacks | Customizable crawler; link search modes (hyperlinks, images, videos, forum threads, open directory, crawler, programmable); saved site configs that make any site "supported" and can be exported to friends; infinite scroll, multi-page crawl, URL rewrites; batch link search queue with delays; **batch update** (download only what is new since last time); sequential URL pattern generation; links from clipboard or file; up to 20 parallel downloads; save progress and resume; proxies; cookies import or built-in browser for logged-in sites; export link lists |
| Price / model | Free |
| Platform | Windows, macOS, Linux |
| Most praised | Not verified: wfdownloader.xyz returns HTTP 403 to my fetcher, features above come from search-result text of its own FAQ/blog pages (pointer quality, not opened) |
| Sources | https://www.wfdownloader.xyz/faq (blocked 403), https://www.wfdownloader.xyz/blog/batch-link-search-how-to-queue-multiple-link-extractions-at-once (snippet only) |

### RipMe
| Field | Value |
|---|---|
| Features Loupe lacks | Re-rip an album to fetch only new content; download a range of URLs; auto-skip albums containing certain tags; built-in updater |
| Price / model | Free, open source (about 4.2k stars) |
| Platform | Windows, Linux, macOS (Java 21+) |
| Status (falsifier) | Still maintained but with limited time; Twitter/X and DeviantArt rippers marked broken; README warns rippers break when sites change |
| Most praised | Not found on pages opened |
| Sources | https://github.com/RipMeApp/ripme |

### gallery-dl
| Field | Value |
|---|---|
| Features Loupe lacks (Loupe already wraps it for gallery URLs) | Download archive in SQLite/PostgreSQL keyed by post ID; skip modes incl. "stop after N consecutive skips"; per-request sleep and sleep-429 backoff; file-filter Python expressions; conditional filename templates; cookies from browser profile with rotation; browser TLS/header emulation; retries and retry-codes; post-processors incl. Ugoira to video; OAuth for pixiv/deviantart; metadata JSON per post |
| Price / model | Free, open source |
| Platform | Cross-platform CLI |
| Most praised | "powerful file-naming capabilities" (README); third-party guide calls it the recommended tool for real bulk work but "Powerful but complex" (search snippet only) |
| Sources | https://github.com/mikf/gallery-dl , https://gdl-org.github.io/docs/configuration.html |

### JDownloader 2
| Field | Value |
|---|---|
| Features Loupe lacks | Start/stop/pause, bandwidth limits, auto-extract archives, plugin framework (page says "much more"; LinkGrabber, clipboard watch, remote control not stated on the page I opened) |
| Price / model | Free, open source, donations |
| Platform | Java (OS list not on page) |
| Most praised | Not found on pages opened; AlternativeTo ranks it the top BID alternative (search summary) |
| Sources | https://jdownloader.org/ |

### Hydrus Network
| Field | Value |
|---|---|
| Features Loupe lacks | Booru-style tagging with tens of thousands of tags; public tag repository (1B+ tags); **subscriptions** that rerun saved queries and stop at already-seen URLs, auto-adjusting check frequency; thread **watchers**; skips files previously deleted; layered bandwidth rules (no domain hit more than once per second by default); duplicate filter with side-by-side pair review, "better / same / alternate / false positive" decisions, metadata merge from worse to better file, search distance control, auto-resolution rules; Client API |
| Price / model | Free ("I don't charge for my software") |
| Platform | Desktop, source, Docker, Wine (OS list not on the intro page) |
| Most praised | Not found on pages opened (reddit lane for hydrus returned HTTP 422) |
| Sources | https://hydrusnetwork.github.io/hydrus/introduction.html , https://hydrusnetwork.github.io/hydrus/duplicates.html , https://hydrusnetwork.github.io/hydrus/getting_started_downloading.html |

### Eagle (eagle.cool)
| Field | Value |
|---|---|
| Features Loupe lacks | Browser extension with drag-save, batch save with size/format filters, Alt+right-click save, screenshots; clipboard paste into library; tags, nested folders, rule-based smart folders; star ratings, annotations; Find Duplicates and merge; Actions (re-runnable organize steps); color search; filter by color/shape/rating; reverse image search (Google, Bing, Yandex, TinEye); AI search by description and look-alikes; AI Action to tag/rename/foldering in bulk; MCP so AI agents use the library; hover preview, spacebar preview; plugins (background remover, format converter, compressor, high-res finder, crop, AI upscaler, AI eraser, comparator); password folders; cloud sync via folder |
| Price / model | One-time payment, "Pay once, no subscription", 30-day trial (amount not on page; /pricing 404) |
| Platform | macOS, Windows |
| Most praised | Not quoted on the page; the page leads with collect + organize + search |
| Sources | https://en.eagle.cool/ |

### PureRef
| Field | Value |
|---|---|
| Features Loupe lacks | Infinite reference board: drag from disk/browser/clipboard, stay-on-top, arrange and align, desaturate toggle, notes |
| Price / model | Not stated on home page ("Support us" link) |
| Platform | Windows, Mac, most Linux |
| Sources | https://www.pureref.com/ |

### Pinterest downloaders (PinBoard as the opened example)
| Field | Value |
|---|---|
| Features Loupe lacks | Whole board download incl. GIFs and videos (MP4); board sections as folders; private/secret boards via in-app login; skips pins already downloaded; automatic daily/weekly backups that never delete; grid preview and pick |
| Price / model | Free first 25 pins; Pro $19 one-time, 3 machines, 14-day refund |
| Platform | macOS 13+, Windows 10/11, Linux AppImage |
| Most praised | Time saved; "I'm already loving it!!"; 200+ Pro customers (page claim) |
| Other tools (search snippets only, not opened) | Bulk Downloader for Pinterest rewrites links to originals with fallback originals > 1200px > 736px; Pin Toolbox saves boards as ZIP or PDF |
| Sources | https://www.getpinboard.com/ |

### Cosmos / Are.na / mymind (visual collectors)
| Tool | Features Loupe lacks | Price | Platform | Source |
|---|---|---|---|---|
| Cosmos | Color search; "find similar" from an image; collections; AI-image filter (show, blur or hide AI-generated); collaboration; save from anywhere | Free to join | iOS (only link on page) | https://www.cosmos.so/ |
| Are.na | Channels, reuse a block in many collections, search across all users; bulk ops on paid tier; API | Free 200 blocks; $7/mo or $70/yr; Plus Plus $150/yr | Web, iOS, Android, Chrome/Safari/Firefox | https://www.are.na/about |
| mymind | No folders, auto-organized; search by color, keyword, brand, date; Smart Spaces auto-sort; extension | Free signup, paid tier (price page not opened) | iOS, Android, macOS, Chrome/Edge/Safari | https://mymind.com/ |

### AI training dataset tools
| Tool | Features Loupe lacks | Price | Platform | Source |
|---|---|---|---|---|
| img2dataset | 100M URLs in 20h on one machine (about 1,350 img/s in a benchmark); resize modes (keep, pad square, keep ratio, center crop); outputs files, WebDataset tar, Parquet, TFRecord; min size, max area, max aspect filters; respects X-Robots-Tag noai/noimageai by default; captions + per-sample JSON/Parquet metadata; resume/incremental | Free OSS | Python, Spark, Ray | https://github.com/rom1504/img2dataset |
| Dataset Tag Editor (A1111) | Auto-tag with BLIP, BLIP2, GIT, DeepDanbooru, WD1.4 taggers; batch append/replace/remove tags with regex; AND/OR tag filters; batch sort tags; save as .txt or kohya JSON | Free OSS | A1111 extension | https://github.com/toshiaki1729/stable-diffusion-webui-dataset-tag-editor |
| kohya_ss | Florence-2 captioning; dataset balancing; group images; multi-resolution configs; masked-loss datasets | Free OSS | Python GUI | https://github.com/bmaltais/kohya_ss |
| LoRA dataset builders (search summary, repos not opened) | Scrape > validate > dedupe > quality filter > crop/resize > tag > trigger word > export (lora-data-maker); face/subject-detected crop, watermark removal, near-dup report (Lora-Dataset-Caption-Suite); pHash/SSIM/embedding dedupe + export to kohya_ss, ai-toolkit, SimpleTuner (DatasetForge) | Mostly free | Various | snippet pointers only, see log |

## 2. Features a top bulk-image app must have that Loupe lacks (deduplicated, ranked)

Ranking is my inference: (how many tools have it or users asked) x (fit with Loupe's "N good unique images for keywords" promise) / effort. Effort: S = days, M = 1 to 2 weeks, L = more.

1. **Browser extension: "send this page / this board / these tabs to Loupe"**. One-click hand-off of the current page, Pinterest board or all open tabs into a Loupe run with the same judge and dedupe. Asked/have: BID, Imageye (2M users), Fatkun (Alt+A all tabs), Eagle, PinBoard. Effort M.
2. **Subscriptions / watch mode ("keep this topic fresh")**. Save a query or gallery, rerun on a schedule, fetch only new items, stop at already-seen. Have: Hydrus subscriptions, WFDownloader batch update, RipMe re-rip, PinBoard daily/weekly backups. Effort M.
3. **Batch queue of many jobs with per-job N, start page and resume**. Paste 50 keywords or URLs, run unattended, survive crashes, set a starting page. Asked: r/DataHoarder (BID stopped at 545/4,073, no start page; queue crashes), WFDownloader batch link search. Effort M.
4. **Thumbnail-to-original resolver everywhere**. Always rewrite to the largest original (Pinterest originals > 1200 > 736 fallback, follow thumbnail links on forums). Asked: r/DataHoarder "download images linked from thumbnails", Coppermine thumbnails only; BID headline "FULL SIZED". Effort M.
5. **Logged-in sources via browser cookies**. Read cookies from the user's browser (with rotation) for Pinterest private boards, Pixiv, DeviantArt, Instagram. Have: gallery-dl cookies-from-browser + OAuth, WFDownloader built-in browser, PinBoard login. Effort S (gallery-dl already supports it).
6. **Duplicate review UI with "keep the better one" and metadata merge**. Side-by-side pairs, choose better/same/alternate/false positive, auto-prefer higher resolution, adjustable similarity distance. Have: Hydrus duplicate filter, Eagle Find Duplicates, Image Downloader "remove duplicates". Effort M.
7. **Rich filters before and after: min/max width, height, file size, aspect, orientation, format, regex/blacklist on URL and name, colour**. Have: Imageye, Download All Images, img2dataset, Eagle colour filter, BID hide-by-size request on r/DataHoarder. Effort S.
8. **Filename templates and folder rules**. Rename by pattern ({query}_{n}_{source}_{w}x{h}), subfolder per source/keyword/board section, fixed ordering and numbering. Asked: r/DataHoarder "BID can't rename", Fatkun numbering complaints; have: gallery-dl, Image Downloader, Download All Images. Effort S.
9. **Dataset export mode for AI training**. Crop/resize modes (center crop, pad square, buckets), auto-caption (Florence-2, WD14, BLIP), trigger word, export to kohya_ss / ai-toolkit / WebDataset / Parquet with per-image JSON metadata. Have: img2dataset, kohya_ss, Dataset Tag Editor, DatasetForge. Effort L.
10. **Per-image metadata sidecar and source credit**. Save URL, page, author, licence, caption, CLIP score, query in JSON/CSV; licence filter (CC0/CC-BY only) with auto attribution file. Have: gallery-dl metadata, img2dataset per-sample JSON. Effort S.
11. **Export link list instead of downloading**. Copy or save all final URLs to text/CSV for other tools. Asked: r/DataHoarder BID queue thread; have: WFDownloader, Download All Images. Effort S.
12. **Polite networking: per-domain rate limits, 429 backoff, retries, proxies, robots/X-Robots-Tag noai respect**. Prevents bans that kill runs. Have: Hydrus bandwidth rules, gallery-dl sleep-429/retries, WFDownloader proxies/delays, img2dataset opt-out headers. Effort S to M.
13. **Library with tags, ratings, smart folders and colour/AI search over everything Loupe ever downloaded**. Have: Eagle, Hydrus, mymind, Cosmos. Effort L. (*Inference*: Loupe already has CLIP embeddings of every image, so text and "more like this" search over history is mostly an index + UI job.)
14. **"More like this" from any result**. Click an image to make it a positive example and pull more look-alikes (reverse image search on Yandex/Bing/TinEye plus CLIP). Have: Cosmos find similar, Eagle AI look-alikes and reverse search. Effort M.
15. **Format conversion and post-processing on save**. WebP/AVIF to JPG/PNG, strip EXIF, compress, upscale low-res keepers, background removal. Have: Imageye convert, Eagle plugins (converter, compressor, AI enlarger, bg remover). Effort S (convert) to M (upscale).
16. **AI-generated image filter (show, blur, hide)**. Have: Cosmos. Effort M (detector model). *Inference*: big value for reference and dataset users who want real photos.
17. **Watermark / text overlay detection and rejection or removal**. Have: Lora-Dataset-Caption-Suite (snippet). Effort M.
18. **Video and GIF support (Pinterest video pins, Ugoira)**. Have: PinBoard MP4, gallery-dl Ugoira, Eagle video. Effort M.
19. **Reference board / mood board export**. Drop the final set onto an infinite canvas or PDF/contact sheet. Have: PureRef, Pin Toolbox PDF. Effort M.
20. **Sequential URL pattern generator and open-directory crawl**. For scans and archives (r/DataHoarder Library of Congress TIFF thread). Have: WFDownloader. Effort S.
21. **Shareable recipes / site configs**. Export a run's sources, filters and example images so a friend can reproduce it. Have: WFDownloader exportable configs. Effort S.
22. **API / MCP so other apps and AI agents drive Loupe**. Have: Hydrus Client API, Eagle MCP, Are.na API. Effort M.
23. **Speed target from img2dataset**: async download pool with hundreds of connections and resize-in-worker. *Inference*: Loupe's ceiling is the judge, not the network; batching CLIP on GPU is the lever. Effort M.

## 3. What users say they wish existed (pointers)

- Filter BID results by size or type (r/DataHoarder, "Bulk Image Downloader - hide images in result?").
- Follow thumbnails to full size (r/DataHoarder, "Bulk image downloader that can download images linked from thumbnails").
- Export direct image URLs to a text file to edit them (r/DataHoarder BID queue manager thread).
- Set a starting page and not stop part-way (r/DataHoarder, BID stopped at 545 of 4,073).
- Easy, no-Docker, no-CLI tool for whole profiles (r/DataHoarder "Mass pictures and videos download for Noob").
- Sequential renaming that works (r/DataHoarder Google Sites thread).
- Smaller curated, quality-filtered sets beat big scrapes (r/StableDiffusion, 248-point training post); "cull" tool shared: scrape, dedupe, caption, quality and topic score gates.

## 4. Search log

- SearXNG: 1 batch of 12 queries (features, alternatives, problems for BID, Imageye, Fatkun, WFDownloader, Hydrus, Eagle, img2dataset, kohya, tag editor, gallery-dl). **Blocked**: every engine timed out or was suspended (google, duckduckgo, brave, qwant, bing). 0 results.
- WebSearch (fallback): 6 queries: DataHoarder BID vs gallery-dl; WFDownloader features; Pinterest board downloader; LoRA dataset builder; Download All Images; (results used only as pointers unless the page was opened).
- Pages opened and used: bulkimagedownloader.com; alternativeto.net BID about; imageye.net; chrome-stats Imageye and Fatkun; github gallery-dl README; gdl-org config docs (first 100k chars of 240k); github RipMe; jdownloader.org; hydrus intro, duplicates, downloading pages; en.eagle.cool; pureref.com; getpinboard.com; cosmos.so; are.na/about; mymind.com; github img2dataset; dataset tag editor; kohya_ss; PactInteractive image-downloader README + USERGUIDE; webextension.org Download All Images guide; arctic-shift r/DataHoarder "bulk image downloader" (first 100k of 114k chars) and r/StableDiffusion "dataset scraping tool".
- **Blocked / failed**: Chrome Web Store (consent redirect, all listings); wfdownloader.xyz and /faq (HTTP 403); bulkimagedownloader.com /features and /about (404); en.eagle.cool/pricing (404); DatasetForge itch.io pages (404); arctic-shift first two calls (429), title= param and r/DataHoarder hydrus query (422); gallery-dl GitHub feature-request label query (0 results, label name probably differs).
- **Not covered / omitted**: Image Downloader Chrome store praise and user count; JDownloader LinkGrabber details; Eagle price amount; PureRef price; mymind price; WFDownloader primary page (only snippets); LoRA dataset repos opened individually; Cosmos Pinterest import; hydrus reddit sentiment; "<tool> failed/discontinued" queries beyond Fatkun removal and RipMe broken rippers (SearXNG down). Coverage is a sample.
