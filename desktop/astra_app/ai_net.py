# -*- coding: utf-8 -*-
"""HTTP-клиент для Astra AI: фоновые GET-запросы поиска и загрузки страниц.

Учитывает ручной HTTP-прокси из настроек браузера (офисная/домашняя сеть),
блокирует локальные/приватные адреса, ограничивает размер ответа и время ожидания.
"""
import gzip
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 AstraAI/1.0"
)
MAX_BYTES = 1_200_000
TIMEOUT = 9.0

_PRIVATE_V4 = re.compile(
    r"^(?:127\.|10\.|192\.168\.|169\.254\.|0\.|172\.(?:1[6-9]|2\d|3[01])\.|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.)"
)


def is_private_host(host):
    h = (host or "").strip().strip("[]").lower()
    if not h:
        return True
    if h in ("localhost", "localhost.localdomain") or h.endswith(".local") or h.endswith(".localhost"):
        return True
    if h in ("::1", "::", "0:0:0:0:0:0:0:1"):
        return True
    if h.startswith(("fc", "fd", "fe80:", "::ffff:127.")):
        return True
    if ":" not in h and _PRIVATE_V4.match(h):
        return True
    return False


def _charset_from(content_type, raw):
    m = re.search(r"charset\s*=\s*[\"']?([\w\-]+)", content_type or "", re.I)
    if not m:
        head = raw[:4096].decode("latin-1", "ignore")
        m = re.search(r"charset\s*=\s*[\"']?([\w\-]+)", head, re.I)
    cs = (m.group(1).lower() if m else "utf-8")
    mapping = {
        "windows-1251": "cp1251", "win-1251": "cp1251", "cp-1251": "cp1251",
        "koi8-r": "koi8_r", "koi8-u": "koi8_u", "windows-1252": "cp1252",
        "iso-8859-5": "iso8859_5", "utf8": "utf-8",
    }
    return mapping.get(cs, cs)


def decode_body(raw, content_type=""):
    cs = _charset_from(content_type, raw)
    try:
        return raw.decode(cs, "replace")
    except Exception:
        try:
            return raw.decode("utf-8", "replace")
        except Exception:
            return raw.decode("cp1251", "replace")


def _proxy_url(settings):
    if not isinstance(settings, dict):
        return None
    if str(settings.get("proxyMode") or "off").lower() != "manual":
        return None
    if str(settings.get("proxyType") or "http").lower() == "socks5":
        # SOCKS5 для фонового HTTP-клиента Python недоступен — идём напрямую (WebView/Chromium использует SOCKS5)
        return None
    host = str(settings.get("proxyHost") or "").strip()
    try:
        port = int(settings.get("proxyPort") or 0)
    except Exception:
        port = 0
    if not host or not (1 <= port <= 65535):
        return None
    user = str(settings.get("proxyUser") or "")
    pwd = str(settings.get("proxyPassword") or "")
    if user or pwd:
        cred = urllib.parse.quote(user, safe="") + ":" + urllib.parse.quote(pwd, safe="")
        return "http://%s@%s:%d" % (cred, host, port)
    return "http://%s:%d" % (host, port)


def _once(clean, timeout, max_bytes, settings, accept_language):
    proxy = _proxy_url(settings)
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    try:
        handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    except Exception:
        pass
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(clean, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": accept_language,
        "Accept-Encoding": "gzip, identity",
        "Connection": "close",
    })
    result = {"ok": False, "status": 0, "url": clean, "finalUrl": clean, "body": "", "error": "", "headers": {}}
    try:
        with opener.open(req, timeout=float(timeout or TIMEOUT)) as resp:
            result["status"] = int(getattr(resp, "status", 0) or 0)
            result["finalUrl"] = resp.geturl() or clean
            result["headers"] = {k.lower(): v for k, v in dict(resp.headers.items()).items()}
            ctype = resp.headers.get("Content-Type", "")
            enc = (resp.headers.get("Content-Encoding", "") or "").lower()
            chunks = []
            total = 0
            while total < max_bytes:
                chunk = resp.read(min(65536, max_bytes - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            raw = b"".join(chunks)
            if enc == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            result["body"] = decode_body(raw, ctype)
            result["ok"] = 200 <= result["status"] < 300
    except urllib.error.HTTPError as exc:
        result["status"] = int(getattr(exc, "code", 0) or 0)
        result["error"] = "HTTP %s" % result["status"]
        try:
            result["headers"] = {k.lower(): v for k, v in dict(exc.headers.items()).items()} if exc.headers else {}
            raw = exc.read(65536) or b""
            result["body"] = decode_body(raw, exc.headers.get("Content-Type", "") if exc.headers else "")
        except Exception:
            pass
    except Exception as exc:
        result["error"] = (str(exc) or exc.__class__.__name__)[:160]
    return result


def fetch_url(url, timeout=TIMEOUT, max_bytes=MAX_BYTES, settings=None, accept_language="ru-RU,ru;q=0.9,en;q=0.7"):
    """Выполняет GET и возвращает dict: ok, status, url, finalUrl, body, error."""
    result = {"ok": False, "status": 0, "url": url, "finalUrl": url, "body": "", "error": ""}
    try:
        clean = (url or "").strip()
        parts = urllib.parse.urlsplit(clean)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Допустимы только http/https адреса")
        if is_private_host(parts.hostname):
            raise ValueError("Локальные адреса недоступны")
        # urllib.http.client требует ASCII-URL: кириллицу в пути/запросе экранируем
        try:
            clean.encode("ascii")
        except UnicodeEncodeError:
            clean = urllib.parse.quote(clean, safe=":/?#[]@!$&'()*+,;=-._~%")
        max_bytes = max(1024, min(int(max_bytes or MAX_BYTES), MAX_BYTES * 2))
        res = _once(clean, timeout, max_bytes, settings, accept_language)
        # 429 Too Many Requests: ждём столько, сколько просит сервер (до 2.5 с) и пробуем ещё раз
        if res.get("status") == 429:
            wait = 1.2
            try:
                wait = min(2.5, max(0.4, float(res.get("headers", {}).get("retry-after") or 1.2)))
            except Exception:
                wait = 1.2
            time.sleep(wait)
            res = _once(clean, timeout, max_bytes, settings, accept_language)
        res.pop("headers", None)
        result.update(res)
    except Exception as exc:
        result["error"] = (str(exc) or exc.__class__.__name__)[:160]
        result["ok"] = False
    return result
