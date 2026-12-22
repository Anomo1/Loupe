# Changelog

## 0.4.0 (2026-12-22)
Loupe is now a normal program that anyone can install, in nine languages.
- **One setup file** (61 MB): no Python, no administrator rights, no command window. Before, it needed Python and several gigabytes of PyTorch. Uninstall from Windows as usual.
- **Any graphics card**: matching runs on NVIDIA, AMD and Intel (DirectML), and on the processor when there is none. At the first start Loupe checks that the graphics driver gives the right answer.
- **First download halved** to 819 MB. It shows how far it is, goes on where it stopped, checks the files and has a second address.
- **Nine languages**: English, Spanish, French, German, Dutch, Portuguese, Chinese, Japanese and Russian. It follows Windows, or choose one in Settings.
- **Search in almost any language**: the matching model only knows English, so other words are translated for it (MyMemory, can be switched off).
- **All images of a page**: type, paste or drop the address of a page, a board, a profile or a gallery in the search box. Sites that gallery-dl does not know are read directly, following "next page" links.
- **Sign-ins for pages you add**: from Firefox or a cookies.txt file. Off by default.
- **Find the pictures on your PC by describing them** in "Search your images". Off until you ask; nothing is sent.
- **Copy files**: Ctrl+C on a selection puts the files on the clipboard.
- A second try when a site or the line hiccups, and the checked preview is kept when the original is gone.
- A message when there is a new version (once a day, can be switched off).
- Loupe opens only once, fits small screens, remembers its size, and lights up in the taskbar when a search ends.
- "Search again" brings back every setting of that search. Up, Down, Home and End move through the images.
- Works behind a proxy that is set in Windows.
- Needs far less memory: about 2 GB instead of up to 4 GB.
- Fixed: Wikimedia changed the picture sizes it allows, so previews and large pictures from Commons failed; a site that is too busy (Openverse and Wikimedia now and then) was shown as "no results".
- Fixed: "Show" after saving a link list did nothing; two Ctrl+clicks on images could open the magnifier of Edge; long searches finished with sources that still said "paused".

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
