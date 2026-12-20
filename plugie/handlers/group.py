import asyncio
import json
import logging
import time

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from plugie import db
from plugie.i18n import t
from plugie.keyboards import group_vote_kb

router = Router(name="group")
logger = logging.getLogger("plugie.group")

# Итог голосования фиксируем не мгновенно, а после тишины — люди успевают передумать
VOTE_GRACE_SEC = 10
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


def _payload(vote: dict) -> dict:
    try:
        return json.loads(vote["track_data"] or "{}")
    except Exception:
        return {}


def _items(vote: dict) -> list[dict]:
    """Сообщения, связанные с голосованием: первое — главное (с кнопками),
    остальные (например, отдельный текст песни) связаны с ним."""
    data = _payload(vote)
    items = data.get("items")
    if isinstance(items, list) and items:
        return items
    # Совместимость со старой записью: одно сообщение, его id в vote["message_id"]
    return [{
        "kind": data.get("kind", "audio"),
        "message_id": vote["message_id"],
        "content": data.get("content", "") or "",
    }]


async def _render_vote(bot: Bot, vote: dict) -> None:
    """Обновляем подпись главного сообщения и кнопки с живым счётом."""
    items = _items(vote)
    if not items:
        return
    main = items[0]
    settings = await db.get_group_settings(vote["chat_id"])
    yes, no = await db.group_vote_counts(vote["id"])
    total = await _total_members(vote["chat_id"])
    need = _needed_yes(settings["quorum_mode"], total)
    lang = await db.user_lang(vote["chat_id"])
    status = t(lang, "grp_vote_caption", yes=yes, no=no, need=need)
    content = main.get("content", "") or ""
    text = (content + "\n" + status) if content else status
    if len(text) > 1024:
        text = text[:1020] + " …"
    try:
        if main.get("kind") == "text":
            await bot.edit_message_text(
                text=text, chat_id=vote["chat_id"], message_id=main["message_id"],
                reply_markup=group_vote_kb(yes, no),
            )
        else:
            await bot.edit_message_caption(
                chat_id=vote["chat_id"], message_id=main["message_id"],
                caption=text, reply_markup=group_vote_kb(yes, no),
            )
    except Exception as exc:
        logger.warning("group vote render failed for %s: %s", vote["id"], exc)


async def _accept_vote(bot: Bot, vote: dict) -> None:
    """Кворум за оставление: убираем кнопки с главного сообщения,
    аудио и связанный текст остаются в чате."""
    items = _items(vote)
    lang = await db.user_lang(vote["chat_id"])
    note = t(lang, "grp_vote_accepted")
    await db.group_vote_finalize(vote["id"], "accepted")
    if not items:
        return
    main = items[0]
    content = main.get("content", "") or ""
    text = (content + "\n" + note) if content else note
    try:
        if main.get("kind") == "text":
            await bot.edit_message_text(
                text=text, chat_id=vote["chat_id"], message_id=main["message_id"],
                reply_markup=None,
            )
        else:
            await bot.edit_message_caption(
                chat_id=vote["chat_id"], message_id=main["message_id"],
                caption=text, reply_markup=None,
            )
    except Exception as exc:
        logger.warning("group vote accept render failed for %s: %s", vote["id"], exc)


async def _reject_vote(bot: Bot, vote: dict) -> None:
    """Кворум за удаление (или срок истёк): удаляем ВСЕ связанные сообщения —
    и песню, и текст."""
    await db.group_vote_finalize(vote["id"], "rejected")
    for item in _items(vote):
        try:
            await bot.delete_message(vote["chat_id"], item["message_id"])
        except Exception as exc:
            logger.warning("group vote delete failed for %s item %s: %s",
                           vote["id"], item.get("message_id"), exc)


def _schedule_finalize(bot: Bot, vote: dict) -> None:
    """Через 10 секунд тишины проверяем кворум."""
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
    """Раз в час: истёкшие голосования и страховка после перезапуска бота."""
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


async def start_audio_vote(bot: Bot, chat_id: int, audio_message_id: int, caption: str) -> int | None:
    """Создаёт групповое голосование для песни, которую бот только что
    отправил в чат (аudio сообщение уже существует). Вызывается из deliver_track
    при group_moderate=True."""
    settings = await db.get_group_settings(chat_id)
    payload = {"items": [{"kind": "audio", "message_id": audio_message_id, "content": caption}]}
    vote_id = await db.group_vote_create(
        chat_id, audio_message_id, "", payload,
        int(time.time()) + settings["vote_days"] * 86400,
    )
    vote = await db.group_vote_get(vote_id)
    if vote:
        await _render_vote(bot, vote)
    return vote_id


async def add_vote_text_item(vote_id: int | None, message_id: int, content: str) -> bool:
    """Связывает отдельное сообщение с текстом песни с открытым голосованием.
    Если голосование уже закрыто, возвращает False — вызывающий код не должен
    оставлять текст после удаления песни."""
    if not vote_id:
        return False
    vote = await db.group_vote_get(vote_id)
    if not vote or vote["status"] != "open":
        return False
    data = _payload(vote)
    items = data.setdefault("items", [])
    items.append({"kind": "text", "message_id": message_id, "content": content})
    await db.group_vote_update_payload(vote_id, data)
    return True


async def _moderate(message: Message, bot: Bot, kind: str, content: str) -> None:
    """Перезаливаем контент участника от лица бота с голосованием.

    Сначала copy_message с кнопками, потом удаление оригинала. Если копия
    не создана, оригинал не трогаем — песня или текст не должны пропасть.
    """
    chat = message.chat
    settings = await db.get_group_settings(chat.id)
    try:
        copied = await bot.copy_message(
            chat.id, chat.id, message.message_id,
            reply_markup=group_vote_kb(),
        )
    except Exception as exc:
        logger.warning("group copy_message failed: %s", exc)
        return
    try:
        await bot.delete_message(chat.id, message.message_id)
    except Exception as exc:
        logger.warning("group delete original failed: %s", exc)
    payload = {"items": [{"kind": kind, "message_id": copied.message_id, "content": content}]}
    vote_id = await db.group_vote_create(
        chat.id, copied.message_id, "", payload,
        int(time.time()) + settings["vote_days"] * 86400,
    )
    vote = await db.group_vote_get(vote_id)
    if vote:
        await _render_vote(bot, vote)


@router.message(F.chat.type.in_(GROUP_CHAT_TYPES) & (F.audio | F.voice))
async def group_media(message: Message, bot: Bot):
    """Аудио участника в включённом групповом режиме перезаливаем от лица
    бота с кнопками голосования и удаляем оригинал."""
    settings = await db.get_group_settings(message.chat.id)
    if not settings["enabled"]:
        return
    user = message.from_user
    if user and user.is_bot:
        return
    if user:
        await db.remember_group_member(message.chat.id, user.id)
    await _moderate(message, bot, "audio", message.caption or "")


def _is_song_text(message: Message) -> bool:
    """Отличаем текст песни от обычной болтовни: многострочный/длинный текст
    или ответ на сообщение бота и аудио."""
    text = (message.text or "").strip()
    if not text:
        return False
    if "\n" in text or len(text) > 100:
        return True
    reply = message.reply_to_message
    if not reply:
        return False
    if getattr(reply, "audio", None) or getattr(reply, "voice", None):
        return True
    return bool(reply.from_user and reply.from_user.is_bot)


async def handle_group_text(message: Message, bot: Bot) -> bool:
    """В включённом групповом режиме текст песни перезаливаем от лица бота
    с голосованием и удаляем оригинал. Обычная болтовня поиском не запускается."""
    chat = message.chat
    if chat.type not in GROUP_CHAT_TYPES:
        return False
    settings = await db.get_group_settings(chat.id)
    if not settings["enabled"]:
        return False
    user = message.from_user
    if user and user.is_bot:
        return True
    if user:
        await db.remember_group_member(chat.id, user.id)
    if _is_song_text(message):
        await _moderate(message, bot, "text", (message.text or "").strip())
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
    elif action == "status":
        known = len(await db.group_known_members(chat.id))
        members = settings["expected_members"] or f"авто ({known})"
        await message.answer(
            t(lang, "grp_status",
              state=t(lang, "grp_state_on" if settings["enabled"] else "grp_state_off"),
              quorum=t(lang, f"grp_quorum_{settings['quorum_mode']}"),
              days=settings["vote_days"],
              members=members)
        )
    else:
        await message.answer(t(lang, "grp_bad_args"))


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
    if fresh:
        await _render_vote(bot, fresh)
        _schedule_finalize(bot, fresh)
