# Loupe

Type what you want and how many. Loupe searches 25 image sources at once and keeps only images that match your words. It skips duplicates and images you already have, and saves exactly that many to a folder.

A free Windows desktop app. Everything runs on your PC: no account, no API keys, no tracking.

![A finished search: 40 images of a mountain lake at sunrise](docs/run.png)

## What it does

- **Exactly N images.** Ask for 25 or 2,500. Loupe keeps searching deeper and across more sources until the folder holds that many, or it tells you why it ran out.
- **Only what you meant.** A CLIP model on your GPU checks every image against your words. It drops text pages, screenshots, logos and off-topic results, and honours "leave out" words.
- **Examples, if you want them.** Before a search, mark a few quick picks as "like this" or "not this", or drop in your own files. Loupe then looks for images like them.
- **No duplicates, anywhere.** Exact copies, resized or recompressed copies and edited look-alikes are skipped within a search, against every earlier search, and against the pictures already on your PC.
- **Fast or Best.** Fast saves as it goes. Best collects more than you asked for and keeps the top matches.
- **Free to use only.** One switch limits the search to licensed sources. Every image keeps its licence, and every folder gets a CREDITS.txt.
- **Skips watermarked stock previews** (on by default).
- **Many searches at once**, one per line. They run one after another. Any search can check for new images daily.
- **Search your images.** Find anything you ever saved by describing it.
- **Export** a LoRA training set (square crops around the subject, captions, kohya folder layout) or a CSV of links.
- **A viewer** with zoom, licence and source links, copy image, remove with undo, and "more like this".

![The viewer with size, source, licence and actions](docs/viewer.png)

## Sources

| Group | Sources |
|---|---|
| Social and art | Pinterest, Tumblr, DeviantArt, Imgur, Flickr, Bluesky, ArtStation, Pixiv, Mastodon |
| Whole web | Bing, Yandex, Brave, Daum, your own SearXNG |
| Free photos | Pexels, Pixabay, StockSnap, Wikimedia Commons, Openverse, Wallhaven |
| Museums | Art Institute of Chicago |
| Anime and art boards | Danbooru, Safebooru, Yande.re, Konachan |

You can also add:
- **Any website**, through web search with `site:`.
- **Any image board** that runs Danbooru, Gelbooru or Moebooru. Type its address and Loupe works out which engine it uses.
- **Reddit communities**, through a public archive.
- **Any gallery or profile page** on the 250+ sites [gallery-dl](https://github.com/mikf/gallery-dl) supports.
- **Look-alikes of your example images.**

Sites that only show images after you log in (Instagram, Facebook, X) are not included. Loupe never logs in anywhere.

![The sources menu](docs/sources.png)

## Install

You need Windows 10 or 11 and Python 3.10, 3.11 or 3.12 from [python.org](https://www.python.org/downloads/). An NVIDIA graphics card makes matching much faster, but it is not required.

1. Download this repository (Code, then Download ZIP) and unzip it, or run `git clone https://github.com/Anomo1/Loupe`.
2. Double-click `setup.cmd`. It installs everything into a `venv` folder inside Loupe, builds `Loupe.exe`, and puts a shortcut on your desktop.
3. Start Loupe. The first start downloads the matching model once (about 1.7 GB).

To update, download the new version and run `setup.cmd` again. Your searches and settings live in the `data` folder, so keep it.

## Use

1. Type what you are looking for, choose how many, and press **Find**.
2. Optional: press **Show me examples first** to mark what you mean.
3. Watch the folder fill up. **What happened** lists every image that was left out and why.

Keys: `/` search, `Enter` find, arrow keys to move, `Ctrl+A` select all, `Delete` remove (with undo), `Esc` close. In the viewer, `E` uses the image as an example and `O` shows it in its folder.

Images go to `Pictures\Loupe\<your words>` unless you choose another folder in Settings. Each folder also gets a `loupe.json` with the source, page, licence and size of every image.

## Using images responsibly

Loupe finds images. It does not give you the right to use them. Check the licence of each image (shown in the viewer and in CREDITS.txt) before you publish anything, or switch on **Free to use only**. Loupe sends no more requests to a site than a browser would, and slows down for any site that asks it to.

## How it works

Every source is searched page by page, all at the same time. Each result goes through:
1. A first check on the address: already seen, blocked site, too small.
2. A small preview is downloaded and judged by CLIP against your words and examples.
3. Duplicate checks: exact copies, near copies and look-alikes.
4. Only images that pass all checks get their full-size file downloaded.

A single CLIP model on the GPU judges images in batches. On an RTX 4060 Ti, 500 images take about 20 seconds and 1,000 about 50 seconds. Speed depends on your connection and on the sources.

The code is plain Python (FastAPI, asyncio, curl_cffi) with a vanilla JavaScript interface shown in a pywebview window. There is no build step.

## Tests

```
venv\Scripts\python tests\test_all.py
```

Offline tests with a fake model: the matching rules, duplicate layers, the network guard, the run controller, the board readers and the local server. They run on every push. `tests/live_sources.py` checks every source live.

## Credits

- [CLIP ViT-L/14](https://github.com/openai/CLIP) by OpenAI (MIT)
- [LAION improved aesthetic predictor](https://github.com/christophschuhmann/improved-aesthetic-predictor) (Apache-2.0), used for the "best looking" order
- [gallery-dl](https://github.com/mikf/gallery-dl) (GPL-2.0), run as a separate program for gallery pages
- [curl_cffi](https://github.com/lexiforest/curl_cffi), [pywebview](https://pywebview.flowrl.com/), [FastAPI](https://fastapi.tiangolo.com/)

## License

MIT. See [LICENSE](LICENSE).
