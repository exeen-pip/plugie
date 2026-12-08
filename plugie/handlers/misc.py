import html
import random

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from plugie import config
from plugie.formatting import track_list_line
from plugie.keyboards import back_to_menu_kb, results_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer
from plugie.services.http import OfflineError

router = Router(name="misc")

FREE_GUIDE = (
    "<b>🆓 Как держать Plugie бесплатным 24/7</b>\n\n"
    "Бот — обычный Python-скрипт, ему не нужен мощный сервер. Проверенные "
    "<b>полностью бесплатные</b> варианты:\n\n"
    "<b>Вариант 1 · PythonAnywhere (самый простой)</b>\n"
    "◆ Зарегистрируйся на pythonanywhere.com (бесплатный аккаунт)\n"
    "◆ Files → загрузи файлы проекта, открой Bash-консоль\n"
    "◆ <code>pip3 install --user -r requirements.txt</code>\n"
    "◆ Создай always-on задачу: <code>python3 bot.py</code>\n"
    "◆ На бесплатном тарифе задачу иногда надо перезапускать вручную раз в "
    "несколько недель — если задан ADMIN_ID, бот сам пришлёт напоминание в понедельник.\n\n"
    "<b>Вариант 2 · UptimeRobot + просыпающийся хостинг</b>\n"
    "◆ Бесплатный монитор на uptimerobot.com пингует health-URL бота каждые 5 минут\n"
    "◆ Хостинг (например, Render/Koyeb free) не засыпает, пока идут запросы\n"
    "◆ Регистрация бесплатна: «Add monitor» → HTTP → вставь адрес\n\n"
    "<b>Вариант 3 · Oracle Cloud Free Tier</b>\n"
    "◆ Вечная бесплатная VPS (ARM, 4 ГБ RAM)\n"
    "◆ Запусти <code>python bot.py</code> в screen/tmux или как systemd-сервис\n"
    "◆ Никаких еженедельных действий не требуется\n\n"
    "<i>Раз в неделю планировщик пришлёт напоминание (если задан ADMIN_ID в .env), "
    "куда именно нажать, чтобы бот оставался активным.</i>"
)

ABOUT_TEXT = (
    "<b>◆ Plugie ◆</b> — бесплатный музыкальный бот\n\n"
    "<b>Фишки, о которых легко забыть:</b>\n"
    "◆ <code>@plugie запрос</code> прямо в любом чате — не выходя из переписки\n"
    "◆ Текст песни — разворачиваемая цитата: читается даже без интернета\n"
    "◆ Обложки и тексты кэшируются заранее — открываются мгновенно\n"
    "◆ «Скачать весь альбом» — альбом файлами по очереди, с прогрессом\n"
    "◆ Свои плейлисты + скачивание плейлиста целиком\n"
    "◆ История и избранное работают даже без сети\n"
    "◆ Поиск по фрагменту текста, жанру, году, популярности, инструменту\n"
    "◆ Префиксы в inline-режиме: <code>artist: album: genre: year: top: text:</code>\n"
    "◆ Кнопка «↗ Поделиться» отправит поиск другу в любой чат\n\n"
    "<b>Команды:</b> /start · /help · /free · /chart · /random · /about"
)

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
    await message.answer(FREE_GUIDE)


@router.message(F.text.startswith("/about"))
async def cmd_about(message: Message):
    await message.answer(ABOUT_TEXT, reply_markup=back_to_menu_kb())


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
    try:
        chart = await deezer.top(limit=50)
    except OfflineError:
        await message.answer("⌁ Сеть недоступна — случайный трек требует интернета.")
        return
    if not chart:
        await message.answer("∅ Чарты пусты, попробуй позже.")
        return
    track = random.choice(chart)
    await send_track_preview(message, track)


async def send_track_preview(message: Message, track: Track) -> None:
    from plugie.formatting import track_card
    from plugie.keyboards import track_kb
    from plugie import db

    key = cch.remember_track(track)
    cached = await db.get_lyrics(track.artist, track.title)
    text = track_card(track, lyrics=cached, note="◆ Открой кнопки ниже: скачать, текст, обложка.")
    await message.answer(
        text, reply_markup=track_kb(track, fav=await db.is_favorite(message.from_user.id, key))
    )


async def send_chart_menu(target: Message) -> None:
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"chart:{gid}")]
        for _key, (label, gid) in CHART_GENRES.items()
    ]
    rows.append([InlineKeyboardButton(text="‹ Ещё функции", callback_data="menu:misc")])
    try:
        await target.edit_text(
            "<b>▲ Чарты по жанрам</b>\n\nТоп популярных треков прямо сейчас.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
    except Exception:
        await target.answer(
            "<b>▲ Чарты по жанрам</b>\n\nТоп популярных треков прямо сейчас.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("chart:"))
async def cb_chart(call: CallbackQuery):
    gid = int(call.data.split(":")[1])
    label = next((l for l, g in CHART_GENRES.values() if g == gid), "Чарт")
    try:
        tracks = await deezer.top(limit=25, genre_id=gid)
    except OfflineError:
        await call.answer("⌁ Сеть недоступна", show_alert=True)
        return
    if not tracks:
        await call.answer("∅ Пусто", show_alert=True)
        return
    keys = [cch.remember_track(t) for t in tracks]
    qh = cch.query_hash(f"chart:{gid}")
    cch.last_results[call.message.chat.id] = (qh, keys, 0)
    lines = [f"<b>▲ {html.escape(label)}</b>", "", "<i>Нажми на трек, чтобы открыть.</i>", ""]
    for i, key in enumerate(keys[: config.RESULTS_PER_PAGE], start=1):
        t = cch.get_track(key)
        if t:
            lines.append(track_list_line(i, t))
    try:
        await call.message.edit_text("\n".join(lines), reply_markup=results_kb(qh, keys, 0))
    except Exception:
        await call.message.answer("\n".join(lines), reply_markup=results_kb(qh, keys, 0))
    await call.answer()


@router.callback_query(F.data == "misc:free")
async def cb_free(call: CallbackQuery):
    await call.message.edit_text(FREE_GUIDE, reply_markup=back_to_menu_kb())
    await call.answer()


@router.callback_query(F.data == "misc:about")
async def cb_about(call: CallbackQuery):
    await call.message.edit_text(ABOUT_TEXT, reply_markup=back_to_menu_kb())
    await call.answer()
