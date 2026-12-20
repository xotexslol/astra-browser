"""Мониторинг ресурсов процесса (RAM/CPU) для «GX-подобного» ограничителя."""
import ctypes
import ctypes.wintypes as wt
import os

from PySide6.QtCore import QObject, QTimer, Signal

try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover - резервный путь без psutil
    psutil = None


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _fallback_mem_mb() -> float:
    try:
        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return counters.WorkingSetSize / (1024.0 * 1024.0)
    except Exception:
        pass
    return 0.0


def process_tree_memory_mb() -> float:
    """Суммарная память процесса и его дочерних процессов (QtWebEngineProcess и т.д.)."""
    if psutil is not None:
        try:
            proc = psutil.Process()
            total = proc.memory_info().rss
            for child in proc.children(recursive=True):
                try:
                    total += child.memory_info().rss
                except Exception:
                    pass
            return total / (1024.0 * 1024.0)
        except Exception:
            pass
    return _fallback_mem_mb()


def _trim_pid(pid: int):
    if os.name != "nt":
        return
    try:
        PROCESS_QUERY_INFORMATION = 0x0400
        PROCESS_SET_QUOTA = 0x0100
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, int(pid))
        if handle:
            try:
                ctypes.windll.psapi.EmptyWorkingSet(handle)
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        pass


def trim_process_tree_memory():
    """Просит Windows выгрузить рабочие наборы браузера и его дочерних процессов."""
    pids = []
    if psutil is not None:
        try:
            proc = psutil.Process()
            pids = [proc.pid] + [child.pid for child in proc.children(recursive=True)]
        except Exception:
            pids = []
    if not pids:
        pids = [os.getpid()]
    for pid in pids:
        _trim_pid(pid)


class ResourceLimiter(QObject):
    """Раз в секунду публикует статистику RAM/CPU и флаг превышения лимита RAM."""

    statsChanged = Signal(dict)

    def __init__(self, get_settings, parent=None):
        super().__init__(parent)
        self._get_settings = get_settings
        self._tick_count = 0
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._last_stats = {"memMb": 0, "cpu": 0.0, "limitMb": 2048, "over": False, "enabled": True}
        if psutil is not None:
            try:
                psutil.cpu_percent(interval=None)  # прогрев счётчика
            except Exception:
                pass

    def start(self):
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def trim_memory(self):
        trim_process_tree_memory()

    def _tick(self):
        self._tick_count += 1
        settings = self._get_settings() or {}
        if settings.get("gameMode") and self._tick_count % 3 == 0:
            trim_process_tree_memory()
        mem_mb = process_tree_memory_mb()
        cpu = 0.0
        if psutil is not None:
            try:
                cpu = float(psutil.cpu_percent(interval=None))
            except Exception:
                cpu = 0.0
        limit = int(settings.get("ramLimitMb") or 0)
        enabled = bool(settings.get("limiterEnabled", True))
        over = enabled and limit > 0 and mem_mb > limit
        stats = {
            "memMb": int(round(mem_mb)),
            "cpu": round(cpu, 1),
            "limitMb": limit,
            "over": over,
            "enabled": enabled,
        }
        self._last_stats = stats
        self.statsChanged.emit(stats)

    @property
    def last_stats(self):
        return dict(self._last_stats)
