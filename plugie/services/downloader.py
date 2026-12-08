import asyncio
import shutil
import sys
from pathlib import Path

from plugie import config


def _ytdlp_cmd() -> list[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "yt_dlp"]


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _search_source(track) -> str:
    if track.page_url and track.source == "deezer":
        pass
    return f"ytsearch1:{track.artist} {track.title} audio".strip()


async def download(track) -> Path:
    from plugie.services.cache import cached_audio

    existing = cached_audio(track.key)
    if existing:
        return existing

    out_base = config.AUDIO_DIR / track.key
    cmd = _ytdlp_cmd()
    if has_ffmpeg():
        cmd += [
            "-x", "--audio-format", "mp3", "--audio-quality", "0",
            "--embed-metadata", "--no-playlist", "--no-warnings",
        ]
    else:
        cmd += ["-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist", "--no-warnings"]
    cmd += [
        "-o", f"{out_base}.%(ext)s",
        "--print", "after_move:filepath",
        _search_source(track),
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
        out, err = await asyncio.wait_for(proc.communicate(), timeout=config.AUDIO_DOWNLOAD_TIMEOUT)
    except asyncio.TimeoutError as exc:
        proc.kill()
        raise RuntimeError("Загрузка заняла слишком много времени, попробуй ещё раз") from exc

    if proc.returncode != 0:
        tail = err.decode(errors="replace").strip().splitlines()[-3:]
        raise RuntimeError("Не удалось скачать трек: " + " / ".join(tail))

    lines = [ln.strip() for ln in out.decode(errors="replace").splitlines() if ln.strip()]
    if not lines:
        found = cached_audio(track.key)
        if found:
            return found
        raise RuntimeError("Файл не найден после загрузки")
    return Path(lines[-1])


async def download_url(url: str, name_hint: str = "link") -> Path:
    out_base = config.AUDIO_DIR / name_hint
    cmd = _ytdlp_cmd() + [
        "-x", "--audio-format", "mp3", "--audio-quality", "0",
        "--embed-metadata", "--no-playlist", "--no-warnings",
        "-o", f"{out_base}.%(ext)s",
        "--print", "after_move:filepath",
        url,
    ]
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


SUPPORTED_LINKS = (
    "youtube.com", "youtu.be", "soundcloud.com", "bandcamp.com",
    "vk.com/video", "vk.com/clip", "vk.com/music", "dailymotion.com",
    "tiktok.com", "vimeo.com",
)
