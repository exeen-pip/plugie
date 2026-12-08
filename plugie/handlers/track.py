import asyncio

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message

from plugie import config
from plugie import db
from plugie.formatting import esc, track_card
from plugie.keyboards import album_tracks_kb, playlist_pick_kb, track_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import downloader, itunes, lyrics
from plugie.services.cache import fetch_cover
from plugie.services.http import OfflineError

router = Router(name="track")

DL_NOTE = "⌁ Файл готовится, это может занять до минуты…"


@router.callback_query(F.data.startswith("tr:"))
async def track_action(call: CallbackQuery):
    parts = call.data.split(":")
    _, key, action, qh, page_raw = (parts + ["", "0"])[:5]
    page = int(page_raw or 0)
    track = cch.get_track(key)
    if not track:
        await call.answer("⌁ Данные трека устарели — найди его заново", show_alert=True)
        return

    if action == "open":
        await call.answer()
        if not track.source_id and track.collection_id:
            await open_album_entry(call, track, qh, page)
        else:
            await open_track_card(call, track, qh, page)
    elif action == "dl":
        await call.answer(DL_NOTE, show_alert=False)
        await start_download(call, track, qh, page)
    elif action == "lyr":
        await call.answer("✎ Ищу текст…")
        await show_lyrics(call, track, qh, page)
    elif action == "cov":
        await call.answer("🖼 Загружаю обложку…")
        await send_cover(call, track)
    elif action == "fav":
        await toggle_favorite(call, track)
    elif action == "topl":
        await call.answer()
        await pick_playlist(call, track, qh, page)
    elif action == "sim":
        await call.answer("🎤 Ищу треки автора…")
        await similar_tracks(call, track)
    else:
        await call.answer()


async def open_track_card(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    text = track_card(track, note="◆ Выбери действие кнопкой.")
    cached = await db.get_lyrics(track.artist, track.title)
    if cached:
        text = track_card(track, lyrics=cached, note="✎ Текст в кэше — доступен даже без интернета.")
    kb = track_kb(track, qh, page, fav=await db.is_favorite(call.from_user.id, track.key))
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        await call.message.answer(text, reply_markup=kb)


async def open_album_entry(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    tracks = await album_tracks(track)
    if not tracks:
        await call.answer("∅ Треки альбома не найдены", show_alert=True)
        return
    keys = [cch.remember_track(t) for t in tracks]
    cch.last_results[call.message.chat.id] = (f"alb{track.collection_id[:6]}", keys, page)
    meta = " · ".join(x for x in (track.year, esc(track.genre)) if x)
    text = (
        f"<b>💿 {esc(track.title)}</b>\n"
        f"<b>◆</b> {esc(track.artist)}\n"
        + (f"<i>{meta} · {len(tracks)} треков</i>\n" if meta else f"<i>{len(tracks)} треков</i>\n")
        + "\n<i>Нажми на трек или скачай весь альбом.</i>"
    )
    await call.message.edit_text(text, reply_markup=album_tracks_kb(track.source, track.collection_id, keys))


async def album_tracks(album: Track) -> list[Track]:
    if album.source == "deezer" and album.collection_id:
        from plugie.services.http import get_json

        try:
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
        except OfflineError:
            return []
    if album.collection_id:
        return await itunes.lookup_album(album.collection_id)
    return []


async def show_lyrics(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    text = await db.get_lyrics(track.artist, track.title)
    if not text:
        try:
            text = await lyrics.fetch_lyrics(
                track.artist,
                track.title,
                db_lookup=db.get_lyrics,
                db_save=db.cache_lyrics,
            )
        except OfflineError:
            text = None
    if not text:
        await call.answer("∅ Текст не найден для этого трека", show_alert=True)
        return
    card = track_card(track, lyrics=text, note="✎ Текст сохранён в кэше — доступен без интернета.")
    kb = track_kb(track, qh, page, fav=await db.is_favorite(call.from_user.id, track.key))
    try:
        if call.inline_message_id:
            await call.bot.edit_message_text(
                card, inline_message_id=call.inline_message_id, reply_markup=kb
            )
        else:
            await call.message.edit_text(card, reply_markup=kb)
    except Exception:
        await call.message.answer(card, reply_markup=kb)


async def send_cover(call: CallbackQuery, track: Track) -> None:
    from plugie.services.http import session

    path = await fetch_cover(session(), track.artwork) if track.artwork else None
    if not path:
        await call.answer("∅ Обложка недоступна", show_alert=True)
        return
    caption = f"<b>♪ {esc(track.title)}</b>\n◆ {esc(track.artist)}" + (
        f"\n◈ {esc(track.album)}" if track.album else ""
    )
    await call.bot.send_photo(call.message.chat.id, FSInputFile(path), caption=caption)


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


async def similar_tracks(call: CallbackQuery, track: Track) -> None:
    from plugie.handlers.search import render_results

    try:
        tracks = await itunes.search(track.artist, limit=20)
    except OfflineError:
        await call.message.answer("⌁ Сеть недоступна — поиск по автору требует интернета.")
        return
    if not tracks:
        await call.answer("∅ Не нашлось других треков", show_alert=True)
        return
    placeholder = await call.message.answer("⌁")
    await render_results(placeholder, "artist", track.artist, tracks, note=f"🎤 Похожие на «{track.label}»")


async def start_download(call: CallbackQuery, track: Track, qh: str, page: int) -> None:
    status = await call.bot.send_message(call.message.chat.id, DL_NOTE)
    asyncio.create_task(
        _download_and_send(call.bot, status, track, call.from_user.id)
    )


async def _download_and_send(bot, status: Message, track: Track, user_id: int) -> None:
    try:
        path = await downloader.download(track)
    except RuntimeError as exc:
        await status.edit_text(f"⚠ {esc(str(exc))}")
        return
    except OfflineError:
        await status.edit_text("⌁ Сеть недоступна, скачивание требует интернета.")
        return
    await status.delete()
    await send_audio_file(status.chat.id, track, path, bot=status.bot)
    await db.add_history(user_id, track.key, track.to_dict())


async def send_audio_file(chat_id: int, track: Track | None, path, bot) -> None:
    title = track.title if track else path.stem
    performer = track.artist if track else "Plugie"
    caption = track_card(track) if track else f"<b>♪ {esc(path.stem)}</b>"
    thumb = None
    if track and track.artwork:
        from plugie.services.http import session

        small = track.thumbnail_small()
        thumb = await fetch_cover(session(), small)
    try:
        await bot.send_audio(
            chat_id,
            FSInputFile(path),
            title=title[:60],
            performer=performer[:60],
            caption=caption,
            thumbnail=FSInputFile(thumb) if thumb else None,
        )
    except Exception:
        await bot.send_audio(chat_id, FSInputFile(path), title=title[:60], performer=performer[:60])


@router.callback_query(F.data.startswith("albpg:"))
async def album_page(call: CallbackQuery):
    _, source, cid, page_raw = call.data.split(":")
    page = int(page_raw)
    saved = cch.last_results.get(call.message.chat.id if call.message else 0)
    if not saved or not saved[0].startswith("alb"):
        await call.answer("⌁ Список устарел", show_alert=True)
        return
    _, keys, _ = saved
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    await call.message.edit_reply_markup(
        reply_markup=album_tracks_kb(source, cid, keys, page)
    )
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
            + "\n<i>Нажми на трек или скачай весь альбом.</i>"
        )
        await call.message.edit_text(
            text, reply_markup=album_tracks_kb(source, cid, keys)
        )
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
    done = 0
    failed = 0
    for track in tracks:
        try:
            path = await downloader.download(track)
        except Exception:
            failed += 1
            continue
        done += 1
        await send_audio_file(call.message.chat.id, track, path, bot=call.bot)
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
