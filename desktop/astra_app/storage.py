"""Локальное хранилище: история и закладки (SQLite), плитки быстрых закладок (JSON)."""
import json
import os
import sqlite3
import threading
import time
import uuid

DEFAULT_TILES = [
    {"title": "Яндекс", "url": "https://ya.ru", "color": "#FF4D6D"},
    {"title": "Google", "url": "https://www.google.com", "color": "#3B82F6"},
    {"title": "YouTube", "url": "https://www.youtube.com", "color": "#F59E0B"},
    {"title": "GitHub", "url": "https://github.com", "color": "#8B5CF6"},
    {"title": "Википедия", "url": "https://ru.wikipedia.org", "color": "#10B981"},
    {"title": "ВКонтакте", "url": "https://vk.com", "color": "#22D3EE"},
]

TILE_COLORS = ("#8B5CF6", "#22D3EE", "#10B981", "#FF4D6D", "#F59E0B", "#3B82F6", "#EC4899", "#6366F1")


class Store:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.db_path = os.path.join(data_dir, "store.db")
        self.tiles_path = os.path.join(data_dir, "tiles.json")
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_db()
        self._tiles = self._load_tiles()

    def _init_db(self):
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS history ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " url TEXT NOT NULL,"
                " title TEXT DEFAULT '',"
                " visited_at INTEGER NOT NULL)"
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_history_visited ON history(visited_at DESC)")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS bookmarks ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " url TEXT NOT NULL UNIQUE,"
                " title TEXT DEFAULT '',"
                " added_at INTEGER NOT NULL)"
            )
            self._conn.commit()

    # ---------- История ----------
    def add_history(self, url: str, title: str = ""):
        if not url or not url.lower().startswith(("http://", "https://")):
            return
        now = int(time.time())
        title = (title or "").strip()[:300]
        with self._lock:
            row = self._conn.execute(
                "SELECT id, visited_at FROM history WHERE url = ? ORDER BY visited_at DESC LIMIT 1", (url,)
            ).fetchone()
            if row and now - int(row[1]) < 120:
                self._conn.execute(
                    "UPDATE history SET visited_at = ?, title = CASE WHEN ? != '' THEN ? ELSE title END WHERE id = ?",
                    (now, title, title, row[0]),
                )
            else:
                self._conn.execute(
                    "INSERT INTO history(url, title, visited_at) VALUES (?, ?, ?)", (url, title, now)
                )
            # Ограничиваем историю 5000 последними записями
            self._conn.execute(
                "DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY visited_at DESC LIMIT 5000)"
            )
            self._conn.commit()

    def update_history_title(self, url: str, title: str):
        title = (title or "").strip()[:300]
        if not title:
            return
        now = int(time.time())
        with self._lock:
            self._conn.execute(
                "UPDATE history SET title = ? WHERE id = (SELECT id FROM history WHERE url = ? ORDER BY visited_at DESC LIMIT 1)"
                " AND visited_at > ?",
                (title, url, now - 900),
            )
            self._conn.commit()

    def search_history(self, query: str = "", limit: int = 400):
        q = (query or "").strip()
        with self._lock:
            if q:
                like = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
                rows = self._conn.execute(
                    "SELECT id, url, title, visited_at FROM history WHERE url LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\'"
                    " ORDER BY visited_at DESC LIMIT ?",
                    (like, like, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id, url, title, visited_at FROM history ORDER BY visited_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [{"id": r[0], "url": r[1], "title": r[2] or "", "visited_at": r[3]} for r in rows]

    def remove_history(self, entry_id):
        try:
            entry_id = int(entry_id)
        except (TypeError, ValueError):
            return
        with self._lock:
            self._conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
            self._conn.commit()

    def clear_history(self):
        with self._lock:
            self._conn.execute("DELETE FROM history")
            self._conn.commit()

    # ---------- Закладки ----------
    def list_bookmarks(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, url, title, added_at FROM bookmarks ORDER BY added_at DESC"
            ).fetchall()
        return [{"id": r[0], "url": r[1], "title": r[2] or "", "added_at": r[3]} for r in rows]

    def add_bookmark(self, url: str, title: str = ""):
        url = (url or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            return None
        title = (title or "").strip()[:300] or url
        now = int(time.time())
        with self._lock:
            self._conn.execute(
                "INSERT INTO bookmarks(url, title, added_at) VALUES (?, ?, ?)"
                " ON CONFLICT(url) DO UPDATE SET title = excluded.title, added_at = excluded.added_at",
                (url, title, now),
            )
            self._conn.commit()
        return {"url": url, "title": title, "added_at": now}

    def remove_bookmark(self, entry_id):
        try:
            entry_id = int(entry_id)
        except (TypeError, ValueError):
            return self.list_bookmarks()
        with self._lock:
            self._conn.execute("DELETE FROM bookmarks WHERE id = ?", (entry_id,))
            self._conn.commit()
        return self.list_bookmarks()

    def remove_bookmark_by_url(self, url: str):
        with self._lock:
            cur = self._conn.execute("DELETE FROM bookmarks WHERE url = ?", (url,))
            self._conn.commit()
            return cur.rowcount > 0

    def is_bookmarked(self, url: str) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM bookmarks WHERE url = ? LIMIT 1", (url,)).fetchone()
        return row is not None

    # ---------- Плитки ----------
    def _load_tiles(self):
        try:
            with open(self.tiles_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                tiles = []
                for item in data:
                    if isinstance(item, dict) and item.get("url"):
                        tiles.append({
                            "id": str(item.get("id") or uuid.uuid4().hex[:10]),
                            "title": str(item.get("title") or "")[:60],
                            "url": str(item.get("url"))[:2048],
                            "color": str(item.get("color") or TILE_COLORS[0])[:9],
                        })
                return tiles
        except Exception:
            pass
        tiles = []
        for i, t in enumerate(DEFAULT_TILES):
            tiles.append({"id": uuid.uuid4().hex[:10], "title": t["title"], "url": t["url"], "color": t["color"]})
        self._save_tiles(tiles)
        return tiles

    def _save_tiles(self, tiles):
        tmp = self.tiles_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(tiles, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.tiles_path)
        except Exception:
            pass

    def get_tiles(self):
        with self._lock:
            return list(self._tiles)

    def add_tile(self, title: str, url: str, color: str = ""):
        url = (url or "").strip()
        if not url:
            return self.get_tiles()
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url.lstrip("/")
        title = (title or "").strip()[:60] or url.split("://", 1)[-1].split("/")[0]
        color = color if color in TILE_COLORS else TILE_COLORS[0]
        with self._lock:
            if any(t["url"] == url for t in self._tiles):
                return list(self._tiles)
            self._tiles.append({"id": uuid.uuid4().hex[:10], "title": title, "url": url, "color": color})
            self._save_tiles(self._tiles)
            return list(self._tiles)

    def remove_tile(self, tile_id: str):
        with self._lock:
            self._tiles = [t for t in self._tiles if t["id"] != str(tile_id)]
            self._save_tiles(self._tiles)
            return list(self._tiles)
