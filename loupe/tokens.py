"""Turns words into the numbers CLIP reads (its byte-pair encoding), from the model's own tokenizer.json. No extra package needed."""
import json
import re
import unicodedata

SHORT = ("'s", "'t", "'re", "'ve", "'m", "'ll", "'d")
START, END, LONGEST = 49406, 49407, 77


def _bytes():
    """CLIP writes every byte as a visible character."""
    keep = [*range(33, 127), *range(161, 173), *range(174, 256)]
    table, n = {b: chr(b) for b in keep}, 0
    for b in range(256):
        if b not in table:
            table[b] = chr(256 + n)
            n += 1
    return table


def _pieces(s):
    """Runs of letters, single digits, runs of other signs, and the short English endings such as 's."""
    i, n = 0, len(s)
    kind = lambda c: " " if c.isspace() else unicodedata.category(c)[0]  # noqa: E731
    while i < n:
        end = next((e for e in SHORT if s.startswith(e, i)), None)
        k = kind(s[i])
        if end:
            yield end
            i += len(end)
        elif k == " ":
            i += 1
        elif k == "N":
            yield s[i]
            i += 1
        else:
            j = i + 1
            while j < n and ((kind(s[j]) == "L") if k == "L" else kind(s[j]) not in " LN"):
                j += 1
            yield s[i:j]
            i = j


class Tokens:
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            m = json.load(f)["model"]
        self.vocab = m["vocab"]
        self.rank = {tuple(x.split(" ")) if isinstance(x, str) else tuple(x): i for i, x in enumerate(m["merges"])}
        self.table = _bytes()
        self.known = {}

    def _word(self, w):
        if w in self.known:
            return self.known[w]
        b = [self.table[x] for x in w.encode("utf-8")]
        parts = [*b[:-1], b[-1] + "</w>"]
        while len(parts) > 1:
            best = min(zip(parts, parts[1:]), key=lambda p: self.rank.get(p, 1 << 30))
            if best not in self.rank:
                break
            out, i = [], 0
            while i < len(parts):
                if i + 1 < len(parts) and (parts[i], parts[i + 1]) == best:
                    out.append(parts[i] + parts[i + 1])
                    i += 2
                else:
                    out.append(parts[i])
                    i += 1
            parts = out
        self.known[w] = ids = [self.vocab.get(p, END) for p in parts]
        return ids

    def __call__(self, text):
        s = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).lower()
        ids = [t for w in _pieces(s) for t in self._word(w)]
        return [START, *ids[:LONGEST - 2], END]
