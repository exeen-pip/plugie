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


def _search_queries(track) -> list[str]:
    base = f"{track.artist} {track.title}".strip()
    return [f"ytsearch1:{base} audio", f"ytsearch1:{base}"]


async def download(track) -> Path:
    from plugie.services.cache import cached_audio

    existing = cached_audio(track.key)
    if existing:
        return existing

    out_base = config.AUDIO_DIR / track.key
    base_cmd = _ytdlp_cmd()
    if has_ffmpeg():
        base_cmd += [
            "-x", "--audio-format", "mp3", "--audio-quality", "0",
            "--embed-metadata", "--no-playlist", "--no-warnings",
        ]
    else:
        base_cmd += ["-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist", "--no-warnings"]

    last_err = "источник не ответил"
    for source in _search_queries(track):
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


async def download_url_many(url: str, name_hint: str, on_file=None) -> list[Path]:
    dest = config.AUDIO_DIR / name_hint
    dest.mkdir(parents=True, exist_ok=True)
    cmd = _ytdlp_cmd()
    if has_ffmpeg():
        cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0", "--embed-metadata"]
    else:
        cmd += ["-f", "bestaudio[ext=m4a]/bestaudio"]
    cmd += [
        "--yes-playlist", "--no-warnings", "--no-playlist-reverse",
        "-o", str(dest / "%(playlist_index)03d - %(title)s.%(ext)s"),
        "--print", "after_move:filepath",
        url,
    ]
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
