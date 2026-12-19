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


async def _render_vote(bot: Bot, vote: dict) -> None:
    """Обновляем подпись и кнопки с живым счётом, исходный текст сохраняем."""
    settings = await db.get_group_settings(vote["chat_id"])
    yes, no = await db.group_vote_counts(vote["id"])
    total = await _total_members(vote["chat_id"])
    need = _needed_yes(settings["quorum_mode"], total)
    lang = await db.user_lang(vote["chat_id"])
    status = t(lang, "grp_vote_caption", yes=yes, no=no, need=need)
    original = _payload(vote).get("content", "") or ""
    text = (original + "\n" + status) if original else status
    if len(text) > 1024:
        text = text[:1020] + " …"
    try:
        if _payload(vote).get("kind") == "text":
            await bot.edit_message_text(
                text=text, chat_id=vote["chat_id"], message_id=vote["message_id"],
                reply_markup=group_vote_kb(yes, no),
            )
        else:
            await bot.edit_message_caption(
                chat_id=vote["chat_id"], message_id=vote["message_id"],
                caption=text, reply_markup=group_vote_kb(yes, no),
            )
    except Exception as exc:
        logger.warning("group vote render failed for %s: %s", vote["id"], exc)


async def _accept_vote(bot: Bot, vote: dict) -> None:
    """Кворум сошёлся — сообщение остаётся в чате без кнопок."""
    lang = await db.user_lang(vote["chat_id"])
    note = t(lang, "grp_vote_accepted")
    original = _payload(vote).get("content", "") or ""
    text = (original + "\n" + note) if original else note
    await db.group_vote_finalize(vote["id"], "accepted")
    try:
        if _payload(vote).get("kind") == "text":
            await bot.edit_message_text(
                text=text, chat_id=vote["chat_id"], message_id=vote["message_id"],
                reply_markup=None,
            )
        else:
            await bot.edit_message_caption(
                chat_id=vote["chat_id"], message_id=vote["message_id"],
                caption=text, reply_markup=None,
            )
    except Exception as exc:
        logger.warning("group vote accept render failed for %s: %s", vote["id"], exc)


async def _reject_vote(bot: Bot, vote: dict) -> None:
    """Кворума нет — удаляем сообщение из чата."""
    await db.group_vote_finalize(vote["id"], "rejected")
    try:
        await bot.delete_message(vote["chat_id"], vote["message_id"])
    except Exception as exc:
        logger.warning("group vote delete failed for %s: %s", vote["id"], exc)


def _schedule_finalize(bot: Bot, vote: dict) -> None:
    """Через 10 секунд тишины проверяем кворум: сошёлся — сообщение остаётся."""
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
    """Раз в час: истёкшие голосования (остаётся при кворуме, иначе удаляется)
    и страховка после перезапуска бота."""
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


async def _moderate(message: Message, bot: Bot, kind: str, content: str) -> None:
    """Копируем сообщение пользователя ОТ СЕБЯ с кнопками голосования,
    оригинал пользователя удаляем. Бот не может вешать клавиатуру на чужое
    сообщение, поэтому делаем копию — она уже принадлежит боту."""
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
    vote_id = await db.group_vote_create(
        chat.id, copied.message_id, "",
        json.dumps({"kind": kind, "content": content}, ensure_ascii=False),
        int(time.time()) + settings["vote_days"] * 86400,
    )
    vote = await db.group_vote_get(vote_id)
    if vote:
        await _render_vote(bot, vote)


@router.message(F.chat.type.in_(GROUP_CHAT_TYPES) & (F.audio | F.voice))
async def group_media(message: Message, bot: Bot):
    """Кинутое в группу аудио/голосовое — кандидат на голосование."""
    settings = await db.get_group_settings(message.chat.id)
    if not settings["enabled"]:
        return
    user = message.from_user
    if user and not user.is_bot:
        await db.remember_group_member(message.chat.id, user.id)
    await _moderate(message, bot, "audio", message.caption or "")


async def handle_group_text(message: Message, bot: Bot) -> bool:
    """Вызывается из общего text-handler. В включённом групповом режиме бот
    не ищет музыку по болтовне: предложение текстом — только ответом
    на сообщение бота. Возвращает True, если update обработан группой."""
    chat = message.chat
    if chat.type not in GROUP_CHAT_TYPES:
        return False
    settings = await db.get_group_settings(chat.id)
    if not settings["enabled"]:
        return False
    user = message.from_user
    if user and not user.is_bot:
        await db.remember_group_member(chat.id, user.id)
    reply = message.reply_to_message
    is_reply_to_bot = bool(reply and reply.from_user and reply.from_user.is_bot)
    if not is_reply_to_bot:
        return True
    text = (message.text or "").strip()
    if text:
        await _moderate(message, bot, "text", text)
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
