# -*- coding: utf-8 -*-
"""Все тексты бота. RU — основной, EN — полный перевод."""

TEXTS = {
    "ru": {
        "welcome": (
            "◆ <b>Plugie</b>\n"
            "Напиши название песни — пришлю файл с текстом. "
            "Кинь ссылку — скачаю весь плейлист."
        ),
        "btn_search": "🔍 Поиск музыки",
        "btn_fav": "♥ Избранное",
        "btn_hist": "🕘 История",
        "btn_random": "🎲 Случайный трек",
        "btn_more": "✦ Ещё функции",
        "btn_settings": "⚙ Настройки",
        "search_title": "🔍 Что ищем?",
        "btn_m_title": "♪ По названию",
        "btn_m_lyrics": "✎ По тексту песни",
        "btn_m_artist": "🎤 По автору",
        "btn_m_album": "💿 По альбому",
        "btn_m_genre": "◇ По жанру",
        "btn_m_year": "⌛ По дате (году)",
        "btn_m_top": "▲ По популярности",
        "btn_m_instrument": "♪— По инструменту",
        "btn_m_link": "🔗 По ссылке",
        "btn_back": "‹ В главное меню",
        "btn_playlists": "▤ Мои плейлисты",
        "btn_charts": "▲ Чарты по жанрам",
        "btn_free": "🆓 Бесплатный хостинг",
        "btn_about": "❓ Как пользоваться",
        "misc_title": "✦ Ещё функции",
        "mode_title": "♪ Поиск по названию",
        "mode_lyrics": "✎ Поиск по тексту",
        "mode_artist": "🎤 Поиск по автору",
        "mode_album": "💿 Поиск по альбому",
        "mode_genre": "◇ Поиск по жанру",
        "mode_year": "⌛ Поиск по дате",
        "mode_top": "▲ Поиск по популярности",
        "mode_instrument": "♪— Поиск по инструменту",
        "mode_link": "🔗 По ссылке",
        "prompt_title": "Напиши название песни.",
        "prompt_lyrics": "Пришли 1–2 запоминающиеся строки текста — так ищется точнее.",
        "prompt_artist": "Напиши имя исполнителя.",
        "prompt_album": "Напиши название альбома.",
        "prompt_genre": "Напиши жанр (рок, поп…).",
        "prompt_year": "Напиши год: 2019 или 2015-2020.",
        "prompt_top": "Напиши исполнителя или жанр для топа.",
        "prompt_instrument": "Напиши инструмент: гитара, пианино…",
        "prompt_link": "Пришли ссылку на трек или плейлист.",
        "preparing": "⌁ Готовлю: {label}",
        "sent_ok": "✓ Отправлено: <b>{label}</b>",
        "inline_note": "⬇ Кнопка «Скачать» — пришлю песню в личные сообщения бота.",
        "not_found": "∅ Ничего не нашлось.\nПопробуй изменить запрос или способ поиска.",
        "mention_hint": "Напиши, какую песню найти: <code>@plugie название песни</code>",
        "offline_text": (
            "⌁ <b>Нет доступа к сети.</b>\n\n"
            "Но у Plugie всё ещё есть:\n"
            "◇ ♥ Избранное и 🕘 История — из памяти бота\n"
            "◇ Тексты песен, ранее открывавшиеся — в кэше\n"
            "◇ Скачанные треки — мгновенно\n\n"
            "Попробуй снова, когда интернет вернётся."
        ),
        "settings_title": "⚙ <b>Настройки</b>",
        "settings_body": "Версия бота: <b>v{version}</b>",
        "set_how": "❓ Как работает",
        "set_author": "◆ Автор",
        "set_features": "✦ Возможности",
        "set_lang": "🌐 Язык: {lang}",
        "set_back": "‹ Меню",
        "author_text": (
            "<b>◆ Plugie</b> · фан-проект, собран <b>Vibe</b>\n\n"
            "Код и обновления: github.com/exeen-pip/plugie\n\n"
            "Некоммерческий фан-проект. Права на музыку принадлежат правообладателям.\n"
            "Источники: iTunes, Deezer, LRCLIB, yt-dlp."
        ),
        "lang_done": "✓ Язык интерфейса: {lang}",
        "how_text": (
            "<b>❓ Как работает Plugie</b>\n\n"
            "◇ Напиши <b>название песни</b> — список, нажми номер — файл с текстом\n"
            "◇ Кинь <b>ссылку</b> (YouTube, Spotify, VK, TikTok…) — скачаю трек или весь плейлист\n"
            "◇ Пиши <b>фразами</b>: «рандом», «чарты», «избранное», «история», «плейлисты»\n"
            "◇ После скачивания: «<b>в плейлист имя</b>» или «<b>в избранное</b>» — добавит последний трек\n"
            "◇ Напиши в чате <code>@plugie запрос</code> — песня придёт СЮДА, в этот чат\n"
            "◇ В своей группе: <code>/musicgroup on</code> — бот удаляет сообщения участников.\n"
            "  Для песни напиши <code>@plugie название</code>: отправлю песню и текст с голосованием ✓/✗\n\n"
            "<i>Полный список фраз: /commands</i>"
        ),
        "commands_text": (
            "<b>⌨ Просто пиши боту фразами — он сам поймёт:</b>\n\n"
            "<blockquote>«название песни» — найти и скачать\n"
            "«рандом» — случайный трек\n"
            "«чарты» / «топ» — чарты по жанрам\n"
            "«избранное» — открыть избранное\n"
            "«история» — что слушал\n"
            "«плейлисты» — мои плейлисты\n"
            "«в плейлист имя» — добавить последний трек в плейлист\n"
            "«в избранное» — добавить последний трек в избранное\n"
            "«текст: фрагмент песни» — поиск по тексту\n"
            "«жанр: рок», «2019», «автор: Кино» — точный поиск\n"
            "«ссылка …» или просто ссылка — скачать трек/плейлист</blockquote>\n\n"
            "<b>Слэш-команды:</b> /start · /help · /commands · /settings · /random · /playlists · /chart · /free · /about"
        ),
        "about_text": (
            "<b>◆ Plugie</b> — бесплатный музыкальный бот\n\n"
            "<b>Возможности:</b>\n"
            "◇ Поиск: название, текст, автор, альбом, жанр, год, популярность, инструмент\n"
            "◇ Скачивание треков, альбомов и плейлистов целиком (с прогрессом)\n"
            "◇ Ссылки: YouTube, Spotify, Apple Music, Яндекс Музыка, VK, SoundCloud, TikTok…\n"
            "◇ Текст песни — прямо в сообщении, читается без интернета\n"
            "◇ <code>@plugie запрос</code> в любом чате — песня улетает собеседнику\n"
            "◇ Свои плейлисты, избранное, история\n"
            "◇ Язык интерфейса RU/EN — в /settings\n\n"
            "<b>Команды:</b> /start · /help · /commands · /settings · /random · /playlists · /chart · /free"
        ),
        "free_text": (
            "<b>🆓 Как держать Plugie бесплатным 24/7</b>\n\n"
            "<b>Вариант 1 · PythonAnywhere (самый простой)</b>\n"
            "◇ Зарегистрируйся на pythonanywhere.com (бесплатный аккаунт)\n"
            "◇ Files → загрузи файлы проекта, открой Bash-консоль\n"
            "◇ <code>pip3 install --user -r requirements.txt</code>\n"
            "◇ Создай always-on задачу: <code>python3 bot.py</code>\n"
            "◇ На бесплатном тарифе задачу иногда надо перезапускать вручную раз в несколько недель "
            "— если задан ADMIN_ID, бот сам пришлёт напоминание в понедельник.\n\n"
            "<b>Вариант 2 · UptimeRobot + просыпающийся хостинг</b>\n"
            "◇ Бесплатный монитор на uptimerobot.com пингует health-URL бота каждые 5 минут\n"
            "◇ Хостинг (например, Render/Koyeb free) не засыпает, пока идут запросы\n\n"
            "<b>Вариант 3 · Oracle Cloud Free Tier</b>\n"
            "◇ Вечная бесплатная VPS (ARM, 4 ГБ RAM)\n"
            "◇ Запусти <code>python bot.py</code> в screen/tmux или как systemd-сервис\n"
            "◇ Никаких еженедельных действий не требуется\n\n"
            "<i>Раз в неделю планировщик пришлёт напоминание (если задан ADMIN_ID в .env), "
            "куда именно нажать, чтобы бот оставался активным.</i>"
        ),
        "intent_open": "⌁ Понял: <b>{kw}</b>",
        "open_btn": "Открыть",
        "link_looking": "⌁ Смотрю ссылку…",
        "link_found": "◇ {service}: нашёл {count} треков — качаю…",
        "link_progress": "⌁ Скачиваю по ссылке · скачано {count}",
        "link_fail": "⚠ Не удалось скачать: {err}\n\n<i>Spotify/Apple/Яндекс качаю по названию треков; аудио — с YouTube, SoundCloud, VK, Bandcamp, TikTok и подобных.</i>",
        "need_track_first": "∅ Сначала скачай трек — потом добавлю его.",
        "pl_pick_name": "▤ В какой плейлист добавить?",
        "pl_added": "✓ Добавлено в «{name}»",
        "pl_created_added": "✓ Плейлист «{name}» создан, трек добавлен",
        "fav_added": "♥ Добавлено в избранное",
        "album_note": "Выбери альбом — откроется список треков и кнопка скачивания всего альбома.",
        "album_tracks_hint": "Нажми на трек — пришлю файл. Или скачай весь альбом.",
        "lyrics_found_note": "✎ Найдено по фрагменту текста. Открой трек — текст уже внутри сообщения.",
        "charts_title": "<b>▲ Чарты по жанрам</b>\n\nТоп популярных треков прямо сейчас.",
        "no_network": "⌁ Сеть недоступна — эта функция требует интернета.",
        "empty_charts": "∅ Чарты пусты, попробуй позже.",
        "grp_admin_only": "⛔ Эту команду могут использовать только админы группы.",
        "grp_status": (
            "⚙ <b>Групповой режим</b>\n"
            "Режим: {state}\n"
            "Кворум: {quorum}\n"
            "Срок голосования: {days} дн.\n"
            "Участников для кворума: {members}"
        ),
        "grp_state_on": "включён",
        "grp_state_off": "выключен",
        "grp_enabled": "✅ Групповой режим включён. Пиши название песни в чате — начнётся голосование.",
        "grp_disabled": "✅ Групповой режим выключен.",
        "grp_quorum_set": "✓ Кворум: {mode}",
        "grp_days_set": "✓ Срок голосования: {n} дн.",
        "grp_members_set": "✓ Участников для кворума: {n} (0 — определять автоматически)",
        "grp_mode_set": "✓ Предложения: {mode}",
        "grp_bad_args": "⌁ Не понял аргументы. Например: /musicgroup on · quorum democracy · days 7 · members 12 · list",
        "grp_playlist_empty": "∅ Групповой плейлист пока пуст.",
        "grp_playlist_list": "▤ <b>Групповой плейлист</b> ({n}):\n{items}",
        "grp_pick": "🎵 Вариантов: {n}. Выбери номер — песня уйдёт на групповое голосование.",
        "grp_preparing": "⌁ Готовлю песню к голосованию: <b>{label}</b>",
        "grp_already": "▤ «{label}» уже есть в групповом плейлисте.",
        "grp_vote_caption": "⏳ <b>Голосование группы</b>: ✓ {yes} · ✗ {no} · нужно ✓ {need}",
        "grp_vote_recorded_yes": "✓ Твой голос учтён: ЗА",
        "grp_vote_recorded_no": "✓ Твой голос учтён: ПРОТИВ",
        "grp_vote_closed": "⌁ Голосование уже завершено.",
        "grp_vote_accepted": "✓ Оставлено в чате",
        "grp_vote_already": "✓ Уже был в групповом плейлисте",
        "grp_curator_notice": "👑 В этом чате песни предлагает только админ.",
        "grp_mode_friendly": "🤝 дружеский",
        "grp_mode_cleaner": "🧹 уборщик",
        "grp_mode_curator": "👑 кураторский",
        "grp_quorum_absolute": "⚜️ абсолютный",
        "grp_quorum_democracy": "🗳 демократия",
    },
    "en": {
        "welcome": (
            "◆ <b>Plugie</b>\n"
            "Type a song title — I'll send the file with lyrics. "
            "Drop a link — I'll grab the whole playlist."
        ),
        "btn_search": "🔍 Search music",
        "btn_fav": "♥ Favorites",
        "btn_hist": "🕘 History",
        "btn_random": "🎲 Random track",
        "btn_more": "✦ More features",
        "btn_settings": "⚙ Settings",
        "search_title": "🔍 What are we looking for?",
        "btn_m_title": "♪ By title",
        "btn_m_lyrics": "✎ By lyrics",
        "btn_m_artist": "🎤 By artist",
        "btn_m_album": "💿 By album",
        "btn_m_genre": "◇ By genre",
        "btn_m_year": "⌛ By year",
        "btn_m_top": "▲ By popularity",
        "btn_m_instrument": "♪— By instrument",
        "btn_m_link": "🔗 By link",
        "btn_back": "‹ Main menu",
        "btn_playlists": "▤ My playlists",
        "btn_charts": "▲ Charts",
        "btn_free": "🆓 Free hosting",
        "btn_about": "❓ How to use",
        "misc_title": "✦ More features",
        "mode_title": "♪ Search by title",
        "mode_lyrics": "✎ Search by lyrics",
        "mode_artist": "🎤 Search by artist",
        "mode_album": "💿 Search by album",
        "mode_genre": "◇ Search by genre",
        "mode_year": "⌛ Search by year",
        "mode_top": "▲ Search by popularity",
        "mode_instrument": "♪— Search by instrument",
        "mode_link": "🔗 Search by link",
        "prompt_title": "Type the song title.",
        "prompt_lyrics": "Send 1–2 memorable lyric lines — that searches more accurately.",
        "prompt_artist": "Type the artist name.",
        "prompt_album": "Type the album title.",
        "prompt_genre": "Type a genre (rock, pop…).",
        "prompt_year": "Type a year: 2019 or 2015-2020.",
        "prompt_top": "Type an artist or genre for the top chart.",
        "prompt_instrument": "Type an instrument: guitar, piano…",
        "prompt_link": "Send a link to a track or playlist.",
        "preparing": "⌁ Preparing: {label}",
        "sent_ok": "✓ Sent: <b>{label}</b>",
        "inline_note": "⬇ The «Download» button sends the track to your bot private chat.",
        "not_found": "∅ Nothing found.\nTry a different query or search mode.",
        "mention_hint": "Type what song to find: <code>@plugie song name</code>",
        "offline_text": (
            "⌁ <b>No network access.</b>\n\n"
            "Plugie still has:\n"
            "◇ ♥ Favorites and 🕘 History — from bot memory\n"
            "◇ Lyrics opened before — cached\n"
            "◇ Downloaded tracks — instant\n\n"
            "Try again when the internet is back."
        ),
        "settings_title": "⚙ <b>Settings</b>",
        "settings_body": "Bot version: <b>v{version}</b>",
        "set_how": "❓ How it works",
        "set_author": "◆ Author",
        "set_features": "✦ Features",
        "set_lang": "🌐 Language: {lang}",
        "set_back": "‹ Menu",
        "author_text": (
            "<b>◆ Plugie</b> · fan project, built with <b>Vibe</b>\n\n"
            "Code & updates: github.com/exeen-pip/plugie\n\n"
            "Non-commercial fan project. Music rights belong to their owners.\n"
            "Sources: iTunes, Deezer, LRCLIB, yt-dlp."
        ),
        "lang_done": "✓ Interface language: {lang}",
        "how_text": (
            "<b>❓ How Plugie works</b>\n\n"
            "◇ Type a <b>song title</b> — get a list, tap a number — file with lyrics\n"
            "◇ Drop a <b>link</b> (YouTube, Spotify, VK, TikTok…) — I'll grab the track or whole playlist\n"
            "◇ Talk <b>naturally</b>: \"random\", \"charts\", \"favorites\", \"history\", \"playlists\"\n"
            "◇ After a download: \"<b>to playlist name</b>\" or \"<b>to favorites</b>\" adds the last track\n"
            "◇ Type <code>@plugie query</code> in a chat — the song arrives HERE, in that chat\n"
            "◇ In your group: <code>/musicgroup on</code> — the bot deletes participants' messages.\n"
            "  To request a song, write <code>@plugie title</code>: I send audio + lyrics with a ✓/✗ vote\n\n"
            "<i>Full phrase list: /commands</i>"
        ),
        "commands_text": (
            "<b>⌨ Just type natural phrases — I'll understand:</b>\n\n"
            "<blockquote>\"song title\" — find and download\n"
            "\"random\" — random track\n"
            "\"charts\" / \"top\" — charts by genre\n"
            "\"favorites\" — open favorites\n"
            "\"history\" — what you played\n"
            "\"playlists\" — my playlists\n"
            "\"to playlist NAME\" — add last track to a playlist\n"
            "\"to favorites\" — add last track to favorites\n"
            "\"text: lyrics fragment\" — search by lyrics\n"
            "\"genre: rock\", \"2019\", \"artist: Kino\" — precise search\n"
            "a link — download track/playlist</blockquote>\n\n"
            "<b>Slash commands:</b> /start · /help · /commands · /settings · /random · /playlists · /chart · /free · /about"
        ),
        "about_text": (
            "<b>◆ Plugie</b> — free music bot\n\n"
            "<b>Features:</b>\n"
            "◇ Search: title, lyrics, artist, album, genre, year, popularity, instrument\n"
            "◇ Downloading tracks, albums and full playlists (with progress)\n"
            "◇ Links: YouTube, Spotify, Apple Music, Yandex Music, VK, SoundCloud, TikTok…\n"
            "◇ Lyrics right in the message — readable offline\n"
            "◇ <code>@plugie query</code> in any chat — the song flies to your friend\n"
            "◇ Your playlists, favorites, history\n"
            "◇ Interface language RU/EN — in /settings\n\n"
            "<b>Commands:</b> /start · /help · /commands · /settings · /random · /playlists · /chart · /free"
        ),
        "free_text": (
            "<b>🆓 Keeping Plugie free 24/7</b>\n\n"
            "<b>Option 1 · PythonAnywhere (easiest)</b>\n"
            "◇ Sign up at pythonanywhere.com (free account)\n"
            "◇ Files → upload the project, open the Bash console\n"
            "◇ <code>pip3 install --user -r requirements.txt</code>\n"
            "◇ Create an always-on task: <code>python3 bot.py</code>\n"
            "◇ On the free tier you sometimes need to restart the task manually every few weeks "
            "— if ADMIN_ID is set, the bot will remind you on Mondays.\n\n"
            "<b>Option 2 · UptimeRobot + sleeping hosting</b>\n"
            "◇ A free monitor at uptimerobot.com pings the bot's health URL every 5 minutes\n"
            "◇ Hosting (e.g. Render/Koyeb free) stays awake while requests come in\n\n"
            "<b>Option 3 · Oracle Cloud Free Tier</b>\n"
            "◇ Forever-free VPS (ARM, 4 GB RAM)\n"
            "◇ Run <code>python bot.py</code> in screen/tmux or as a systemd service\n"
            "◇ No weekly actions required\n\n"
            "<i>Once a week the scheduler sends a reminder (if ADMIN_ID is set in .env) "
            "with exact steps to keep the bot active.</i>"
        ),
        "intent_open": "⌁ Got it: <b>{kw}</b>",
        "open_btn": "Open",
        "link_looking": "⌁ Looking at the link…",
        "link_found": "◇ {service}: found {count} tracks — downloading…",
        "link_progress": "⌁ Downloading by link · {count} done",
        "link_fail": "⚠ Couldn't download: {err}\n\n<i>Spotify/Apple/Yandex are downloaded by track titles; audio comes from YouTube, SoundCloud, VK, Bandcamp, TikTok and similar.</i>",
        "need_track_first": "∅ Download a track first — then I'll add it.",
        "pl_pick_name": "▤ Which playlist to add to?",
        "pl_added": "✓ Added to «{name}»",
        "pl_created_added": "✓ Playlist «{name}» created, track added",
        "fav_added": "♥ Added to favorites",
        "album_note": "Pick an album — you'll get the track list and a download-whole-album button.",
        "album_tracks_hint": "Tap a track — I'll send the file. Or download the whole album.",
        "lyrics_found_note": "✎ Found by lyrics fragment. Open a track — the lyrics are inside.",
        "charts_title": "<b>▲ Charts by genre</b>\n\nTop popular tracks right now.",
        "no_network": "⌁ Network unavailable — this feature needs internet.",
        "empty_charts": "∅ Charts are empty, try later.",
        "grp_admin_only": "⛔ Only group admins can use this command.",
        "grp_status": (
            "⚙ <b>Group mode</b>\n"
            "Mode: {state}\n"
            "Quorum: {quorum}\n"
            "Vote term: {days} days\n"
            "Members counted for quorum: {members}"
        ),
        "grp_state_on": "on",
        "grp_state_off": "off",
        "grp_enabled": "✅ Group mode enabled. Type a song title in the chat — a group vote starts.",
        "grp_disabled": "✅ Group mode disabled.",
        "grp_quorum_set": "✓ Quorum: {mode}",
        "grp_days_set": "✓ Vote term: {n} days",
        "grp_members_set": "✓ Members counted for quorum: {n} (0 — detect automatically)",
        "grp_mode_set": "✓ Suggestions: {mode}",
        "grp_bad_args": "⌁ Didn't get the arguments. Examples: /musicgroup on · quorum democracy · days 7 · members 12 · list",
        "grp_playlist_empty": "∅ The group playlist is empty for now.",
        "grp_playlist_list": "▤ <b>Group playlist</b> ({n}):\n{items}",
        "grp_pick": "🎵 Found: {n}. Pick a number — the track goes to a group vote.",
        "grp_preparing": "⌁ Preparing the track for a group vote: <b>{label}</b>",
        "grp_already": "▤ «{label}» is already in the group playlist.",
        "grp_vote_caption": "⏳ <b>Group vote</b>: ✓ {yes} · ✗ {no} · needs ✓ {need}",
        "grp_vote_recorded_yes": "✓ Your vote: YES",
        "grp_vote_recorded_no": "✓ Your vote: NO",
        "grp_vote_closed": "⌁ The vote is already over.",
        "grp_vote_accepted": "✓ Kept in chat",
        "grp_vote_already": "✓ Already was in the group playlist",
        "grp_curator_notice": "👑 Only admins suggest songs in this chat.",
        "grp_mode_friendly": "🤝 friendly",
        "grp_mode_cleaner": "🧹 cleaner",
        "grp_mode_curator": "👑 curator",
        "grp_quorum_absolute": "⚜️ absolute",
        "grp_quorum_democracy": "🗳 democracy",
    },
}


def t(lng: str, key: str, **kwargs) -> str:
    text = TEXTS.get(lng, TEXTS["ru"]).get(key) or TEXTS["ru"].get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
