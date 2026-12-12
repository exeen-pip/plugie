import html

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from plugie import db
from plugie.formatting import track_list_line
from plugie.keyboards import (
    back_to_menu_kb,
    playlist_open_kb,
    playlists_kb,
    results_kb,
)
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import downloader

router = Router(name="library")


class PlaylistStates(StatesGroup):
    creating = State()


async def _send_track_list(call: CallbackQuery, title: str, track_dicts: list[dict], qh: str) -> None:
    tracks = [Track.from_dict(d) if isinstance(d, dict) else d for d in track_dicts]
    keys = [cch.remember_track(tr) for tr in tracks]
    lines = [f"<b>{title}</b>", f"<i>{len(keys)} шт.</i>", ""]
    if call.message and call.message.chat:
        cch.last_results[call.message.chat.id] = (qh, keys, 0, "title")
    if not keys:
        lines.append("∅ Пока пусто. Найди музыку и добавь!")
        await call.message.edit_text("\n".join(lines), reply_markup=back_to_menu_kb())
        await call.answer()
        return
    for i, key in enumerate(keys[:10], start=1):
        track = cch.get_track(key)
        if track:
            lines.append(track_list_line(i, track))
    await call.message.edit_text("\n".join(lines), reply_markup=results_kb(qh, keys, 0))
    await call.answer()


@router.callback_query(F.data.startswith("lib:"))
async def library_action(call: CallbackQuery):
    _, kind, _page = call.data.split(":")
    user_id = call.from_user.id
    if kind == "fav":
        items = await db.list_favorites(user_id)
        await _send_track_list(call, "♥ Избранное", items, "fav")
    elif kind == "hist":
        items = await db.list_history(user_id)
        await _send_track_list(call, "🕘 История", items, "hist")
    else:
        await call.answer()


@router.message(Command("playlists"))
async def cmd_playlists(message: Message):
    names = await db.playlist_list(message.from_user.id)
    text = "<b>▤ Мои плейлисты</b>" if names else "<b>▤ Мои плейлисты</b>\n\n∅ Пока пусто — создай первый!"
    await message.answer(text, reply_markup=playlists_kb(names))


@router.callback_query(F.data.startswith("pl:"))
async def playlist_action(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":")
    action = parts[1]
    user_id = call.from_user.id

    if action == "list":
        names = await db.playlist_list(user_id)
        text = "<b>▤ Мои плейлисты</b>" if names else "<b>▤ Мои плейлисты</b>\n\n∅ Пока пусто — создай первый!"
        await call.message.edit_text(text, reply_markup=playlists_kb(names))
        await call.answer()
    elif action == "new":
        await state.set_state(PlaylistStates.creating)
        await call.message.answer("➕ Пришли название нового плейлиста одной строкой.")
        await call.answer()
    elif action == "open":
        name = ":".join(parts[2:])
        items = await db.playlist_tracks(user_id, name)
        keys = [cch.remember_track(t) for t in items]
        lines = [f"<b>▤ {html.escape(name)}</b>", f"<i>{len(keys)} треков</i>", ""]
        for i, key in enumerate(keys[:10], start=1):
            track = cch.get_track(key)
            if track:
                lines.append(track_list_line(i, track))
        await call.message.edit_text("\n".join(lines), reply_markup=playlist_open_kb(name, keys))
        await call.answer()
    elif action == "del":
        name = ":".join(parts[2:])
        await db.playlist_delete(user_id, name)
        names = await db.playlist_list(user_id)
        await call.message.edit_text(
            "🗑 Плейлист удалён.\n\n<b>▤ Мои плейлисты</b>", reply_markup=playlists_kb(names)
        )
        await call.answer("🗑 Удалено")
    elif action == "add":
        # pl:add:{name}:{key}:{qh}:{page} — имя может содержать ":", поэтому ключ берём как parts[-3]
        # (два последних поля — qh и page, qh бывает пустым)
        name, key = ":".join(parts[2:-3]), parts[-3]
        track = cch.get_track(key)
        if not track:
            await call.answer("⌁ Трек устарел", show_alert=True)
            return
        await db.playlist_add_track(user_id, name, key, track.to_dict())
        await call.answer(f"➕ Добавлено в «{name}»")
    elif action == "dlall":
        name = ":".join(parts[2:])
        await download_playlist(call, user_id, name)
    else:
        await call.answer()


@router.message(PlaylistStates.creating, F.text)
async def playlist_create(message: Message, state: FSMContext):
    name = message.text.strip()[:40]
    ok = await db.playlist_create(message.from_user.id, name)
    await state.clear()
    if ok:
        await message.answer(
            f"✓ Плейлист «{html.escape(name)}» создан.\nДобавляй в него треки кнопкой «➕ В плейлист».",
            reply_markup=back_to_menu_kb(),
        )
    else:
        await message.answer(
            "⚠ Плейлист с таким именем уже существует.", reply_markup=back_to_menu_kb()
        )


async def download_playlist(call: CallbackQuery, user_id: int, name: str) -> None:
    import asyncio

    from aiogram.types import FSInputFile

    items = await db.playlist_tracks(user_id, name)
    if not items:
        await call.answer("∅ Плейлист пуст", show_alert=True)
        return
    tracks = [Track.from_dict(d) for d in items]
    status = await call.bot.send_message(
        call.message.chat.id, f"⌁ Скачиваю плейлист «{html.escape(name)}» — 0/{len(tracks)}"
    )
    done = failed = 0
    for track in tracks:
        try:
            path = await downloader.download(track)
        except Exception:
            failed += 1
            continue
        done += 1
        try:
            await call.bot.send_audio(
                call.message.chat.id,
                FSInputFile(path),
                title=track.title[:60],
                performer=track.artist[:60],
            )
        except Exception:
            await call.bot.send_audio(call.message.chat.id, FSInputFile(path), title=track.title[:60])
        await db.add_history(user_id, track.key, track.to_dict())
        if done % 3 == 0 or done == len(tracks):
            try:
                await status.edit_text(
                    f"⌁ Плейлист «{html.escape(name)}» — {done}/{len(tracks)}"
                    + (f" · ошибок: {failed}" if failed else "")
                )
            except Exception:
                pass
        await asyncio.sleep(1.5)
    try:
        await status.edit_text(
            f"✓ Плейлист «{html.escape(name)}»: скачано {done}"
            + (f", не удалось {failed}" if failed else "")
        )
    except Exception:
        pass
    await call.answer()
