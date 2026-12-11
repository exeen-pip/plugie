import html

from plugie.models import Track

BAR = "▰▱"


def esc(value: str) -> str:
    return html.escape(value or "")


def fmt_duration(seconds: int) -> str:
    seconds = int(seconds or 0)
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"


def rank_bar(rank: int) -> str:
    filled = max(0, min(5, round((rank or 0) / 200000)))
    return BAR[0] * filled + BAR[1] * (5 - filled)


def track_card(track: Track, lyrics: str | None = None, note: str | None = None) -> str:
    lines = [f"<b>♪ {esc(track.title)}</b>", f"<b>◆</b> {esc(track.artist)}"]
    if track.album:
        lines.append(f"◈ Альбом: {esc(track.album)}")
    meta = []
    if track.year:
        meta.append(track.year)
    if track.genre:
        meta.append(esc(track.genre))
    if track.duration:
        meta.append(fmt_duration(track.duration))
    if track.rank:
        meta.append(f"{esc(rank_bar(track.rank))} {track.rank}")
    if meta:
        lines.append("◈ " + " · ".join(meta))
    if lyrics:
        cut = lyrics if len(lyrics) <= 3500 else lyrics[:3500] + " …"
        lines.append("")
        lines.append(f"<blockquote expandable>{esc(cut)}</blockquote>")
    if note:
        lines.append("")
        lines.append(esc(note))
    return "\n".join(lines)


def track_list_line(index: int, track: Track, mode: str = "title") -> str:
    """Строка списка в стиле референса: «2:49 artist - title»."""
    dur = fmt_duration(track.duration) + " " if track.duration else ""
    extra = []
    if mode == "year" and track.year:
        extra.append(track.year)
    if mode == "top" and track.rank:
        extra.append(rank_bar(track.rank))
    tail = (" · " + " ".join(extra)) if extra else ""
    return f"{dur}{esc(track.artist)} - {esc(track.title)}{tail}"


def offline_note() -> str:
    return "⌁ <i>Сеть недоступна — показаны данные из кэша. Полный режим вернётся вместе с интернетом.</i>"
