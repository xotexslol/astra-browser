"""Защита от слежки: блокировка известных трекеров и заголовки DNT/Global Privacy Control."""
import threading

from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor

# Обычные трекеры/рекламные сети (хост или его суффикс матчатся в нижнем регистре).
# Домены Google (google-analytics.com, googletagmanager.com, doubleclick.net и т.п.)
# намеренно не блокируются: иначе поиск Google чаще показывает капчу.
# По той же причине не отправляем DNT/Sec-GPC — Google учитывает их в антибот-проверках.
BLOCKLIST = frozenset({
    "facebook.net", "connect.facebook.net", "fbcdn.net",
    "scorecardresearch.com", "hotjar.com", "criteo.com", "criteo.net",
    "adnxs.com", "taboola.com", "outbrain.com", "smartadserver.com",
    "adform.net", "rubiconproject.com", "openx.net", "casalemedia.com",
    "particular.com", "advertising.com",
    "moatads.com", "adsafeprotected.com", "quantserve.com", "pubmatic.com",
    "amazon-adsystem.com", "2mdn.net", "everesttech.net", "demdex.net",
    "omtrdc.net", "krxd.net", "bluekai.com", "exelator.com", "tapad.com",
    "bidswitch.net", "adsrvr.org", "yieldmo.com", "indexww.com",
    "mathtag.com", "rlcdn.com", "adsymptotic.com", "agkn.com",
    "siftscience.com", "segment.io", "segment.com", "mixpanel.com",
    "amplitude.com", "fullstory.com", "analytics.twitter.com",
    "mc.yandex.ru", "an.yandex.ru", "yandexads.com", "awaps.yandex.com",
    "top-fwz1.mail.ru", "ad.mail.ru", "rs.mail.ru",
    "ads.vk.com", "vk-ads.com", "appsflyer.com", "adjust.com",
})


class TrackerInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = True
        self._count = 0
        self._lock = threading.Lock()

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)

    @property
    def count(self) -> int:
        with self._lock:
            return self._count

    def reset_count(self):
        with self._lock:
            self._count = 0

    def interceptRequest(self, info):
        try:
            host = (info.requestUrl().host() or "").lower()
            if self.enabled and host and self._is_blocked(host):
                info.block(True)
                with self._lock:
                    self._count += 1
                return
        except Exception:
            pass

    @staticmethod
    def _is_blocked(host: str) -> bool:
        return any(host == d or host.endswith("." + d) for d in BLOCKLIST)