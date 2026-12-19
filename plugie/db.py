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
CREATE TABLE IF NOT EXISTS group_settings (
    chat_id          INTEGER PRIMARY KEY,
    enabled          INTEGER DEFAULT 0,
    quorum_mode      TEXT DEFAULT 'absolute',
    vote_days        INTEGER DEFAULT 7,
    music_mode       TEXT DEFAULT 'friendly',
    expected_members INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS group_members_seen (
    chat_id  INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    last_seen INTEGER DEFAULT (strftime('%s','now')),
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS group_playlist_tracks (
    chat_id  INTEGER NOT NULL,
    key      TEXT NOT NULL,
    data     TEXT NOT NULL,
    added_at INTEGER DEFAULT (strftime('%s','now')),
    PRIMARY KEY (chat_id, key)
);
CREATE TABLE IF NOT EXISTS group_votes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    message_id  INTEGER NOT NULL,
    track_key   TEXT NOT NULL,
    track_data  TEXT NOT NULL,
    status      TEXT DEFAULT 'open',
    created_at  INTEGER DEFAULT (strftime('%s','now')),
    deadline    INTEGER NOT NULL,
    last_vote_at INTEGER DEFAULT (strftime('%s','now')),
    finalized_at INTEGER
);
CREATE TABLE IF NOT EXISTS group_vote_users (
    vote_id   INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    choice    TEXT NOT NULL,
    updated_at INTEGER DEFAULT (strftime('%s','now')),
    PRIMARY KEY (vote_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_group_votes_open ON group_votes(status, deadline);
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


# --- Групповые плейлисты ---

GROUP_DEFAULTS = {
    "enabled": 0,
    "quorum_mode": "absolute",
    "vote_days": 7,
    "music_mode": "friendly",
    "expected_members": 0,
}


async def get_group_settings(chat_id: int) -> dict:
    cur = await _db.execute("SELECT * FROM group_settings WHERE chat_id=?", (chat_id,))
    row = await cur.fetchone()
    settings = dict(GROUP_DEFAULTS)
    if row:
        settings.update({k: row[k] for k in GROUP_DEFAULTS})
    return settings


async def set_group_settings(chat_id: int, **fields) -> None:
    settings = await get_group_settings(chat_id)
    settings.update({k: v for k, v in fields.items() if k in GROUP_DEFAULTS})
    await _db.execute(
        "INSERT OR REPLACE INTO group_settings"
        "(chat_id, enabled, quorum_mode, vote_days, music_mode, expected_members)"
        " VALUES(?,?,?,?,?,?)",
        (
            chat_id,
            settings["enabled"],
            settings["quorum_mode"],
            settings["vote_days"],
            settings["music_mode"],
            settings["expected_members"],
        ),
    )
    await _db.commit()


async def remember_group_member(chat_id: int, user_id: int) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO group_members_seen(chat_id, user_id, last_seen)"
        " VALUES(?,?,strftime('%s','now'))",
        (chat_id, user_id),
    )
    await _db.commit()


async def group_known_members(chat_id: int) -> list[int]:
    cur = await _db.execute(
        "SELECT user_id FROM group_members_seen WHERE chat_id=?", (chat_id,)
    )
    return [r["user_id"] for r in await cur.fetchall()]


async def group_playlist_has(chat_id: int, key: str) -> bool:
    cur = await _db.execute(
        "SELECT 1 FROM group_playlist_tracks WHERE chat_id=? AND key=?", (chat_id, key)
    )
    return await cur.fetchone() is not None


async def group_playlist_add(chat_id: int, key: str, track_dict: dict) -> None:
    await _db.execute(
        "INSERT OR IGNORE INTO group_playlist_tracks(chat_id, key, data) VALUES(?,?,?)",
        (chat_id, key, json.dumps(track_dict, ensure_ascii=False)),
    )
    await _db.commit()


async def group_playlist_list(chat_id: int) -> list[dict]:
    cur = await _db.execute(
        "SELECT data FROM group_playlist_tracks WHERE chat_id=? ORDER BY added_at", (chat_id,)
    )
    return [json.loads(r["data"]) for r in await cur.fetchall()]


async def group_vote_create(
    chat_id: int, message_id: int, track_key: str, track_dict: dict, deadline: int
) -> int:
    cur = await _db.execute(
        "INSERT INTO group_votes(chat_id, message_id, track_key, track_data, deadline)"
        " VALUES(?,?,?,?,?)",
        (chat_id, message_id, track_key, json.dumps(track_dict, ensure_ascii=False), deadline),
    )
    await _db.commit()
    return cur.lastrowid


async def group_vote_get(vote_id: int) -> dict | None:
    cur = await _db.execute("SELECT * FROM group_votes WHERE id=?", (vote_id,))
    row = await cur.fetchone()
    return dict(row) if row else None


async def group_vote_by_message(chat_id: int, message_id: int) -> dict | None:
    cur = await _db.execute(
        "SELECT * FROM group_votes WHERE chat_id=? AND message_id=? AND status='open'"
        " ORDER BY id DESC LIMIT 1",
        (chat_id, message_id),
    )
    row = await cur.fetchone()
    return dict(row) if row else None


async def group_votes_open() -> list[dict]:
    cur = await _db.execute("SELECT * FROM group_votes WHERE status='open'")
    return [dict(r) for r in await cur.fetchall()]


async def group_vote_set_choice(vote_id: int, user_id: int, choice: str) -> None:
    await _db.execute(
        "INSERT OR REPLACE INTO group_vote_users(vote_id, user_id, choice, updated_at)"
        " VALUES(?,?,?,strftime('%s','now'))",
        (vote_id, user_id, choice),
    )
    await _db.execute(
        "UPDATE group_votes SET last_vote_at=strftime('%s','now') WHERE id=?", (vote_id,)
    )
    await _db.commit()


async def group_vote_counts(vote_id: int) -> tuple[int, int]:
    cur = await _db.execute(
        "SELECT choice, COUNT(*) AS n FROM group_vote_users WHERE vote_id=? GROUP BY choice",
        (vote_id,),
    )
    yes = no = 0
    for row in await cur.fetchall():
        if row["choice"] == "yes":
            yes = row["n"]
        elif row["choice"] == "no":
            no = row["n"]
    return yes, no


async def group_vote_finalize(vote_id: int, status: str) -> None:
    await _db.execute(
        "UPDATE group_votes SET status=?, finalized_at=strftime('%s','now') WHERE id=?",
        (status, vote_id),
    )
    await _db.commit()
