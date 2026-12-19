import asyncio
import json
import logging
import time

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from plugie import db
from plugie.formatting import esc
from plugie.i18n import t
from plugie.keyboards import group_results_kb, group_vote_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer, downloader, itunes
from plugie.handlers.track import short_caption

router = Router(name="group")
logger = logging.getLogger("plugie.group")

# Итог голосования фиксируем не мгновенно, а после тишины — люди успевают передумать
VOTE_GRACE_SEC = 10
RESULTS_LIMIT = 8
GROUP_CHAT_TYPES = ("group", "supergroup")

_finalize_tasks: dict[int, asyncio.Task] = {}


async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("creator", "administrator")
    except Exception:
        return False


async def _total_members(chat_id: int) -> int:
    """Сколько людей считаем для кворума: ручная поправка админа или
    автоматически — все не-боты, которых бот видел в чате (сообщения + голоса)."""
    settings = await db.get_group_settings(chat_id)
    if settings["expected_members"]:
        return settings["expected_members"]
    return len(await db.group_known_members(chat_id))


def _needed_yes(quorum_mode: str, total: int) -> int:
    if quorum_mode == "democracy":
        return total // 2 + 1
    return total


def _quorum_met(quorum_mode: str, yes: int, no: int, total: int) -> bool:
    if total <= 0:
        return False
    if quorum_mode == "democracy":
        return yes > total / 2
    # Абсолют: все «за» и ни одного «против»
    return no == 0 and yes >= total


async def _render_vote(bot: Bot, vote: dict) -> None:
    """Обновляем подпись и кнопки с живым счётом."""
    track = Track.from_dict(json.loads(vote["track_data"]))
    settings = await db.get_group_settings(vote["chat_id"])
    yes, no = await db.group_vote_counts(vote["id"])
    total = await _total_members(vote["chat_id"])
    need = _needed_yes(settings["quorum_mode"], total)
    lang = await db.user_lang(vote["chat_id"])
    caption = short_caption(track) + "\n" + t(
        lang, "grp_vote_caption", yes=yes, no=no, need=need
    )
    try:
        await bot.edit_message_caption(
            vote["chat_id"],
            vote["message_id"],
            caption=caption,
            reply_markup=group_vote_kb(yes, no),
        )
    except Exception as exc:
        logger.warning("group vote render failed for %s: %s", vote["id"], exc)


async def _accept_vote(bot: Bot, vote: dict) -> None:
    chat_id = vote["chat_id"]
    track = Track.from_dict(json.loads(vote["track_data"]))
    lang = await db.user_lang(chat_id)
    if await db.group_playlist_has(chat_id, track.key):
        note = t(lang, "grp_vote_already")
    else:
        await db.group_playlist_add(chat_id, track.key, track.to_dict())
        note = t(lang, "grp_vote_accepted")
    await db.group_vote_finalize(vote["id"], "accepted")
    try:
        await bot.edit_message_caption(
            chat_id,
            vote["message_id"],
            caption=short_caption(track) + "\n" + note,
            reply_markup=None,
        )
    except Exception as exc:
        logger.warning("group vote accept render failed for %s: %s", vote["id"], exc)


async def _reject_vote(bot: Bot, vote: dict) -> None:
    await db.group_vote_finalize(vote["id"], "rejected")
    try:
        await bot.delete_message(vote["chat_id"], vote["message_id"])
    except Exception as exc:
        logger.warning("group vote delete failed for %s: %s", vote["id"], exc)


def _schedule_finalize(bot: Bot, vote: dict) -> None:
    """Через 10 секунд тишины проверяем кворум: сошёлся — песню принимаем."""
    old = _finalize_tasks.pop(vote["id"], None)
    if old:
        old.cancel()
    scheduled_last_vote_at = vote["last_vote_at"]

    async def _run() -> None:
        try:
            await asyncio.sleep(VOTE_GRACE_SEC)
            fresh = await db.group_vote_get(vote["id"])
            if not fresh or fresh["status"] != "open":
                return
            if fresh["last_vote_at"] != scheduled_last_vote_at:
                return  # за окном были новые голоса — свой task их переназначит
            settings = await db.get_group_settings(fresh["chat_id"])
            yes, no = await db.group_vote_counts(fresh["id"])
            total = await _total_members(fresh["chat_id"])
            if _quorum_met(settings["quorum_mode"], yes, no, total):
                await _accept_vote(bot, fresh)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("group vote finalize failed for %s", vote["id"])
        finally:
            _finalize_tasks.pop(vote["id"], None)

    _finalize_tasks[vote["id"]] = asyncio.create_task(_run())


async def group_votes_maintenance(bot: Bot) -> None:
    """Раз в час: истёкшие голосования (принимаем при кворуме, иначе удаляем
    сообщение) и страховка после перезапуска бота."""
    now = int(time.time())
    for vote in await db.group_votes_open():
        try:
            settings = await db.get_group_settings(vote["chat_id"])
            yes, no = await db.group_vote_counts(vote["id"])
            total = await _total_members(vote["chat_id"])
            met = _quorum_met(settings["quorum_mode"], yes, no, total)
            if vote["deadline"] <= now:
                if met:
                    await _accept_vote(bot, vote)
                else:
                    await _reject_vote(bot, vote)
            elif met and now - vote["last_vote_at"] >= VOTE_GRACE_SEC:
                await _accept_vote(bot, vote)
        except Exception:
            logger.exception("group votes maintenance failed for %s", vote["id"])


async def _search_title(q: str) -> list[Track]:
    it, dz = await asyncio.gather(itunes.search(q), deezer.search(q))
    seen: set[str] = set()
    out: list[Track] = []
    for track in it + dz:
        if not track.title or track.key in seen:
            continue
        seen.add(track.key)
        out.append(track)
    return out


async def handle_group_text(message: Message, bot: Bot) -> bool:
    """Вызывается из общего text-handler: True — сообщение обработано групповым
    режимом, False — групповой режим выключен, пусть работает обычный поиск."""
    chat = message.chat
    if chat.type not in GROUP_CHAT_TYPES:
        return False
    settings = await db.get_group_settings(chat.id)
    if not settings["enabled"]:
        return False
    user = message.from_user
    lang = await db.user_lang(user.id) if user else "ru"
    if user and not user.is_bot:
        await db.remember_group_member(chat.id, user.id)
    text = (message.text or "").strip()
    if not text or len(text) > 300:
        return True
    is_admin = bool(user) and await _is_admin(bot, chat.id, user.id)
    mode = settings["music_mode"]
    if mode == "curator" and not is_admin:
        await message.answer(t(lang, "grp_curator_notice"))
        return True
    if mode == "cleaner" and not is_admin:
        # Уборщик: бот-админ молча удаляет чужие запросы
        try:
            await bot.delete_message(chat.id, message.message_id)
        except Exception:
            pass
        return True
    try:
        tracks = (await _search_title(text))[:RESULTS_LIMIT]
    except Exception as exc:
        logger.warning("group search failed: %s", exc)
        await message.answer(t(lang, "no_network"))
        return True
    if not tracks:
        await message.answer(t(lang, "not_found"))
        return True
    keys = [cch.remember_track(tr) for tr in tracks]
    cch.last_results[chat.id] = ("group", keys, 0, "group")
    lines = "\n".join(f"{i}. {esc(tr.label)}" for i, tr in enumerate(tracks, start=1))
    await message.answer(
        t(lang, "grp_pick", n=len(tracks)) + "\n" + lines,
        reply_markup=group_results_kb(keys),
    )
    return True


@router.message(Command("musicgroup"))
async def cmd_musicgroup(message: Message, bot: Bot):
    chat = message.chat
    if chat.type not in GROUP_CHAT_TYPES:
        await message.answer("⚠ Команда работает только в группах.")
        return
    user = message.from_user
    lang = await db.user_lang(user.id) if user else "ru"
    if not user or not await _is_admin(bot, chat.id, user.id):
        await message.answer(t(lang, "grp_admin_only"))
        return
    parts = (message.text or "").split()[1:]
    action = parts[0] if parts else "status"
    settings = await db.get_group_settings(chat.id)

    if action == "on":
        await db.set_group_settings(chat.id, enabled=1)
        await message.answer(t(lang, "grp_enabled"))
    elif action == "off":
        await db.set_group_settings(chat.id, enabled=0)
        await message.answer(t(lang, "grp_disabled"))
    elif action == "quorum" and len(parts) > 1 and parts[1] in ("absolute", "democracy"):
        await db.set_group_settings(chat.id, quorum_mode=parts[1])
        mode = t(lang, f"grp_quorum_{parts[1]}")
        await message.answer(t(lang, "grp_quorum_set", mode=mode))
    elif action == "days" and len(parts) > 1 and parts[1].isdigit():
        days = max(1, min(int(parts[1]), 30))
        await db.set_group_settings(chat.id, vote_days=days)
        await message.answer(t(lang, "grp_days_set", n=days))
    elif action == "members" and len(parts) > 1 and parts[1].isdigit():
        n = max(0, int(parts[1]))
        await db.set_group_settings(chat.id, expected_members=n)
        await message.answer(t(lang, "grp_members_set", n=n))
    elif action == "list":
        tracks = await db.group_playlist_list(chat.id)
        if not tracks:
            await message.answer(t(lang, "grp_playlist_empty"))
        else:
            items = "\n".join(
                f"{i}. {esc(Track.from_dict(tr).label)}" for i, tr in enumerate(tracks, start=1)
            )
            await message.answer(t(lang, "grp_playlist_list", n=len(tracks), items=items))
    elif action == "status":
        tracks = await db.group_playlist_list(chat.id)
        known = len(await db.group_known_members(chat.id))
        members = settings["expected_members"] or f"авто ({known})"
        await message.answer(
            t(lang, "grp_status",
              state=t(lang, "grp_state_on" if settings["enabled"] else "grp_state_off"),
              quorum=t(lang, f"grp_quorum_{settings['quorum_mode']}"),
              days=settings["vote_days"],
              mode=t(lang, f"grp_mode_{settings['music_mode']}"),
              members=members,
              tracks=len(tracks))
        )
    else:
        await message.answer(t(lang, "grp_bad_args"))


@router.message(Command("musicmode"))
async def cmd_musicmode(message: Message, bot: Bot):
    chat = message.chat
    if chat.type not in GROUP_CHAT_TYPES:
        await message.answer("⚠ Команда работает только в группах.")
        return
    user = message.from_user
    lang = await db.user_lang(user.id) if user else "ru"
    if not user or not await _is_admin(bot, chat.id, user.id):
        await message.answer(t(lang, "grp_admin_only"))
        return
    parts = (message.text or "").split()[1:]
    aliases = {"🤝": "friendly", "🧹": "cleaner", "👑": "curator"}
    mode = aliases.get(parts[0], parts[0]) if parts else ""
    if mode in ("friendly", "cleaner", "curator"):
        await db.set_group_settings(chat.id, music_mode=mode)
        await message.answer(t(lang, "grp_mode_set", mode=t(lang, f"grp_mode_{mode}")))
    elif not parts:
        settings = await db.get_group_settings(chat.id)
        await message.answer(t(lang, "grp_mode_set", mode=t(lang, f"grp_mode_{settings['music_mode']}")))
    else:
        await message.answer(t(lang, "grp_bad_args"))


@router.callback_query(F.data.startswith("gvpick:"))
async def group_pick(call: CallbackQuery, bot: Bot):
    key = call.data.split(":", 1)[1]
    track = cch.get_track(key)
    if not track or not call.message:
        await call.answer("⌁ Данные устарели — найди заново", show_alert=True)
        return
    chat_id = call.message.chat.id
    user = call.from_user
    lang = await db.user_lang(user.id)
    settings = await db.get_group_settings(chat_id)
    if not settings["enabled"]:
        await call.answer(t(lang, "grp_disabled"), show_alert=True)
        return
    if await db.group_playlist_has(chat_id, track.key):
        await call.answer(t(lang, "grp_already", label=track.label), show_alert=True)
        return
    await call.answer()
    status = await bot.send_message(
        chat_id, t(lang, "grp_preparing", label=f"<b>{esc(track.label)}</b>")
    )
    try:
        path = await downloader.download(track)
    except Exception as exc:
        try:
            await status.edit_text(f"⚠ {esc(str(exc))}")
        except Exception:
            pass
        return
    try:
        await status.delete()
    except Exception:
        pass
    sent = await bot.send_audio(
        chat_id,
        FSInputFile(path),
        title=track.title[:60] or "Plugie",
        performer=track.artist[:60] or "Plugie",
        caption=short_caption(track),
    )
    try:
        if sent.audio and sent.audio.file_id:
            await db.save_audio_file(track.key, sent.audio.file_id)
    except Exception:
        pass
    vote = await db.group_vote_create(
        chat_id, sent.message_id, track.key, track.to_dict(),
        int(time.time()) + settings["vote_days"] * 86400,
    )
    await _render_vote(bot, await db.group_vote_get(vote))


@router.callback_query(F.data.startswith("gv:"))
async def group_vote_call(call: CallbackQuery, bot: Bot):
    if not call.message or call.from_user.is_bot:
        return
    chat_id = call.message.chat.id
    user = call.from_user
    lang = await db.user_lang(user.id)
    vote = await db.group_vote_by_message(chat_id, call.message.message_id)
    if not vote:
        await call.answer(t(lang, "grp_vote_closed"), show_alert=True)
        return
    choice = "yes" if call.data == "gv:yes" else "no"
    await db.group_vote_set_choice(vote["id"], user.id, choice)
    await db.remember_group_member(chat_id, user.id)
    await call.answer(t(lang, f"grp_vote_recorded_{choice}"))
    fresh = await db.group_vote_get(vote["id"])
    await _render_vote(bot, fresh)
    _schedule_finalize(bot, fresh)


@router.callback_query(F.data == "gvcancel")
async def group_cancel(call: CallbackQuery):
    await call.answer()
    if call.message:
        try:
            await call.message.delete()
        except Exception:
            pass
