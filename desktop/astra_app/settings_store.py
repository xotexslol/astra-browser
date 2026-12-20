"""Хранилище настроек (JSON) с валидацией значений."""
import json
import os
import re
import threading
import uuid

DEFAULT_SETTINGS = {
    "accent": "#8B5CF6",
    "accentName": "amethyst",
    "theme": "amethyst",
    "background": "amethyst",
    "backgroundImage": "",
    "animateBackground": True,
    "glassOpacity": 0.55,
    "chromeOpacity": 0.92,
    "radius": 16,
    "fontSize": 13,
    "windowRadius": 12,
    "tabPosition": "top",
    "addressBarPosition": "top",
    "toolbarPosition": "top",
    "compact": False,
    "showClock": True,
    "clockStyle": "minimal",
    "showWidgets": True,
    "showCalendar": True,
    "showNotes": True,
    "notesText": "",
    "tabGroups": [],
    "showFullscreenButton": True,
    "searchEngine": "yandex",
    "region": "ru",
    "timezone": "auto",
    "restoreTabs": True,
    "proxyMode": "off",
    "proxyType": "http",
    "proxyHost": "",
    "proxyPort": 0,
    "proxyUser": "",
    "proxyPassword": "",
    "trackingProtection": True,
    "limiterEnabled": True,
    "ramLimitMb": 2048,
    "freezeInactive": False,
    "gameMode": False,
}

BACKGROUNDS = (
    "amethyst", "nebula", "aurora", "sunset", "ocean", "custom",
    "waves", "synth", "orbs", "cosmos",
    "pic_mountains", "pic_city", "pic_ocean", "pic_space",
)
ENGINES = ("yandex", "google", "duckduckgo", "bing")
THEMES = (
    "amethyst", "nebula", "ocean", "emerald", "sunset", "graphite",
    "waves", "synth", "orbs", "cosmos",
    "pic_mountains", "pic_city", "pic_ocean", "pic_space",
)
CLOCK_STYLES = ("minimal", "digital", "analog", "neon")
REGIONS = (
    "auto", "ru", "by", "kz", "us", "gb", "de", "fr", "tr", "ae", "jp", "cn",
)
TIMEZONES = (
    "auto",
    "Europe/Kaliningrad", "Europe/Moscow", "Europe/Samara", "Asia/Yekaterinburg", "Asia/Omsk",
    "Asia/Novosibirsk", "Asia/Krasnoyarsk", "Asia/Irkutsk", "Asia/Yakutsk", "Asia/Vladivostok",
    "Asia/Magadan", "Asia/Kamchatka",
    "Europe/Minsk", "Asia/Almaty", "Europe/London", "Europe/Berlin", "Europe/Paris",
    "Europe/Istanbul", "Asia/Dubai", "Asia/Tokyo", "Asia/Shanghai", "America/New_York",
    "America/Los_Angeles",
)
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _as_bool(value, default):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return default


def _clamp(value, lo, hi, default):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num != num:  # NaN
        return default
    return max(lo, min(hi, num))


def sanitize(raw):
    """Возвращает словарь только с известными ключами и корректными типами."""
    src = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_SETTINGS)

    accent = str(src.get("accent", out["accent"]) or "").strip()
    if _HEX_RE.match(accent):
        out["accent"] = accent.upper()
    out["accentName"] = str(src.get("accentName", out["accentName"]) or "custom")[:24]

    theme = str(src.get("theme", out["theme"]) or "")
    out["theme"] = theme if theme in THEMES else out["theme"]

    bg = str(src.get("background", out["background"]) or "")
    out["background"] = bg if bg in BACKGROUNDS else out["background"]
    img = str(src.get("backgroundImage", "") or "").strip()
    out["backgroundImage"] = img[:2048]

    for key in ("animateBackground", "compact", "showClock", "showWidgets", "showCalendar", "showNotes",
                "showFullscreenButton", "restoreTabs", "trackingProtection", "limiterEnabled", "freezeInactive", "gameMode"):
        out[key] = _as_bool(src.get(key, out[key]), out[key])

    out["glassOpacity"] = round(_clamp(src.get("glassOpacity", out["glassOpacity"]), 0.2, 0.95, out["glassOpacity"]), 2)
    out["chromeOpacity"] = round(_clamp(src.get("chromeOpacity", out["chromeOpacity"]), 0.55, 1.0, out["chromeOpacity"]), 2)
    out["radius"] = int(round(_clamp(src.get("radius", out["radius"]), 8, 26, out["radius"])))
    out["fontSize"] = int(round(_clamp(src.get("fontSize", out["fontSize"]), 11, 17, out["fontSize"])))
    out["windowRadius"] = int(round(_clamp(src.get("windowRadius", out["windowRadius"]), 0, 24, out["windowRadius"])))
    clock_style = str(src.get("clockStyle", out["clockStyle"]) or "")
    out["clockStyle"] = clock_style if clock_style in CLOCK_STYLES else out["clockStyle"]
    out["notesText"] = str(src.get("notesText", "") or "")[:20000]
    out["tabGroups"] = _clean_groups(src.get("tabGroups"))
    out["ramLimitMb"] = int(round(_clamp(src.get("ramLimitMb", out["ramLimitMb"]), 0, 16384, out["ramLimitMb"]) / 128.0) * 128)
    out["ramLimitMb"] = min(16384, out["ramLimitMb"])

    tab_pos = str(src.get("tabPosition", out["tabPosition"]) or "")
    out["tabPosition"] = tab_pos if tab_pos in ("top", "side") else "top"
    addr_pos = str(src.get("addressBarPosition", out["addressBarPosition"]) or "")
    out["addressBarPosition"] = addr_pos if addr_pos in ("top", "side") else "top"
    tb_pos = str(src.get("toolbarPosition", out["toolbarPosition"]) or "")
    out["toolbarPosition"] = tb_pos if tb_pos in ("top", "bottom") else "top"

    engine = str(src.get("searchEngine", out["searchEngine"]) or "")
    out["searchEngine"] = engine if engine in ENGINES else "yandex"

    region = str(src.get("region", out["region"]) or "").strip().lower()
    out["region"] = region if region in REGIONS else "auto"

    tz = str(src.get("timezone", out["timezone"]) or "").strip()
    out["timezone"] = tz if tz in TIMEZONES else "auto"

    pmode = str(src.get("proxyMode", out["proxyMode"]) or "").strip().lower()
    out["proxyMode"] = pmode if pmode in ("off", "manual") else "off"
    ptype = str(src.get("proxyType", out["proxyType"]) or "").strip().lower()
    out["proxyType"] = ptype if ptype in ("http", "socks5") else "http"
    phost = str(src.get("proxyHost", "") or "").strip()
    phost = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", "", phost)
    p_user_in = ""
    p_pass_in = ""
    if "@" in phost:
        cred, phost = phost.rsplit("@", 1)
        if ":" in cred:
            p_user_in, p_pass_in = cred.split(":", 1)
        else:
            p_user_in = cred
    phost = phost.strip("/ ")
    pport = int(round(_clamp(src.get("proxyPort", 0), 0, 65535, 0)))
    if phost.count(":") == 1:
        h, _, p = phost.partition(":")
        if p.isdigit():
            phost = h
            if pport <= 0:
                pport = int(p)
    out["proxyHost"] = phost[:253]
    out["proxyPort"] = min(65535, max(0, pport))
    out["proxyUser"] = (str(src.get("proxyUser", "") or "") or p_user_in)[:128]
    out["proxyPassword"] = (str(src.get("proxyPassword", "") or "") or p_pass_in)[:256]
    return out


GROUP_COLORS = ("#8B5CF6", "#22D3EE", "#10B981", "#FF4D6D", "#F59E0B", "#3B82F6", "#EC4899", "#A3E635", "#F97316", "#14B8A6")


def _clean_groups(raw):
    """Группы вкладок: список {id, name, color, collapsed}."""
    groups = []
    seen = set()
    if not isinstance(raw, list):
        return groups
    for item in raw[:30]:
        if not isinstance(item, dict):
            continue
        gid = re.sub(r"[^A-Za-z0-9_\-]", "", str(item.get("id") or ""))[:12]
        if not gid or gid in seen:
            gid = "g" + uuid.uuid4().hex[:7]
        seen.add(gid)
        name = str(item.get("name") or "").strip()[:40] or "Группа"
        color = str(item.get("color") or "").strip().upper()
        if not _HEX_RE.match(color):
            color = GROUP_COLORS[len(groups) % len(GROUP_COLORS)]
        groups.append({
            "id": gid,
            "name": name,
            "color": color,
            "collapsed": _as_bool(item.get("collapsed", False), False),
        })
    return groups


class SettingsStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "settings.json")
        self._lock = threading.Lock()
        self._settings = self._read()

    def _read(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                return sanitize(json.load(fh))
        except Exception:
            return dict(DEFAULT_SETTINGS)

    @property
    def settings(self):
        return dict(self._settings)

    def update(self, raw):
        with self._lock:
            self._settings = sanitize(raw)
            self._write_locked()
            return dict(self._settings)

    def reset(self):
        with self._lock:
            self._settings = dict(DEFAULT_SETTINGS)
            self._write_locked()
            return dict(self._settings)

    def _write_locked(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
