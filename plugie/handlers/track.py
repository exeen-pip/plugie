import asyncio

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message

from plugie import config
from plugie import db
from plugie.formatting import esc
from plugie.i18n import t
from plugie.keyboards import album_tracks_kb, playlist_pick_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import downloader, itunes, lyrics
from plugie.services.cache import fetch_cover
from plugie.services.http import OfflineError, session as http_session

router = Router(name="track")


@router.callback_query(F.data.startswith("tr:"))
async def track_action(call: CallbackQuery):
    parts = call.data.split(":")
    _, key, action, qh, page_raw = (parts + ["", "0"])[:5]
    page = int(page_raw or 0)
    track = cch.get_track(key)
    if not track:
        await call.answer("⌁ Данные трека устарели — найди его заново", show_alert=True)
        return
    chat_id = call.message.chat.id if call.message else call.from_user.id

    if action == "getall":
        await call.answer()
        is_audio_msg = getattr(call.message, "audio", None) is not None
        origin_id = call.message.message_id if (call.message and not is_audio_msg and not call.inline_message_id) else None
        lang = await db.user_lang(call.from_user.id)
        status = await call.bot.send_message(
            chat_id, t(lang, "preparing", label=f"<b>{esc(track.label)}</b>")
        )
        asyncio.create_task(
            deliver_track(
                call.bot, chat_id, call.from_user.id, track, status,
                origin_msg_id=origin_id, inline_msg_id=call.inline_message_id,
            )
        )
    elif action == "open":
        await call.answer()
        if not track.source_id and track.collection_id:
            await open_album_entry(call, track, qh, page)
        else:
            await deliver_now(call, chat_id, track)
    elif action == "fav":
        await toggle_favorite(call, track)
    elif action == "topl":
        await call.answer()
        await pick_playlist(call, track, qh, page)
    else:
        await call.answer()


async def deliver_now(call: CallbackQuery, chat_id: int, track: Track) -> None:
    lang = await db.user_lang(call.from_user.id)
    status = await call.bot.send_message(
        chat_id, t(lang, "preparing", label=f"<b>{esc(track.label)}</b>")
    )
    asyncio.create_task(deliver_track(call.bot, chat_id, call.from_user.id, track, status))


async def get_lyrics_cached(track: Track) -> str | None:
    text = await db.get_lyrics(track.artist, track.title)
    if text:
        return text
    try:
        return await lyrics.fetch_lyrics(
            track.artist, track.title, db_lookup=db.get_lyrics, db_save=db.cache_lyrics
        )
    except OfflineError:
        return None


async def deliver_track(
    bot, chat_id: int, user_id: int, track: Track,
    status: Message | None = None,
    origin_msg_id: int | None = None, inline_msg_id: str | None = None,
) -> None:
    # Параллельно: качаем файл + обложку + текст — всё одновременно, не по очереди
    dl_task = asyncio.create_task(downloader.download(track))
    cover_task = (
        asyncio.create_task(fetch_cover(http_session(), track.thumbnail_small()))
        if track.artwork else None
    )
    lyrics_task = asyncio.create_task(get_lyrics_cached(track))

    try:
        path = await dl_task
    except (RuntimeError, OfflineError) as exc:
        lyrics_task.cancel()
        text = f"⚠ {esc(str(exc))}"
        if status:
            try:
                await status.edit_text(text)
            except Exception:
                await bot.send_message(chat_id, text)
        else:
            await bot.send_message(chat_id, text)
        return

    cover = None
    if cover_task:
        try:
            cover = await cover_task
        except Exception:
            cover = None

    header = short_caption(track)
    sent = await bot.send_audio(
        chat_id,
        FSInputFile(path),
        title=track.title[:60] or path.stem[:60],
        performer=track.artist[:60] or "Plugie",
        caption=header,
        thumbnail=FSInputFile(cover) if cover else None,
    )
    try:
        file_id = sent.audio.file_id
        if file_id:
            await db.save_audio_file(track.key, file_id)
    except Exception:
        pass
    cch.last_track[chat_id] = (track.key, track.to_dict())

    # Текст дотягиваем в то же сообщение (файл уже уехал — не ждём его)
    lyrics_text = None
    try:
        lyrics_text = await lyrics_task
    except Exception:
        lyrics_text = None

    if lyrics_text:
        cut = lyrics_text if len(lyrics_text) <= 3500 else lyrics_text[:3500] + " …"
        if len(header) + len(cut) + 60 <= 1024:
            short_cut = lyrics_text if len(lyrics_text) <= 900 else lyrics_text[:900] + " …"
            try:
                await bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=sent.message_id,
                    caption=header + f"\n<blockquote expandable>{esc(short_cut)}</blockquote>",
                )
            except Exception:
                await bot.send_message(
                    chat_id,
                    f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n"
                    f"<blockquote expandable>{esc(cut)}</blockquote>",
                )

    if status:
        try:
            await status.delete()
        except Exception:
            pass
    if origin_msg_id:
        try:
            await bot.delete_message(chat_id, origin_msg_id)
        except Exception:
            pass
    if inline_msg_id:
        try:
            lang = await db.user_lang(user_id)
            await bot.edit_message_text(
                t(lang, "sent_ok", label=esc(track.label)),
                inline_message_id=inline_msg_id,
            )
        except Exception:
            pass
    await db.add_history(user_id, track.key, track.to_dict())


async def batch_download_tracks(
    bot, chat_id: int, user_id: int, tracks: list[Track],
    label: str = "Плейлист", status: Message | None = None,
) -> None:
    if not tracks:
        return
    if status is None:
        status = await bot.send_message(chat_id, f"⌁ {esc(label)} · {len(tracks)} треков — качаю…")
    done = failed = 0
    for track in tracks:
        try:
            path = await downloader.download(track)
        except Exception:
            failed += 1
            continue
        try:
            await bot.send_audio(
                chat_id, FSInputFile(path), title=track.title[:60] or None, performer=track.artist[:60] or None
            )
        except Exception:
            try:
                await bot.send_audio(chat_id, FSInputFile(path), title=track.title[:60] or None)
            except Exception:
                pass
        done += 1
        await db.add_history(user_id, track.key, track.to_dict())
        filled = round(10 * done / len(tracks))
        bar = "▰" * filled + "▱" * (10 - filled)
        try:
            await status.edit_text(
                f"⌁ {esc(label)} · {bar} · {done}/{len(tracks)}"
                + (f" · ошибок: {failed}" if failed else "")
            )
        except Exception:
            pass
        await asyncio.sleep(1.0)
    try:
        await status.edit_text(
            f"✓ {esc(label)}: скачано {done}" + (f", ошибок {failed}" if failed else "")
        )
    except Exception:
        pass


def short_caption(track: Track) -> str:
    lines = [f"<b>♪ {esc(track.title)}</b>", f"<b>◆</b> {esc(track.artist)}"]
    if track.album:
        lines.append(f"◈ {esc(track.album)}" + (f" · {track.year}" if track.year else ""))
    return "\n".join(lines)[:200]


async def prefetch(tracks: list[Track], count: int = 5) -> None:
    for item in tracks[:count]:
        try:
            await get_lyrics_cached(item)
        except Exception:
            pass
        if item.artwork:
            try:
                await fetch_cover(http_session(), item.thumbnail_small())
            except Exception:
                pass


async def open_album_entry(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    try:
        tracks = await album_tracks(track)
    except OfflineError:
        await call.answer("⌁ Сеть недоступна", show_alert=True)
        return
    if not tracks:
        await call.answer("∅ Треки альбома не найдены", show_alert=True)
        return
    keys = [cch.remember_track(t) for t in tracks]
    chat_id = call.message.chat.id if call.message else call.from_user.id
    cch.last_results[chat_id] = (f"alb{track.collection_id[:6]}", keys, page, "album")
    meta = " · ".join(x for x in (track.year, esc(track.genre)) if x)
    text = (
        f"<b>💿 {esc(track.title)}</b>\n"
        f"<b>◆</b> {esc(track.artist)}\n"
        + (f"<i>{meta} · {len(tracks)} треков</i>\n" if meta else f"<i>{len(tracks)} треков</i>\n")
        + f"\n<i>{t(await db.user_lang(call.from_user.id), 'album_tracks_hint')}</i>"
    )
    try:
        await call.message.edit_text(text, reply_markup=album_tracks_kb(track.source, track.collection_id, keys))
    except Exception:
        await call.message.answer(text, reply_markup=album_tracks_kb(track.source, track.collection_id, keys))


async def album_tracks(album: Track) -> list[Track]:
    if album.source == "deezer" and album.collection_id:
        from plugie.services.http import get_json

        data = await get_json(f"https://api.deezer.com/album/{album.collection_id}/tracks")
        out = []
        for item in data.get("data", []):
            out.append(
                Track(
                    title=item.get("title_short") or item.get("title") or "",
                    artist=album.artist,
                    album=album.title,
                    artwork=album.artwork,
                    duration=item.get("duration") or 0,
                    source="deezer",
                )
            )
        return out
    if album.collection_id:
        return await itunes.lookup_album(album.collection_id)
    return []


async def toggle_favorite(call: CallbackQuery, track: Track) -> None:
    user_id = call.from_user.id
    if await db.is_favorite(user_id, track.key):
        await db.remove_favorite(user_id, track.key)
        await call.answer("♡ Убрано из избранного")
    else:
        await db.add_favorite(user_id, track.key, track.to_dict())
        await call.answer("♥ Добавлено в избранное")


async def pick_playlist(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    names = await db.playlist_list(call.from_user.id)
    if not names:
        await call.answer("Сначала создай плейлист: ✦ Ещё функции → Мои плейлисты", show_alert=True)
        return
    await call.message.answer(
        f"➕ В какой плейлист добавить «{esc(track.title)}»?",
        reply_markup=playlist_pick_kb(names, track.key, qh, page),
    )


@router.callback_query(F.data.startswith("albpg:"))
async def album_page(call: CallbackQuery):
    _, source, cid, page_raw = call.data.split(":")
    page = int(page_raw)
    chat_id = call.message.chat.id if call.message else 0
    saved = cch.last_results.get(chat_id)
    if not saved or not saved[0].startswith("alb"):
        await call.answer("⌁ Список устарел", show_alert=True)
        return
    _, keys, _, _mode = saved
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    await call.message.edit_reply_markup(reply_markup=album_tracks_kb(source, cid, keys, page))
    await call.answer()


@router.callback_query(F.data.startswith("alb:"))
async def album_action(call: CallbackQuery):
    _, source, cid, action = call.data.split(":")
    if not cid:
        await call.answer("∅ Альбом недоступен для этого трека", show_alert=True)
        return
    album_stub = Track(collection_id=cid, source=source)
    try:
        tracks = await album_tracks(album_stub)
    except OfflineError:
        await call.answer("⌁ Сеть недоступна", show_alert=True)
        return
    if not tracks:
        await call.answer("∅ Треки альбома не найдены", show_alert=True)
        return
    first = tracks[0]
    album = Track(
        title=first.album or first.artist,
        artist=first.artist,
        genre=first.genre,
        year=first.year,
        artwork=first.artwork,
        collection_id=cid,
        source=source,
    )

    if action == "list":
        keys = [cch.remember_track(t) for t in tracks]
        meta = " · ".join(x for x in (album.year, esc(album.genre)) if x)
        text = (
            f"<b>💿 {esc(album.title)}</b>\n"
            f"<b>◆</b> {esc(album.artist)}\n"
            + (f"<i>{meta} · {len(tracks)} треков</i>\n" if meta else f"<i>{len(tracks)} треков</i>\n")
            + f"\n<i>{t(await db.user_lang(call.from_user.id), 'album_tracks_hint')}</i>"
        )
        try:
            await call.message.edit_text(text, reply_markup=album_tracks_kb(source, cid, keys))
        except Exception:
            await call.message.answer(text, reply_markup=album_tracks_kb(source, cid, keys))
        await call.answer()
    elif action == "dlall":
        await call.answer("⌁ Начинаю скачивание альбома…")
        await download_album(call, album, tracks)
    else:
        await call.answer()


async def download_album(call: CallbackQuery, album: Track, tracks: list[Track]) -> None:
    status = await call.bot.send_message(
        call.message.chat.id,
        f"⌁ Скачиваю альбом «{esc(album.title)}» — 0/{len(tracks)}",
    )
    done = failed = 0
    for track in tracks:
        try:
            path = await downloader.download(track)
        except Exception:
            failed += 1
            continue
        done += 1
        cover = None
        if track.artwork:
            try:
                cover = await fetch_cover(http_session(), track.thumbnail_small())
            except Exception:
                pass
        try:
            await call.bot.send_audio(
                call.message.chat.id,
                FSInputFile(path),
                title=track.title[:60],
                performer=track.artist[:60],
                caption=short_caption(track, False),
                thumbnail=FSInputFile(cover) if cover else None,
            )
        except Exception:
            await call.bot.send_audio(call.message.chat.id, FSInputFile(path), title=track.title[:60])
        await db.add_history(call.from_user.id, track.key, track.to_dict())
        if done % 3 == 0 or done == len(tracks):
            try:
                await status.edit_text(
                    f"⌁ Альбом «{esc(album.title)}» — {done}/{len(tracks)}"
                    + (f" · ошибок: {failed}" if failed else "")
                )
            except Exception:
                pass
        await asyncio.sleep(1.5)
    try:
        await status.edit_text(
            f"✓ Альбом «{esc(album.title)}»: скачано {done}"
            + (f", не удалось {failed}" if failed else "")
        )
    except Exception:
        pass
