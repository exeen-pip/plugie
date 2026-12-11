import html
import random

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from plugie import config, db
from plugie.formatting import track_list_line
from plugie.i18n import t
from plugie.keyboards import back_to_menu_kb, results_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer
from plugie.services.http import OfflineError

router = Router(name="misc")

CHART_GENRES = {
    "rock": ("Рок", 152),
    "pop": ("Поп", 132),
    "rap": ("Рэп", 116),
    "electro": ("Электро", 106),
    "jazz": ("Джаз", 129),
    "all": ("Все жанры", 0),
}


@router.message(F.text.startswith("/free"))
async def cmd_free(message: Message):
    lang = await db.user_lang(message.from_user.id)
    await message.answer(t(lang, "free_text"))


@router.message(F.text.startswith("/about"))
async def cmd_about(message: Message):
    lang = await db.user_lang(message.from_user.id)
    await message.answer(t(lang, "about_text"), reply_markup=back_to_menu_kb())


@router.message(F.text.startswith("/chart"))
async def cmd_chart(message: Message):
    await send_chart_menu(message)


@router.message(F.text.startswith("/random"))
async def cmd_random(message: Message):
    await send_random(message)


@router.callback_query(F.data == "misc:charts")
async def cb_charts(call: CallbackQuery):
    await send_chart_menu(call.message)
    await call.answer()


@router.callback_query(F.data == "misc:random")
async def cb_random(call: CallbackQuery):
    await call.answer()
    await send_random(call.message)


async def send_random(message: Message) -> None:
    lang = await db.user_lang(message.from_user.id)
    try:
        # Половина шансов — общий чарт, половина — случайный жанр: больше разнообразия
        import random as _rnd

        if _rnd.random() < 0.5:
            gid = _rnd.choice(list(CHART_GENRES.values()))[1]
            chart = await deezer.top(limit=100, genre_id=gid)
        else:
            chart = await deezer.top(limit=100)
    except OfflineError:
        await message.answer(t(lang, "no_network"))
        return
    if not chart:
        await message.answer(t(lang, "empty_charts"))
        return
    # Не повторяем то, что недавно слушал
    try:
        recent = {item.get("key") for item in await db.list_history(message.from_user.id, 25)}
    except Exception:
        recent = set()
    pool = [tr for tr in chart if tr.key not in recent] or chart
    track = random.choice(pool)
    await send_track_preview(message, track)


async def send_track_preview(message: Message, track: Track) -> None:
    from plugie.handlers.track import deliver_track

    cch.remember_track(track)
    await deliver_track(message.bot, message.chat.id, message.from_user.id, track)


async def send_chart_menu(target: Message) -> None:
    lang = await db.user_lang(target.from_user.id) if target.from_user else "ru"
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"chart:{gid}")]
        for _key, (label, gid) in CHART_GENRES.items()
    ]
    rows.append([InlineKeyboardButton(text="‹ Ещё функции", callback_data="menu:misc")])
    try:
        await target.edit_text(
            t(lang, "charts_title"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
    except Exception:
        await target.answer(
            t(lang, "charts_title"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("chart:"))
async def cb_chart(call: CallbackQuery):
    gid = int(call.data.split(":")[1])
    label = next((l for l, g in CHART_GENRES.values() if g == gid), "Чарт")
    try:
        tracks = await deezer.top(limit=25, genre_id=gid)
    except OfflineError:
        lang = await db.user_lang(call.from_user.id)
        await call.answer(t(lang, "no_network"), show_alert=True)
        return
    if not tracks:
        await call.answer("∅", show_alert=True)
        return
    keys = [cch.remember_track(x) for x in tracks]
    qh = cch.query_hash(f"chart:{gid}")
    cch.last_results[call.message.chat.id] = (qh, keys, 0, "top")
    lines = [f"<b>▲ {html.escape(label)}</b>", ""]
    for i, key in enumerate(keys[: config.RESULTS_PER_PAGE], start=1):
        item = cch.get_track(key)
        if item:
            lines.append(track_list_line(i, item))
    try:
        await call.message.edit_text("\n".join(lines), reply_markup=results_kb(qh, keys, 0, "top"))
    except Exception:
        await call.message.answer("\n".join(lines), reply_markup=results_kb(qh, keys, 0, "top"))
    await call.answer()


@router.callback_query(F.data == "misc:free")
async def cb_free(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    await call.message.edit_text(t(lang, "free_text"), reply_markup=back_to_menu_kb())
    await call.answer()


@router.callback_query(F.data == "misc:about")
async def cb_about(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    await call.message.edit_text(t(lang, "about_text"), reply_markup=back_to_menu_kb())
    await call.answer()
