package ru.astra.browser

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONArray
import org.json.JSONObject

/** Локальное хранилище истории и закладок (SQLite). */
class Store(context: Context) {
    private val helper = Helper(context.applicationContext)

    private class Helper(context: Context) : SQLiteOpenHelper(context, "astra_store.db", null, 1) {
        override fun onCreate(db: SQLiteDatabase) {
            db.execSQL(
                "CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, title TEXT DEFAULT '', visited_at INTEGER NOT NULL)"
            )
            db.execSQL("CREATE INDEX idx_history_visited ON history(visited_at DESC)")
            db.execSQL(
                "CREATE TABLE bookmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE, title TEXT DEFAULT '', added_at INTEGER NOT NULL)"
            )
        }

        override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
            db.execSQL("DROP TABLE IF EXISTS history")
            db.execSQL("DROP TABLE IF EXISTS bookmarks")
            onCreate(db)
        }
    }

    // ---------- История ----------
    fun addHistory(url: String, title: String?) {
        if (!url.startsWith("http://") && !url.startsWith("https://")) return
        val now = System.currentTimeMillis() / 1000
        val cleanTitle = (title ?: "").trim().take(300)
        synchronized(this) {
            val db = helper.writableDatabase
            var updated = false
            db.rawQuery("SELECT id, visited_at FROM history WHERE url = ? ORDER BY visited_at DESC LIMIT 1", arrayOf(url)).use { c ->
                if (c.moveToFirst()) {
                    val id = c.getLong(0)
                    if (now - c.getLong(1) < 120) {
                        val cv = ContentValues().apply {
                            put("visited_at", now)
                            if (cleanTitle.isNotEmpty()) put("title", cleanTitle)
                        }
                        db.update("history", cv, "id = ?", arrayOf(id.toString()))
                        updated = true
                    }
                }
            }
            if (!updated) {
                db.insert("history", null, ContentValues().apply {
                    put("url", url)
                    put("title", cleanTitle)
                    put("visited_at", now)
                })
            }
            db.execSQL("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY visited_at DESC LIMIT 5000)")
        }
    }

    fun updateHistoryTitle(url: String, title: String?) {
        val clean = (title ?: "").trim().take(300)
        if (clean.isEmpty()) return
        val now = System.currentTimeMillis() / 1000
        synchronized(this) {
            val db = helper.writableDatabase
            db.rawQuery("SELECT id FROM history WHERE url = ? ORDER BY visited_at DESC LIMIT 1", arrayOf(url)).use { c ->
                if (c.moveToFirst()) {
                    val id = c.getLong(0)
                    db.execSQL("UPDATE history SET title = ? WHERE id = ? AND visited_at > ?", arrayOf(clean, id.toString(), (now - 900).toString()))
                }
            }
        }
    }

    fun searchHistory(query: String): JSONArray {
        val out = JSONArray()
        val q = query.trim()
        synchronized(this) {
            val db = helper.readableDatabase
            val sql: String
            val args: Array<String>?
            if (q.isEmpty()) {
                sql = "SELECT id, url, title, visited_at FROM history ORDER BY visited_at DESC LIMIT 400"
                args = null
            } else {
                sql = "SELECT id, url, title, visited_at FROM history WHERE url LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' ORDER BY visited_at DESC LIMIT 400"
                val like = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
                args = arrayOf(like, like)
            }
            db.rawQuery(sql, args).use { c ->
                while (c.moveToNext()) {
                    out.put(JSONObject().apply {
                        put("id", c.getLong(0))
                        put("url", c.getString(1))
                        put("title", c.getString(2) ?: "")
                        put("visited_at", c.getLong(3))
                    })
                }
            }
        }
        return out
    }

    fun removeHistory(id: Long) {
        synchronized(this) {
            helper.writableDatabase.delete("history", "id = ?", arrayOf(id.toString()))
        }
    }

    fun clearHistory() {
        synchronized(this) {
            helper.writableDatabase.delete("history", null, null)
        }
    }

    // ---------- Закладки ----------
    fun listBookmarks(): JSONArray {
        val out = JSONArray()
        synchronized(this) {
            helper.readableDatabase.rawQuery("SELECT id, url, title, added_at FROM bookmarks ORDER BY added_at DESC", null).use { c ->
                while (c.moveToNext()) {
                    out.put(JSONObject().apply {
                        put("id", c.getLong(0))
                        put("url", c.getString(1))
                        put("title", c.getString(2) ?: "")
                        put("added_at", c.getLong(3))
                    })
                }
            }
        }
        return out
    }

    fun addBookmark(url: String, title: String?) {
        if (!url.startsWith("http://") && !url.startsWith("https://")) return
        val cleanTitle = (title ?: "").trim().take(300).ifEmpty { url }
        val now = System.currentTimeMillis() / 1000
        synchronized(this) {
            val db = helper.writableDatabase
            val cv = ContentValues().apply {
                put("url", url)
                put("title", cleanTitle)
                put("added_at", now)
            }
            db.insertWithOnConflict("bookmarks", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
        }
    }

    fun removeBookmark(id: Long): JSONArray {
        synchronized(this) {
            helper.writableDatabase.delete("bookmarks", "id = ?", arrayOf(id.toString()))
        }
        return listBookmarks()
    }

    fun removeBookmarkByUrl(url: String): Boolean {
        synchronized(this) {
            return helper.writableDatabase.delete("bookmarks", "url = ?", arrayOf(url)) > 0
        }
    }

    fun isBookmarked(url: String): Boolean {
        synchronized(this) {
            helper.readableDatabase.rawQuery("SELECT 1 FROM bookmarks WHERE url = ? LIMIT 1", arrayOf(url)).use { c ->
                return c.moveToFirst()
            }
        }
    }
}
