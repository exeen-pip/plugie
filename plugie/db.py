import json

import aiosqlite

from plugie import config

_db: aiosqlite.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS favorites (
    user_id  INTEGER NOT NULL,
    key      TEXT NOT NULL,
    data     TEXT NOT NULL,
    added_at INTEGER DEFAULT (strftime('%s','now')),
    PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS history (
    user_id  INTEGER NOT NULL,
    key      TEXT NOT NULL,
    data     TEXT NOT NULL,
    at       INTEGER DEFAULT (strftime('%s','now'))
);
CREATE INDEX IF NOT EXISTS idx_history_user ON history(user_id, at DESC);
CREATE TABLE IF NOT EXISTS lyrics_cache (
    key    TEXT PRIMARY KEY,
    artist TEXT NOT NULL,
    title  TEXT NOT NULL,
    lyrics TEXT NOT NULL,
    at     INTEGER DEFAULT (strftime('%s','now'))
);
CREATE TABLE IF NOT EXISTS playlists (
    user_id INTEGER NOT NULL,
    name    TEXT NOT NULL,
    created INTEGER DEFAULT (strftime('%s','now')),
    PRIMARY KEY (user_id, name)
);
CREATE TABLE IF NOT EXISTS audio_files (
    key     TEXT PRIMARY KEY,
    file_id TEXT NOT NULL,
    at      INTEGER DEFAULT (strftime('%s','now'))
);
CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY,
    lang    TEXT DEFAULT 'ru'
);
CREATE TABLE IF NOT EXISTS playlist_tracks (
    user_id  INTEGER NOT NULL,
    playlist TEXT NOT NULL,
    key      TEXT NOT NULL,
    data     TEXT NOT NULL,
    position INTEGER NOT NULL
);
"""


async def init() -> None:
    global _db
    _db = await aiosqlite.connect(config.DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.executescript(SCHEMA)
    await _db.commit()


async def close() -> None:
    if _db:
        await _db.close()


async def add_favorite(user_id: int, key: str, track_dict: dict) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO favorites(user_id, key, data) VALUES(?,?,?)",
        (user_id, key, json.dumps(track_dict, ensure_ascii=False)),
    )
    await _db.commit()


async def remove_favorite(user_id: int, key: str) -> None:
    await _db.execute("DELETE FROM favorites WHERE user_id=? AND key=?", (user_id, key))
    await _db.commit()


async def is_favorite(user_id: int, key: str) -> bool:
    cur = await _db.execute(
        "SELECT 1 FROM favorites WHERE user_id=? AND key=?", (user_id, key)
    )
    return await cur.fetchone() is not None


async def list_favorites(user_id: int, limit: int = 40) -> list[dict]:
    cur = await _db.execute(
        "SELECT data FROM favorites WHERE user_id=? ORDER BY added_at DESC LIMIT ?",
        (user_id, limit),
    )
    return [json.loads(r["data"]) for r in await cur.fetchall()]


async def add_history(user_id: int, key: str, track_dict: dict) -> None:
    await _db.execute(
        "INSERT INTO history(user_id, key, data) VALUES(?,?,?)",
        (user_id, key, json.dumps(track_dict, ensure_ascii=False)),
    )


async def list_history(user_id: int, limit: int = 30) -> list[dict]:
    cur = await _db.execute(
        "SELECT data, MAX(at) AS last_at FROM history WHERE user_id=? "
        "GROUP BY key ORDER BY last_at DESC LIMIT ?",
        (user_id, limit),
    )
    return [json.loads(r["data"]) for r in await cur.fetchall()]


async def cache_lyrics(artist: str, title: str, lyrics: str) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO lyrics_cache(key, artist, title, lyrics) VALUES(?,?,?,?)",
        (f"{artist.lower()}|{title.lower()}", artist, title, lyrics),
    )
    await _db.commit()


async def get_lyrics(artist: str, title: str) -> str | None:
    cur = await _db.execute(
        "SELECT lyrics FROM lyrics_cache WHERE key=?",
        (f"{artist.lower()}|{title.lower()}",),
    )
    row = await cur.fetchone()
    return row["lyrics"] if row else None


async def playlist_create(user_id: int, name: str) -> bool:
    try:
        await _db.execute(
            "INSERT INTO playlists(user_id, name) VALUES(?,?)", (user_id, name)
        )
        await _db.commit()
        return True
    except Exception:
        return False


async def playlist_delete(user_id: int, name: str) -> None:
    await _db.execute(
        "DELETE FROM playlists WHERE user_id=? AND name=?", (user_id, name)
    )
    await _db.execute(
        "DELETE FROM playlist_tracks WHERE user_id=? AND playlist=?", (user_id, name)
    )
    await _db.commit()


async def playlist_list(user_id: int) -> list[str]:
    cur = await _db.execute(
        "SELECT name FROM playlists WHERE user_id=? ORDER BY created DESC", (user_id,)
    )
    return [r["name"] for r in await cur.fetchall()]


async def playlist_add_track(user_id: int, name: str, key: str, track_dict: dict) -> None:
    cur = await _db.execute(
        "SELECT COALESCE(MAX(position),0)+1 FROM playlist_tracks WHERE user_id=? AND playlist=?",
        (user_id, name),
    )
    pos = (await cur.fetchone())[0]
    await _db.execute(
        "INSERT OR REPLACE INTO playlist_tracks(user_id, playlist, key, data, position) VALUES(?,?,?,?,?)",
        (user_id, name, key, json.dumps(track_dict, ensure_ascii=False), pos),
    )
    await _db.commit()


async def playlist_remove_track(user_id: int, name: str, key: str) -> None:
    await _db.execute(
        "DELETE FROM playlist_tracks WHERE user_id=? AND playlist=? AND key=?",
        (user_id, name, key),
    )
    await _db.commit()


async def playlist_tracks(user_id: int, name: str) -> list[dict]:
    cur = await _db.execute(
        "SELECT data FROM playlist_tracks WHERE user_id=? AND playlist=? ORDER BY position",
        (user_id, name),
    )
    return [json.loads(r["data"]) for r in await cur.fetchall()]


async def save_audio_file(key: str, file_id: str) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO audio_files(key, file_id) VALUES(?,?)", (key, file_id)
    )
    await _db.commit()


async def get_audio_file(key: str) -> str | None:
    cur = await _db.execute("SELECT file_id FROM audio_files WHERE key=?", (key,))
    row = await cur.fetchone()
    return row["file_id"] if row else None


async def user_lang(user_id: int) -> str:
    cur = await _db.execute("SELECT lang FROM user_settings WHERE user_id=?", (user_id,))
    row = await cur.fetchone()
    return row["lang"] if row else "ru"


async def set_user_lang(user_id: int, lang: str) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO user_settings(user_id, lang) VALUES(?,?)", (user_id, lang)
    )
    await _db.commit()
