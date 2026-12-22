# Loupe

Type what you want and how many. Loupe searches 25 image sources at once and keeps only images that match your words. It skips duplicates and images you already have, and saves exactly that many to a folder. Or paste the address of a page and get every image on it.

A free Windows app with a normal setup. No account, no API keys, no tracking.

**[Download LoupeSetup.exe](https://github.com/Anomo1/Loupe/releases/latest/download/LoupeSetup.exe)** (61 MB, Windows 10 or 11, 64-bit)

![A finished search: 40 images of a mountain lake at sunrise](docs/run.png)

## What it does

- **Exactly N images.** Ask for 25 or 2,500. Loupe keeps searching deeper and across more sources until the folder holds that many, or it tells you why it ran out.
- **All images of a page.** Paste the address of a Pinterest board, a profile, a gallery or any other page and press Find. Loupe takes the large version of every image on it.
- **Your language.** The app speaks English, Spanish, French, German, Dutch, Portuguese, Chinese, Japanese and Russian. You can search in almost any language.
- **Only what you meant.** A CLIP model on your own PC checks every image against your words. It drops text pages, screenshots, logos and off-topic results, and honours "leave out" words.
- **Examples, if you want them.** Before a search, mark a few quick picks as "like this" or "not this", or drop in your own files. Loupe then looks for images like them.
- **No duplicates, anywhere.** Exact copies, resized or recompressed copies and edited look-alikes are skipped within a search, against every earlier search, and against the pictures already on your PC.
- **Fast or Best.** Fast saves as it goes. Best collects more than you asked for and keeps the top matches.
- **Free to use only.** One switch limits the search to licensed sources. Every image keeps its licence, and every folder gets a CREDITS.txt.
- **Skips watermarked stock previews** (on by default).
- **Many searches at once**, one per line. They run one after another. Any search can check for new images daily.
- **Search your images.** Find anything you ever saved by describing it. Switch on **Pictures on this PC** and the same search finds your own photos too, without sending them anywhere.
- **Export** a LoRA training set (square crops around the subject, captions, kohya folder layout) or a CSV of links.
- **A viewer** with zoom, licence and source links, copy image, remove with undo, and "more like this". Copy a selection as files and paste it into a folder or a chat.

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
- **Any page with images.** Loupe uses [gallery-dl](https://github.com/mikf/gallery-dl) for the hundreds of sites it knows, and reads the page itself for all others.
- **Look-alikes of your example images.**

Some pages only show their images after you sign in (Instagram, Facebook, X, private boards). Loupe never asks for a password. In Settings you can let it use your sign-ins from Firefox, or a cookies.txt file, for the pages you add yourself.

![The sources menu](docs/sources.png)

## Install

1. Download [LoupeSetup.exe](https://github.com/Anomo1/Loupe/releases/latest/download/LoupeSetup.exe) and open it. It needs no administrator rights and installs for your account only.
2. Windows may say "Windows protected your PC", because the setup is not signed with a paid certificate. Choose **More info**, then **Run anyway**. The SHA-256 of the file is on the [release page](https://github.com/Anomo1/Loupe/releases/latest).
3. The first start downloads the matching model once (819 MB). You can already search meanwhile: Loupe waits for the model, or skips the topic check if you prefer.

Any graphics card that supports DirectX 12 makes matching fast (NVIDIA, AMD or Intel). Without one Loupe uses the processor, which is slower but gives the same results.

To update, open the new setup: your searches and settings stay. Loupe tells you when there is a new version and never installs anything by itself. To remove it, use Settings, Apps in Windows. Your images are never removed.

**Coming from 0.3?** Install 0.4, close it, and copy what is in the old `data` folder to `%LOCALAPPDATA%\Loupe`.

## Use

1. Type what you are looking for, or paste the address of a page. Choose how many (or **All of them** for a page) and press **Find**.
2. Optional: press **Show me examples first** to mark what you mean.
3. Watch the folder fill up. **What happened** lists every image that was left out and why.

Keys: `/` search, `Enter` find, arrow keys to move, `Ctrl+A` select all, `Ctrl+C` copy the files, `Delete` remove (with undo), `Esc` close. In the viewer, `E` uses the image as an example and `O` shows it in its folder.

Images go to `Pictures\Loupe\<your words>` unless you choose another folder in Settings. Each folder also gets a `loupe.json` with the source, page, licence and size of every image.

## Using images responsibly

Loupe finds images. It does not give you the right to use them. Check the licence of each image (shown in the viewer and in CREDITS.txt) before you publish anything, or switch on **Free to use only**. Loupe sends no more requests to a site than a browser would, and slows down for any site that asks it to.

## How it works

Every source is searched page by page, all at the same time. Each result goes through:
1. A first check on the address: already seen, blocked site, too small.
2. A small preview is downloaded and judged by CLIP against your words and examples.
3. Duplicate checks: exact copies, near copies and look-alikes.
4. Only images that pass all checks get their full-size file downloaded.

A single CLIP model on the graphics card judges images in batches. On an RTX 4060 Ti, 500 images take about 20 seconds and 1,000 about 50 seconds. Speed depends on your connection and on the sources.

The code is plain Python (FastAPI, asyncio, curl_cffi, ONNX Runtime) with a vanilla JavaScript interface shown in a pywebview window.

## What leaves your PC

- Your search words go to the sources you switched on, like when you search there yourself.
- The matching model only knows English. Words it does not know, and all words when Loupe is not set to English, go once to the free translation service [MyMemory](https://mymemory.translated.net). This also counts for words you type in Search your images. You can switch it off in Settings.
- Example images stay on your PC. Only "look-alikes" (which you can switch off) gives the web address of an example you liked to Yandex.
- Once a day Loupe asks GitHub whether there is a new version. You can switch this off too.

Nothing else is sent. Your pictures and what is on them never leave the PC.

## From source

You need Python 3.12.

```
git clone https://github.com/Anomo1/Loupe
cd Loupe
py -3.12 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python -m loupe.app
```

`venv\Scripts\python installer\release.py` builds `dist\LoupeSetup.exe`. It also needs PyInstaller and [Rust](https://rustup.rs).

## Tests

```
venv\Scripts\python tests\test_all.py
```

Offline tests with a fake model: the matching rules, duplicate layers, the network guard, the page reader, the model download, the run controller, the board readers, the languages and the local server. They run on every push. `tests/live_sources.py` checks every source live. `tests/cold_install.py` installs the finished setup in an empty folder and uses it like a stranger would.

## Credits

- [CLIP ViT-L/14](https://github.com/openai/CLIP) by OpenAI (MIT), as [ONNX files](https://huggingface.co/Xenova/clip-vit-large-patch14) by Xenova
- [LAION improved aesthetic predictor](https://github.com/christophschuhmann/improved-aesthetic-predictor) (Apache-2.0), used for the "best looking" order
- [gallery-dl](https://github.com/mikf/gallery-dl) (GPL-2.0), run as a separate program for gallery pages
- [curl_cffi](https://github.com/lexiforest/curl_cffi), [pywebview](https://pywebview.flowrl.com/), [FastAPI](https://fastapi.tiangolo.com/)

## License

MIT. See [LICENSE](LICENSE).
