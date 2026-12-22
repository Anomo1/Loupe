"""The one network layer: browser TLS fingerprint, per-host limits, private address guard, size caps."""
import asyncio
import json
import ipaddress
import socket
import time
import urllib.parse as up
import urllib.request

from curl_cffi import CurlOpt
from curl_cffi.requests import AsyncSession

MAX_BYTES = 40 * 1024 * 1024
# Image CDNs speak HTTP/2, so 10 requests share one connection; 500 images took 41 s at 4 and 20 s at 12 (tests/bench.py).
UA_PLAIN = "Loupe/0.4 (desktop image finder; https://github.com/Anomo1/Loupe)"
PER_HOST = int(__import__("os").environ.get("LOUPE_PER_HOST", "10"))
SLOW_HOST = 2  # a host that answered 429 (too many requests) gets this many from then on


class Refused(Exception):
    pass


class TooBig(Exception):
    pass


def host_of(url):
    try:
        return (up.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


_public_cache = {}
CACHE_SECONDS = 60


def _public_ip(host):
    """The address to connect to when every address of host is public, else None.

    The caller pins the connection to this address (CURLOPT_RESOLVE), so a DNS answer that changes
    between the check and the connection (DNS rebinding) cannot reach a private address."""
    hit = _public_cache.get(host)
    if hit and time.monotonic() - hit[1] < CACHE_SECONDS:
        return hit[0]
    ip = None
    try:
        try:
            addrs = [ipaddress.ip_address(host.strip("[]"))]
        except ValueError:
            addrs = [ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(host, None)]
        if addrs and all(a.is_global for a in addrs):
            ip = str(addrs[0])
    except (OSError, ValueError):
        ip = None
    if len(_public_cache) > 5000:
        _public_cache.clear()
    _public_cache[host] = (ip, time.monotonic())
    return ip


def _is_public(host):
    return _public_ip(host) is not None


def system_proxy():
    """The proxy set in Windows or in the environment. Many offices, schools and countries only reach the web through one."""
    try:
        p = urllib.request.getproxies()
    except Exception:
        return None
    one = p.get("https") or p.get("http") or p.get("all")
    if not one:
        return None
    return one if "://" in one else "http://" + one


class Net:
    def __init__(self):
        px = {"proxy": p} if (p := system_proxy()) else {}
        self.px = px
        self.s = AsyncSession(impersonate="chrome", timeout=25, max_clients=48, **px)
        # Untrusted image addresses use their own session. Its RESOLVE list pins every host to the public
        # address that check() approved, so a DNS answer that changes later (rebinding) is never used.
        self.si = AsyncSession(impersonate="chrome", timeout=25, max_clients=48, curl_options={CurlOpt.RESOLVE: []}, **px)
        # User-named APIs (image boards): plain User-Agent, same pinned addresses as the image session.
        self.su = AsyncSession(timeout=25, headers={"User-Agent": UA_PLAIN}, curl_options={CurlOpt.RESOLVE: []}, **px)
        self.pins = {}
        self._hosts = {}

    def _sem(self, host):
        sem = self._hosts.get(host)
        if sem is None:
            sem = self._hosts[host] = asyncio.Semaphore(PER_HOST)
        return sem

    async def check(self, url):
        """Refuses non-web and non-public addresses, and pins the host to the address it checked."""
        try:
            p = up.urlsplit(url)
            port = p.port or (443 if p.scheme == "https" else 80)
        except ValueError:
            raise Refused("not a web address")
        if p.scheme not in ("http", "https") or not p.hostname:
            raise Refused("not a web address")
        host = p.hostname.lower()
        ip = await asyncio.to_thread(_public_ip, host)
        if ip is None:
            raise Refused("private or unknown address")
        if ":" in ip:
            ip = f"[{ip}]"
        key = f"{host}:{port}"
        if self.pins.get(key) != ip:
            self.pins.pop(key, None)
            self.pins[key] = ip
            while len(self.pins) > 3000:
                self.pins.pop(next(iter(self.pins)))
            entries = []
            for k, v in self.pins.items():
                entries += [f"-{k}", f"{k}:{v}"]  # drop any older entry for the host, then add the checked one
            self.si.curl_options = {CurlOpt.RESOLVE: entries}
            if getattr(self, "su", None) is not None:
                self.su.curl_options = {CurlOpt.RESOLVE: entries}
        return ip

    async def get(self, url, tries=2, **kw):
        """GET for search pages and APIs (trusted fixed hosts)."""
        last = None
        for i in range(tries):
            try:
                async with self._sem(host_of(url)):
                    r = await self.s.get(url, **kw)
                if r.status_code in (429, 500, 502, 503, 504) and i + 1 < tries:
                    await asyncio.sleep(1.5 * (i + 1))
                    continue
                return r
            except Exception as e:  # curl errors: retry once, then raise
                last = e
                if i + 1 < tries:
                    await asyncio.sleep(1.0)
        raise last

    async def get_plain(self, url, **kw):
        """GET without the browser fingerprint, for APIs that ask bots to say who they are (Danbooru)."""
        if getattr(self, "sp", None) is None:
            self.sp = AsyncSession(timeout=25, headers={"User-Agent": UA_PLAIN}, **getattr(self, "px", {}))
        async with self._sem(host_of(url)):
            return await self.sp.get(url, **kw)

    async def post(self, url, **kw):
        async with self._sem(host_of(url)):
            return await self.s.post(url, **kw)

    async def get_json_checked(self, url, max_bytes=8 * 1048576):
        """JSON from an address the user named: every hop checked and pinned like an image, size capped."""
        for _hop in range(6):
            async with self._sem(host_of(url)):
                await self.check(url)  # inside the host limit: nothing can push the pin out before the request starts
                r = await self.su.get(url, headers={"Accept": "application/json"}, stream=True, allow_redirects=False)
                try:
                    if r.status_code in (301, 302, 303, 307, 308):
                        loc = r.headers.get("location")
                        if not loc:
                            raise Refused(f"HTTP {r.status_code} without a target")
                        url = up.urljoin(url, loc)
                        continue
                    body, _ = await self._read(r, max_bytes)
                finally:
                    await r.aclose()
            text = body.decode("utf-8", "replace")
            return json.loads(text) if text.strip() else None  # some APIs answer an empty body for "no results"
        raise Refused("too many redirects")

    async def fetch_image(self, url, referer=None, max_bytes=MAX_BYTES, accept=None, landed=None):
        """Download an image from an untrusted address. Returns (bytes, content_type).

        Redirects are followed here, one hop at a time, so every hop is checked and pinned.
        accept: another kind of file (a web page). landed: a list that gets the address after all redirects."""
        headers = {"Accept": accept or "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
        for _hop in range(6):
            if referer:  # like a browser: another site only hears which site the picture was on, never the whole address
                r0 = up.urlsplit(referer)
                headers["Referer"] = referer if r0.netloc == up.urlsplit(url).netloc else f"{r0.scheme}://{r0.netloc.rpartition('@')[2]}/"
            async with self._sem(host_of(url)):
                await self.check(url)  # inside the host limit: nothing can push the pin out before the request starts
                r = await self.si.get(url, headers=headers, stream=True, allow_redirects=False)
                try:
                    if r.status_code == 429:
                        self._hosts[host_of(url)] = asyncio.Semaphore(SLOW_HOST)  # be polite from now on
                    if r.status_code in (301, 302, 303, 307, 308):
                        loc = r.headers.get("location")
                        if not loc:
                            raise Refused(f"HTTP {r.status_code} without a target")
                        url = up.urljoin(url, loc)
                        continue
                    if landed is not None:
                        landed.append(url)
                    return await self._read(r, max_bytes)
                finally:
                    await r.aclose()
        raise Refused("too many redirects")

    async def _read(self, r, max_bytes):
                if r.status_code != 200:
                    raise Refused(f"HTTP {r.status_code}")
                size = int(r.headers.get("content-length") or 0)
                if size > max_bytes:
                    raise TooBig(f"{size // 1048576} MB")
                buf = bytearray()
                async for chunk in r.aiter_content():
                    buf += chunk
                    if len(buf) > max_bytes:
                        raise TooBig(f"over {max_bytes // 1048576} MB")
                return bytes(buf), (r.headers.get("content-type") or "").lower()

    async def close(self):
        for s in (self.s, self.si, getattr(self, "su", None), getattr(self, "sp", None)):
            if s is None:
                continue
            try:
                await s.close()
            except Exception:
                pass
