import asyncio

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message, MessageReactionUpdated

from plugie import config
from plugie import db
from plugie.formatting import esc
from plugie.i18n import t
from plugie.keyboards import album_tracks_kb, group_vote_kb, playlist_pick_kb, song_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer, downloader, itunes, lyrics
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

    # Инлайн-карточка: у такого сообщения нет chat_id, поэтому песню нельзя
    # отправить через send_audio — вставляем её в само сообщение чата
    # через editMessageMedia (см. handlers/inline.deliver_inline_track).
    if call.inline_message_id and action in ("getall", "open"):
        from plugie.handlers.inline import deliver_inline_track

        await call.answer()
        await db.add_history(call.from_user.id, track.key, track.to_dict())
        asyncio.create_task(
            deliver_inline_track(call.bot, track, call.inline_message_id, call.from_user.id)
        )
        return

    if action == "getall":
        await call.answer()
        is_audio_msg = getattr(call.message, "audio", None) is not None
        origin_id = call.message.message_id if (call.message and not is_audio_msg) else None
        lang = await db.user_lang(call.from_user.id)
        status = await call.bot.send_message(
            chat_id, t(lang, "preparing", label=f"<b>{esc(track.label)}</b>")
        )
        asyncio.create_task(
            deliver_track(
                call.bot, chat_id, call.from_user.id, track, status,
                origin_msg_id=origin_id,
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
    origin_msg_id: int | None = None,
    group_moderate: bool = False,
) -> dict | None:
    """Отправляет песню в чат. При group_moderate=True (группа) песня получает
    кнопки группового голосования ✓/✗, а отдельное сообщение с длинным текстом
    связывается с тем же голосованием: при удалении удаляются оба сообщения.
    Возвращает ids отправленных сообщений."""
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

    # Текст качается параллельно с песней — к этому моменту он обычно уже готов.
    # Ждём до 6 сек, чтобы отправить файл СРАЗУ С текстом.
    lyrics_text = None
    try:
        lyrics_text = await asyncio.wait_for(asyncio.shield(lyrics_task), timeout=6)
    except Exception:
        lyrics_text = None

    caption = header
    lyrics_in_caption = False
    # В групповом режиме текст всегда идёт отдельным связанным с голосованием
    # сообщением — в подписи аудио только название, чтобы не было «раздвоения»
    if lyrics_text and not group_moderate and len(header) + len(lyrics_text) + 60 <= 1024:
        cut = lyrics_text if len(lyrics_text) <= 900 else lyrics_text[:900] + " …"
        caption = header + f"\n<blockquote expandable>{esc(cut)}</blockquote>"
        lyrics_in_caption = True

    sent = await bot.send_audio(
        chat_id,
        FSInputFile(path),
        title=track.title[:60] or path.stem[:60],
        performer=track.artist[:60] or "Plugie",
        caption=caption,
        thumbnail=FSInputFile(cover) if cover else None,
        reply_markup=group_vote_kb() if group_moderate else song_kb(track.key),
    )
    try:
        file_id = sent.audio.file_id
        if file_id:
            await db.save_audio_file(track.key, file_id)
    except Exception:
        pass
    cch.last_track[chat_id] = (track.key, track.to_dict())
    cch.message_track[(chat_id, sent.message_id)] = track.key
    while len(cch.message_track) > 5000:
        cch.message_track.pop(next(iter(cch.message_track)))

    vote_id = None
    if group_moderate:
        from plugie.handlers.group import start_audio_vote

        vote_id = await start_audio_vote(bot, chat_id, sent.message_id, caption)

    # Текст готов, но не влез в подпись (длинный) — отправляем следом разворачиваемой цитатой
    lyrics_msg_id = None
    if lyrics_text and not lyrics_in_caption:
        full = lyrics_text if len(lyrics_text) <= 3500 else lyrics_text[:3500] + " …"
        full = f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n<blockquote expandable>{esc(full)}</blockquote>"
        try:
            lyrics_msg = await bot.send_message(chat_id, full)
            lyrics_msg_id = lyrics_msg.message_id
            if vote_id:
                from plugie.handlers.group import add_vote_text_item

                linked = await add_vote_text_item(vote_id, lyrics_msg_id, full)
                if not linked:
                    current = await db.group_vote_get(vote_id)
                    if not current or current["status"] == "rejected":
                        try:
                            await bot.delete_message(chat_id, lyrics_msg_id)
                        except Exception:
                            pass
        except Exception:
            pass

    # Если текст не успел за 6 сек — дотянем и добавим в сообщение следом
    if not lyrics_text and lyrics_task and not lyrics_task.done():
        async def _late_lyrics() -> None:
            try:
                lt = await asyncio.wait_for(lyrics_task, timeout=30)
            except Exception:
                return
            if not lt:
                return
            full = lt if len(lt) <= 3500 else lt[:3500] + " …"
            if group_moderate:
                # В группе длинный текст — отдельное сообщение, связанное
                # с голосованием; подпись аудио с кнопками не трогаем.
                # Если голосование уже удалило песню, текст не отправляем.
                if vote_id:
                    current = await db.group_vote_get(vote_id)
                    if not current or current["status"] == "rejected":
                        return
                try:
                    msg = await bot.send_message(
                        chat_id,
                        f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n"
                        f"<blockquote expandable>{esc(full)}</blockquote>",
                    )
                    if vote_id:
                        from plugie.handlers.group import add_vote_text_item

                        linked = await add_vote_text_item(vote_id, msg.message_id, full)
                        if not linked:
                            current = await db.group_vote_get(vote_id)
                            if not current or current["status"] == "rejected":
                                try:
                                    await bot.delete_message(chat_id, msg.message_id)
                                except Exception:
                                    pass
                except Exception:
                    pass
                return
            if len(header) + len(full) + 60 <= 1024:
                cut = lt if len(lt) <= 900 else lt[:900] + " …"
                try:
                    await bot.edit_message_caption(
                        chat_id=chat_id,
                        message_id=sent.message_id,
                        caption=header + f"\n<blockquote expandable>{esc(cut)}</blockquote>",
                    )
                    return
                except Exception:
                    pass
            await bot.send_message(
                chat_id,
                f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n"
                f"<blockquote expandable>{esc(full)}</blockquote>",
            )

        asyncio.create_task(_late_lyrics())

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
    await db.add_history(user_id, track.key, track.to_dict())
    return {"audio_id": sent.message_id, "lyrics_id": lyrics_msg_id, "vote_id": vote_id}


async def send_song_with_lyrics(
    bot, chat_id: int, track: Track, path, cover, lyrics_text: str | None,
) -> bool:
    """Единая отправка песни: подпись + текст (в подписи или следом цитатой) + ♥ ＋.
    Возвращает True, только если файл реально отправлен в чат."""
    header = short_caption(track)
    caption = header
    if lyrics_text and len(header) + len(lyrics_text) + 60 <= 1024:
        cut = lyrics_text if len(lyrics_text) <= 900 else lyrics_text[:900] + " …"
        caption = header + f"\n<blockquote expandable>{esc(cut)}</blockquote>"
    sent = None
    try:
        sent = await bot.send_audio(
            chat_id,
            FSInputFile(path),
            title=track.title[:60] or path.stem[:60],
            performer=track.artist[:60] or "Plugie",
            caption=caption,
            thumbnail=FSInputFile(cover) if cover else None,
            reply_markup=song_kb(track.key),
        )
    except Exception:
        try:
            sent = await bot.send_audio(chat_id, FSInputFile(path), title=track.title[:60] or path.stem[:60])
        except Exception:
            return False
    try:
        file_id = sent.audio.file_id
        if file_id:
            await db.save_audio_file(track.key, file_id)
    except Exception:
        pass
    cch.message_track[(chat_id, sent.message_id)] = track.key
    while len(cch.message_track) > 5000:
        cch.message_track.pop(next(iter(cch.message_track)))
    # Длинный текст не влез в подпись — отправляем следом разворачиваемой цитатой
    if lyrics_text and len(header) + len(lyrics_text) + 60 > 1024:
        full = lyrics_text if len(lyrics_text) <= 3500 else lyrics_text[:3500] + " …"
        try:
            await bot.send_message(
                chat_id,
                f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n"
                f"<blockquote expandable>{esc(full)}</blockquote>",
            )
        except Exception:
            pass
    return True


def _schedule_late_lyrics(bot, chat_id: int, track: Track, lyrics_task) -> None:
    """Текст ещё грузится — дошлём следом, когда придёт (не блокируя очередь)."""

    async def _late() -> None:
        try:
            lt = await asyncio.wait_for(lyrics_task, timeout=25)
        except Exception:
            return
        if not lt:
            return
        full = lt if len(lt) <= 3500 else lt[:3500] + " …"
        try:
            await bot.send_message(
                chat_id,
                f"<b>✎ {esc(track.title)} — {esc(track.artist)}</b>\n"
                f"<blockquote expandable>{esc(full)}</blockquote>",
            )
        except Exception:
            pass

    asyncio.create_task(_late())


async def _cover_for(track: Track):
    """Обложка: из метаданных, а для мета-треков (Spotify и др.) — быстрый поиск artwork."""
    if track.artwork:
        return await fetch_cover(http_session(), track.thumbnail_small())
    try:
        res = await itunes.search(f"{track.artist} {track.title}".strip(), limit=1)
        if res and res[0].artwork:
            track.artwork = res[0].artwork
            return await fetch_cover(http_session(), track.thumbnail_small())
    except Exception:
        pass
    try:
        res = await deezer.search(f"{track.artist} {track.title}".strip(), limit=1)
        if res and res[0].artwork:
            track.artwork = res[0].artwork
            return await fetch_cover(http_session(), track.thumbnail_small())
    except Exception:
        pass
    return None


async def batch_download_tracks(
    bot, chat_id: int, user_id: int, tracks: list[Track],
    label: str = "Плейлист", status: Message | None = None,
) -> None:
    if not tracks:
        return
    if status is None:
        status = await bot.send_message(chat_id, f"⌁ {esc(label)} · {len(tracks)} треков — качаю…")
    done = 0
    failed: list[Track] = []
    for track in tracks:
        dl_task = asyncio.create_task(downloader.download(track))
        lyrics_task = asyncio.create_task(get_lyrics_cached(track))
        cover_task = asyncio.create_task(_cover_for(track))
        try:
            path = await dl_task
        except Exception:
            lyrics_task.cancel()
            cover_task.cancel()
            failed.append(track)
            continue
        cover = None
        try:
            cover = await asyncio.wait_for(cover_task, timeout=8)
        except Exception:
            cover = None
        lyrics_text = None
        try:
            lyrics_text = await asyncio.wait_for(asyncio.shield(lyrics_task), timeout=5)
        except Exception:
            lyrics_text = None
        sent_ok = await send_song_with_lyrics(bot, chat_id, track, path, cover, lyrics_text)
        if not lyrics_text and lyrics_task and not lyrics_task.done():
            if sent_ok:
                _schedule_late_lyrics(bot, chat_id, track, lyrics_task)
            else:
                lyrics_task.cancel()
        else:
            lyrics_task.cancel()
        if not sent_ok:
            # Файл скачан, но в чат не отправился — считаем как не скачанный
            failed.append(track)
            continue
        done += 1
        await db.add_history(user_id, track.key, track.to_dict())
        filled = round(10 * done / len(tracks))
        bar = "▰" * filled + "▱" * (10 - filled)
        try:
            await status.edit_text(
                f"⌁ {esc(label)} · {bar} · {done}/{len(tracks)}"
                + (f" · ошибок: {len(failed)}" if failed else "")
            )
        except Exception:
            pass
        await asyncio.sleep(1.0)

    # Второй заход по упавшим — с «мягким» запросом (поиск по названию + прямая ссылка)
    if failed:
        try:
            await status.edit_text(f"⏳ Вторая попытка для {len(failed)} треков…")
        except Exception:
            pass
        still_failed: list[Track] = []
        for track in failed:
            try:
                path = await downloader.download_soft(track)
            except Exception:
                still_failed.append(track)
                continue
            sent_ok = await send_song_with_lyrics(bot, chat_id, track, path, None, None)
            if not sent_ok:
                still_failed.append(track)
                continue
            done += 1
            await db.add_history(user_id, track.key, track.to_dict())
            await asyncio.sleep(1.0)
        failed = still_failed

    # Финал — отдельным сообщением (статус с прогрессом убираем)
    if status:
        try:
            await status.delete()
        except Exception:
            pass
    text = f"✓ {esc(label)}: скачано {done} из {len(tracks)}"
    if failed:
        names = ", ".join(esc(tr.label) for tr in failed[:10])
        if len(failed) > 10:
            names += f" и ещё {len(failed) - 10}"
        text += f"\n⚠ Не скачались: {names}"
    try:
        await bot.send_message(chat_id, text)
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


FAV_EMOJI = {"❤", "❤️", "♥", "🥰", "😍"}
PLAYLIST_EMOJI = {"🔥", "💯", "👌"}


@router.message_reaction()
async def on_reaction(reaction: MessageReactionUpdated, bot: Bot):
    """Реакция на песню: ❤ — в избранное, 🔥 — в плейлист. Без сообщений и кнопок."""
    emojis = {getattr(r, "emoji", "") for r in (reaction.new_reaction or [])}
    key = cch.message_track.get((reaction.chat.id, reaction.message_id))
    if not key or not (emojis & (FAV_EMOJI | PLAYLIST_EMOJI)):
        return
    track = cch.get_track(key)
    if not track:
        return
    user_id = reaction.user.id if reaction.user else 0
    if not user_id:
        return
    if emojis & FAV_EMOJI and not await db.is_favorite(user_id, key):
        await db.add_favorite(user_id, key, track.to_dict())
    elif emojis & PLAYLIST_EMOJI:
        names = await db.playlist_list(user_id)
        if len(names) == 1:
            await db.playlist_add_track(user_id, names[0], key, track.to_dict())
        elif names:
            from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

            kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text=f"➕ {n[:28]}", callback_data=f"pl:add:{n[:24]}:{key}:0:0")]
                    for n in names
                ]
            )
            try:
                await bot.send_message(reaction.chat.id, f"➕ «{esc(track.title)}» →", reply_markup=kb)
            except Exception:
                pass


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
    await batch_download_tracks(
        call.bot, call.message.chat.id, call.from_user.id, tracks,
        label=f"Альбом «{album.title}»",
    )
