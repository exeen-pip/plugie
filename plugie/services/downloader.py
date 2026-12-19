import asyncio
import re
import shutil
import sys
from pathlib import Path

from plugie import config
from plugie.models import Track


def _ytdlp_cmd() -> list[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "yt_dlp"]


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _search_queries(track) -> list[str]:
    base = f"{track.artist} {track.title}".strip()
    queries = [f"ytsearch1:{base} audio", f"ytsearch1:{base}"]
    # Последний шанс — только по названию (если артист в метаданных кривой)
    if track.title and track.title.strip().lower() != base.lower():
        queries.append(f"ytsearch1:{track.title}")
    return queries


async def search_youtube(q: str, n: int = 6) -> list[Track]:
    """Метаданные с YouTube через yt-dlp (flat) — фолбэк, когда стационарные API пусты."""
    cmd = _ytdlp_cmd() + [
        "--flat-playlist", "--no-warnings", "--no-progress",
        "--print", "%(id)s\t%(title)s\t%(channel)s\t%(duration)s",
        f"ytsearch{n}:{q}",
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=45)
    except asyncio.TimeoutError:
        proc.kill()
        return []
    tracks = []
    for line in out.decode(errors="replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0]:
            continue
        dur = 0
        if len(parts) > 3 and parts[3].strip().isdigit():
            dur = int(parts[3].strip())
        title = parts[1].strip()[:120]
        artist = parts[2].strip() if len(parts) > 2 and parts[2].strip() else "YouTube"
        # YouTube-заголовки часто вида "ИСПОЛНИТЕЛЬ - Название" — убираем дубль исполнителя
        if " - " in title:
            left, right = title.split(" - ", 1)
            if left.strip().lower() == artist.lower():
                title = right.strip()[:120]
        tracks.append(
            Track(
                title=title,
                artist=artist,
                duration=dur,
                source="youtube",
                source_id=parts[0].strip(),
            )
        )
    return tracks


async def download(track) -> Path:
    from plugie.services.cache import cached_audio

    existing = cached_audio(track.key)
    if existing:
        return existing

    out_base = config.AUDIO_DIR / track.key
    # Прямая ссылка для треков, найденных на YouTube — без повторного поиска, быстрее
    if track.source == "youtube" and track.source_id:
        sources = [f"https://www.youtube.com/watch?v={track.source_id}"]
    else:
        sources = _search_queries(track)
    base_cmd = _ytdlp_cmd() + [
        # Без перекодирования в mp3 — экономит 5-20 секунд, m4a играет в Telegram как надо
        "-f", "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio",
        "--no-playlist", "--no-warnings", "--no-progress", "-N", "4",
    ]
    if has_ffmpeg():
        base_cmd += ["--embed-metadata"]

    last_err = "источник не ответил"
    for source in sources:
        cmd = base_cmd + [
            "-o", f"{out_base}.%(ext)s",
            "--print", "after_move:filepath",
            source,
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("yt-dlp не найден. Установи: pip install yt-dlp") from exc

        try:
            out, err = await asyncio.wait_for(
                proc.communicate(), timeout=config.AUDIO_DOWNLOAD_TIMEOUT
            )
        except asyncio.TimeoutError as exc:
            proc.kill()
            raise RuntimeError("Загрузка заняла слишком много времени, попробуй ещё раз") from exc

        lines = [ln.strip() for ln in out.decode(errors="replace").splitlines() if ln.strip()]
        if proc.returncode == 0 and lines:
            return Path(lines[-1])
        tail = err.decode(errors="replace").strip().splitlines()[-2:]
        last_err = " / ".join(tail) or last_err
        for ext in (".part", ".ytdl"):
            for leftover in config.AUDIO_DIR.glob(f"{track.key}*{ext}"):
                leftover.unlink(missing_ok=True)

    raise RuntimeError("Не удалось скачать трек: " + last_err)


async def download_soft(track) -> Path:
    """Второй заход для упавшего трека: «мягкий» запрос — ищем видео только
    по названию и качаем по прямой ссылке. Файл сохраняется под ключом
    исходного трека, чтобы кэш и история продолжали работать."""
    from plugie.services.cache import cached_audio

    existing = cached_audio(track.key)
    if existing:
        return existing
    if track.title:
        try:
            found = await search_youtube(track.title, n=3)
        except Exception:
            found = []
        for cand in found:
            if not cand.source_id:
                continue
            try:
                path = await download(cand)
            except Exception:
                continue
            target = config.AUDIO_DIR / f"{track.key}{path.suffix}"
            if path != target:
                try:
                    shutil.move(str(path), str(target))
                    path = target
                except OSError:
                    pass
            return path
    return await download(track)


async def download_url(url: str, name_hint: str = "link") -> Path:
    out_base = config.AUDIO_DIR / name_hint
    cmd = _ytdlp_cmd() + [
        "-f", "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio",
        "--no-playlist", "--no-warnings", "--no-progress", "-N", "4",
        "-o", f"{out_base}.%(ext)s",
        "--print", "after_move:filepath",
        url,
    ]
    if has_ffmpeg():
        cmd += ["--embed-metadata"]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=config.AUDIO_DOWNLOAD_TIMEOUT)
    except asyncio.TimeoutError as exc:
        proc.kill()
        raise RuntimeError("Загрузка заняла слишком много времени") from exc
    if proc.returncode != 0:
        tail = err.decode(errors="replace").strip().splitlines()[-3:]
        raise RuntimeError("Ссылка не поддерживается или недоступна: " + " / ".join(tail))
    lines = [ln.strip() for ln in out.decode(errors="replace").splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("Файл не найден после загрузки")
    return Path(lines[-1])


async def download_url_many(url: str, name_hint: str, on_file=None) -> list[Path]:
    dest = config.AUDIO_DIR / name_hint
    dest.mkdir(parents=True, exist_ok=True)
    # Ссылка на одно видео (watch?v=… или youtu.be/…) — качаем только его,
    # даже если в URL прицепился &list=…: иначе yt-dlp тянет весь плейлист
    low = url.lower()
    if "youtu.be/" in low:
        single_video = "/playlist" not in low
    elif "youtube.com/watch" in low:
        single_video = bool(re.search(r"[?&]v=", low))
    else:
        single_video = False
    template = "%(title)s.%(ext)s" if single_video else "%(playlist_index)03d - %(title)s.%(ext)s"
    cmd = _ytdlp_cmd() + [
        "-f", "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio",
        "--no-playlist" if single_video else "--yes-playlist",
        "--no-warnings", "--no-progress", "-N", "4",
        "--no-playlist-reverse",
        "-o", str(dest / template),
        "--print", "after_move:filepath",
        url,
    ]
    if has_ffmpeg():
        cmd += ["--embed-metadata"]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
    except FileNotFoundError as exc:
        raise RuntimeError("yt-dlp не найден. Установи: pip install yt-dlp") from exc

    paths: list[Path] = []
    while True:
        line = await proc.stdout.readline()
        if not line:
            break
        name = line.decode(errors="replace").strip()
        if not name:
            continue
        candidate = Path(name)
        if candidate in paths:
            continue
        if candidate.exists() and candidate.stat().st_size > 10_000:
            paths.append(candidate)
            if on_file:
                try:
                    await on_file(len(paths), candidate)
                except Exception:
                    pass
    err = await proc.stderr.read()
    await proc.wait()
    if not paths and proc.returncode != 0:
        tail = err.decode(errors="replace").strip().splitlines()[-3:]
        raise RuntimeError("Ссылка не поддерживается или недоступна: " + " / ".join(tail))
    return paths


SUPPORTED_LINKS = (
    "youtube.com", "youtu.be", "soundcloud.com", "bandcamp.com",
    "vk.com/video", "vk.com/clip", "vk.com/music", "dailymotion.com",
    "tiktok.com", "vimeo.com",
)
