"""Разбор пользовательского ввода омнибокса: URL или поисковый запрос, регионы и язык."""
import re
from urllib.parse import quote

SEARCH_ENGINES = {
    "google": "https://www.google.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
    "yandex": "https://yandex.ru/search/?text={q}",
    "bing": "https://www.bing.com/search?q={q}",
}

SEARCH_LABELS = {
    "google": "Google",
    "duckduckgo": "DuckDuckGo",
    "yandex": "Яндекс",
    "bing": "Bing",
}

# Регион: язык Accept-Language, подсказки Google (hl/gl), DuckDuckGo (kl), Bing (cc/setlang).
REGIONS = {
    "auto": {"label": "Авто (система)", "accept": "", "gl": "", "hl": "", "ddg": "", "cc": "", "lang": ""},
    "ru": {"label": "Россия", "accept": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7", "gl": "ru", "hl": "ru", "ddg": "ru-ru", "cc": "ru", "lang": "ru"},
    "by": {"label": "Беларусь", "accept": "be-BY,ru-RU;q=0.9,en-US;q=0.8,en;q=0.7", "gl": "by", "hl": "ru", "ddg": "ru-ru", "cc": "by", "lang": "ru"},
    "kz": {"label": "Казахстан", "accept": "kk-KZ,ru-RU;q=0.9,en-US;q=0.8,en;q=0.7", "gl": "kz", "hl": "ru", "ddg": "kz-kk", "cc": "kz", "lang": "ru"},
    "us": {"label": "США", "accept": "en-US,en;q=0.9", "gl": "us", "hl": "en", "ddg": "us-en", "cc": "us", "lang": "en"},
    "gb": {"label": "Великобритания", "accept": "en-GB,en;q=0.9", "gl": "uk", "hl": "en", "ddg": "uk-en", "cc": "gb", "lang": "en"},
    "de": {"label": "Германия", "accept": "de-DE,de;q=0.9,en;q=0.8", "gl": "de", "hl": "de", "ddg": "de-de", "cc": "de", "lang": "de"},
    "fr": {"label": "Франция", "accept": "fr-FR,fr;q=0.9,en;q=0.8", "gl": "fr", "hl": "fr", "ddg": "fr-fr", "cc": "fr", "lang": "fr"},
    "tr": {"label": "Турция", "accept": "tr-TR,tr;q=0.9,en;q=0.8", "gl": "tr", "hl": "tr", "ddg": "tr-tr", "cc": "tr", "lang": "tr"},
    "ae": {"label": "ОАЭ", "accept": "ar-AE,ar;q=0.9,en;q=0.8", "gl": "ae", "hl": "ar", "ddg": "xa-ar", "cc": "ae", "lang": "ar"},
    "jp": {"label": "Япония", "accept": "ja-JP,ja;q=0.9,en;q=0.8", "gl": "jp", "hl": "ja", "ddg": "jp-jp", "cc": "jp", "lang": "ja"},
    "cn": {"label": "Китай", "accept": "zh-CN,zh;q=0.9,en;q=0.8", "gl": "cn", "hl": "zh-CN", "ddg": "cn-zh", "cc": "cn", "lang": "zh"},
}
DEFAULT_REGION = "ru"

ALLOWED_SCHEMES = ("http://", "https://", "ftp://", "file://", "about:", "data:", "view-source:", "chrome://", "mailto:", "tel:", "astra://")

_DOMAIN_RE = re.compile(r"^[\w\-]+(\.[\w\-]+)+(:\d{1,5})?(/.*)?$", re.UNICODE)
_LOCALHOST_RE = re.compile(r"^localhost(:\d{1,5})?(/.*)?$", re.IGNORECASE)
_IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?(/.*)?$")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://")
_HOST_PORT_RE = re.compile(r"^[\w\-]+:\d{1,5}(/.*)?$")


def normalize_region(region: str) -> str:
    r = str(region or "").strip().lower()
    return r if r in REGIONS else DEFAULT_REGION


def accept_language(region: str = DEFAULT_REGION) -> str:
    reg = REGIONS[normalize_region(region)]
    return reg["accept"] or "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"


def search_url(query: str, engine: str = "yandex", region: str = DEFAULT_REGION) -> str:
    eng = engine if engine in SEARCH_ENGINES else "yandex"
    q = quote(str(query or "").strip(), safe="")
    reg = REGIONS[normalize_region(region)]
    url = SEARCH_ENGINES[eng].format(q=q)
    if eng == "google":
        extra = []
        if reg["hl"]:
            extra.append("hl=" + reg["hl"])
        if reg["gl"]:
            extra.append("gl=" + reg["gl"])
        if extra:
            url += "&" + "&".join(extra)
    elif eng == "duckduckgo":
        if reg["ddg"]:
            url += "&kl=" + reg["ddg"]
    elif eng == "bing":
        extra = []
        if reg["cc"]:
            extra.append("cc=" + reg["cc"])
        if reg["lang"]:
            extra.append("setlang=" + reg["lang"])
        if extra:
            url += "&" + "&".join(extra)
    return url


def looks_like_url(text: str) -> bool:
    s = (text or "").strip()
    if not s or any(ch.isspace() for ch in s):
        return False
    low = s.lower()
    if low.startswith(ALLOWED_SCHEMES):
        return True
    if _LOCALHOST_RE.match(s) or _IPV4_RE.match(s):
        return True
    if s.startswith("/") or s.startswith("./") or s.startswith("../"):
        return True
    if _DOMAIN_RE.match(s):
        # Отсекаем «предложения» вида "кто.где" без явной зоны не получится — считаем доменом только при наличии буквенной зоны >= 2 символов
        host = s.split("/")[0].split(":")[0]
        tld = host.rsplit(".", 1)[-1]
        return len(tld) >= 2 and tld.isalpha() or tld.startswith("xn--")
    return False


def normalize_input(text: str, engine: str = "yandex", region: str = DEFAULT_REGION) -> str:
    """Превращает ввод омнибокса в URL для загрузки."""
    s = (text or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith(ALLOWED_SCHEMES) or low.startswith("chrome://") or low.startswith("astra://"):
        return s
    if looks_like_url(s):
        if _IPV4_RE.match(s) or _LOCALHOST_RE.match(s):
            return "http://" + s
        if s.startswith("/") or s.startswith("./") or s.startswith("../"):
            return "file://" + s
        return "https://" + s
    return search_url(s, engine, region)


def normalize_tile_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if _SCHEME_RE.match(s):
        return s
    return "https://" + s.lstrip("/")


def pretty_host(url: str) -> str:
    try:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""
