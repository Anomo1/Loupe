# Changelog

## 0.3.0 (2026-12-18)
First public release.
- Image boards: type the address of any board that runs Danbooru, Gelbooru or Moebooru (thousands of art and anime boards) and Loupe finds out which engine it runs and searches it. Yande.re and Konachan are built in. Requests to boards you name are checked like image downloads (no private addresses, every redirect checked).
- One-click setup (setup.cmd): Python environment, the GPU or CPU build of PyTorch, Loupe.exe and a desktop shortcut. run.cmd starts it.
- The look score downloads its small model (3.7 MB) on first use instead of needing it in place.
- Tests run on every push (GitHub Actions, Windows, offline).

## 0.2.0 (2026-12-18)
Faster and much wider, after researching competitors, users, speed and sources (research/).
- Speed: judges each candidate on the source's small preview first and downloads the original only for winners; Best mode downloads originals only for the top N. 32 downloads at once, 10 per site, slower for any site that asks (HTTP 429). Measured on this PC: 500 images in 20 s (was 42 s), 1,000 in 51 s, 100 in Best mode in 17 s (was 41 s). CLIP runs with fused attention.
- Sources: Bluesky, ArtStation, Mastodon, Daum (Korean web), StockSnap, Art Institute of Chicago, Danbooru, Reddit communities, and look-alikes of every liked example (Yandex). 23 sources in total plus any website and any gallery page.
- Free to use only: licensed sources, a licence on every image, and CREDITS.txt in every folder.
- Several searches at once, one per line, run one after another.
- Check daily: a search can add new images once a day while Loupe is open.
- Search your images: find anything you ever saved by describing it.
- Export a LoRA training set (square crops around the subject, captions, kohya folder) or a link list (CSV).
- Skip images that look watermarked (on by default; catches about 4 in 10 stock previews and drops no clean ones in our test).
- Fixed: Best mode now keeps the highest scores, not the quickest downloads; searches waiting in line survive a restart; the viewer removes the image it shows after a re-sort; phone photos stay upright and keep their colours in save-as and training sets; link lists cannot run as spreadsheet formulas.
- Order by best match, best looking or largest; refill after removing; progress in the window title; smooth grids with thousands of images; menus become bottom sheets on narrow windows; Loupe stops cleanly when the disk is nearly full; save as JPEG, PNG or WebP; {w} and {h} in file names.

## 0.1.0 (2026-12-18)
First version.
- Type words and a count; Loupe fills a folder with exactly that many images from Pinterest, Tumblr, DeviantArt, Imgur, Flickr, Yandex, Brave, Wallhaven, Pexels, Pixabay, Wikimedia Commons, Openverse, optional Pixiv, Safebooru and local SearXNG, any website through site: search, and any gallery page through gallery-dl.
- Optional examples before a search: quick picks to mark "like this" or "not this", your own files, pasted images or image addresses.
- No duplicates: exact copies, resized or recompressed copies and edited look-alikes are skipped within a search, against every earlier search, and against folders on the PC (Pictures by default).
- CLIP ViT-L/14 on the GPU keeps images on topic, drops text pages and screenshots, and honours "leave out" words.
- Fast and Best modes, pause, stop, get more, continue after a restart, a ledger that explains every image that was left out, and the real error of each source.
- Viewer with zoom, info, licence and source links, remove with undo, copy image or path, use as example, more like this. Multi-select, zip to Downloads, settings.
