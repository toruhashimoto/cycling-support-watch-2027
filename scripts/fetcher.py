"""公開ページの取得。安全のための制限をここにまとめる。"""
import hashlib
import ipaddress
import socket
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urlparse, quote, urlsplit, urlunsplit

SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer", "header", "iframe"}


class UnsafeURL(Exception):
    pass


def check_url(url, resolve=True):
    """http(s)以外、認証情報つき、内部向けのアドレスを拒否する。"""
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise UnsafeURL("http(s)以外のURL")
    if p.username or p.password or not p.hostname:
        raise UnsafeURL("ホスト名がない、または認証情報つき")
    host = p.hostname
    if host == "localhost" or host.endswith(".local") or "." not in host:
        raise UnsafeURL("内部向けのホスト名")
    addrs = []
    try:
        addrs = [ipaddress.ip_address(host)]
    except ValueError:
        if resolve:
            try:
                addrs = [ipaddress.ip_address(i[4][0]) for i in socket.getaddrinfo(host, None)]
            except socket.gaierror as e:
                raise UnsafeURL(f"名前解決に失敗: {e}")
    for a in addrs:
        if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified:
            raise UnsafeURL("内部向けのIPアドレス")
    return url


def ascii_url(url):
    s = urlsplit(url)
    return urlunsplit((s.scheme, s.netloc.encode("idna").decode() if not s.netloc.isascii() else s.netloc,
                       quote(s.path, safe="/%"), quote(s.query, safe="=&%"), ""))


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth and data.strip():
            self.out.append(" ".join(data.split()))


def visible_text(html):
    """本文の文字だけを取り出す。スクリプトやナビゲーションは捨てる。取り出した文字は実行しない。"""
    p = _Text()
    try:
        p.feed(html)
    except Exception:
        pass
    return "\n".join(p.out)


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class _NoRedirectOutside(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_robots = {}


def robots_allows(url, ua, timeout):
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                rp.parse(r.read(200000).decode("utf-8", "replace").splitlines())
        except Exception:
            rp.parse([])  # robots.txtが読めないときは制限なしとして扱う
        _robots[base] = rp
    return _robots[base].can_fetch(ua, url)


def fetch(url, settings, opener=None):
    """1ページを取得して結果を返す。例外は出さず、状態を返す。

    state: ok / partial(本文がほぼ空) / failed / blocked(robotsや安全確認で取得しない)
    """
    f = settings["fetch"]
    res = {"url": url, "state": "failed", "http": None, "hash": None, "chars": 0, "error": None}
    try:
        check_url(url)
        target = ascii_url(url)
        if not robots_allows(target, f["user_agent"], f["timeout_sec"]):
            res.update(state="blocked", error="robots.txtで許可されていない")
            return res
        op = opener or urllib.request.build_opener(_NoRedirectOutside)
        req = urllib.request.Request(target, headers={"User-Agent": f["user_agent"], "Accept-Language": "ja"})
        with op.open(req, timeout=f["timeout_sec"]) as r:
            res["http"] = r.status
            raw = r.read(f["max_bytes"] + 1)[: f["max_bytes"]]
        text = visible_text(raw.decode("utf-8", "replace"))
        res["chars"] = len(text)
        if len(text) < 80:
            res.update(state="partial", error="本文がほぼ空(画像だけ、またはスクリプトで描画)")
        else:
            res.update(state="ok", hash=text_hash(text))
    except UnsafeURL as e:
        res.update(state="blocked", error=str(e))
    except urllib.error.HTTPError as e:
        res.update(http=e.code, error=f"HTTP {e.code}")
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"[:200]
    finally:
        time.sleep(f.get("delay_sec", 0))
    return res
