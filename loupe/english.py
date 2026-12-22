"""The search words in English, for the matching model: it only learned English. Uses MyMemory, a free translation service without an account.

Only the words themselves are sent, once per text: the answer is kept. Without an answer the search simply goes on with the words as they are."""
import asyncio
import re

URL = "https://api.mymemory.translated.net/get"
SCRIPTS = [("ja", r"[\u3040-\u30ff]"), ("ko", r"[\uac00-\ud7af\u1100-\u11ff]"), ("zh-CN", r"[\u4e00-\u9fff]"), ("ru", r"[\u0400-\u04ff]"), ("ar", r"[\u0600-\u06ff]"),
           ("he", r"[\u0590-\u05ff]"), ("el", r"[\u0370-\u03ff]"), ("th", r"[\u0e00-\u0e7f]"), ("hi", r"[\u0900-\u097f]"), ("bn", r"[\u0980-\u09ff]"),
           ("ta", r"[\u0b80-\u0bff]"), ("te", r"[\u0c00-\u0c7f]"), ("ka", r"[\u10a0-\u10ff]"), ("hy", r"[\u0530-\u058f]")]


def language(text, own):
    """The language to translate from: read from the letters, otherwise the one Loupe is shown in, otherwise the service has to guess."""
    for code, letters in SCRIPTS:
        if re.search(letters, text):
            if code == "ru" and re.search("[\u0456\u0457\u0454\u0491]", text, re.I):
                return "uk"
            return "fa" if code == "ar" and re.search("[\u067e\u0686\u0698\u06af]", text) else code
    own = (own or "en").split("-")[0].lower()
    return "autodetect" if own in ("en", "ja", "zh", "ko", "ru") else own


def readings(text, en):
    """The wordings the matching model should try. It knows some words of languages in our alphabet, and nothing of the others."""
    if not en:
        return [text]
    return [en] if any(re.search(letters, text) for _, letters in SCRIPTS) else [text, en]


def clean(text, answer):
    """The translation, or "" when it is no use: the same words, an error in words, or letters the model cannot read."""
    a = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&#?\w+;", " ", str(answer or ""))).strip(" .!?\"'")
    if not a or a.lower() == text.lower() or not re.search("[a-z]", a, re.I) or len(a) > max(120, 6 * len(text)):
        return ""
    if re.search(r"MYMEMORY|LANGPAIR|DISTINCT LANGUAGES|INVALID", a):
        return ""
    return "" if sum(ord(c) > 0x24f for c in a) > len(a) / 4 else a


def familiar(text, tokens):
    """Does the model know every word already? Then there is nothing to translate, and nothing has to leave this PC."""
    return text.isascii() and (tokens is None or all(len(tokens._word(w)) == 1 for w in re.findall("[a-z]+", text.lower())))


async def english(net, store, text, own="en", seconds=6, tokens=None):
    text = re.sub(r"\s+", " ", text or "").strip()[:200]
    if not text or not re.search(r"[^\W\d_]", text) or not store.settings().get("translate", True):
        return ""
    hit = store.q("select en from english where q=?", (text.lower(),))
    if hit:
        return hit[0]["en"]
    lang = language(text, own)
    if familiar(text, tokens):  # most likely English. Someone with a German Windows types "red car" too: read as German it became "Hawaiian Race"
        if lang == "autodetect":
            return ""
        lang = "autodetect"
    try:
        r = await asyncio.wait_for(net.get(URL, tries=1, params={"q": text, "langpair": f"{lang}|en"}), seconds)
        d = r.json()
    except Exception:
        return ""
    status = str(d.get("responseStatus") or "")
    if status == "200":
        got = clean(text, (d.get("responseData") or {}).get("translatedText"))
        if not got and any(re.search(letters, text) for _, letters in SCRIPTS):  # some first answers are the word itself
            got = next(filter(None, (clean(text, m.get("translation")) for m in (d.get("matches") or [])[:3] if isinstance(m, dict))), "")
    elif status == "403" and "DISTINCT" in str(d.get("responseDetails") or d.get("responseData")):
        got = ""  # it is English already
    else:
        return ""  # its daily limit, for example: ask again another time
    store.x("insert or replace into english(q, en) values(?, ?)", (text.lower(), got))
    return got
