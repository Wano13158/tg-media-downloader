import asyncio
import hashlib
import html
import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import aiohttp
import psutil
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaAudio,
    InputMediaPhoto,
    Message,
)

import config

logging.basicConfig(level=logging.INFO)
router = Router()

PENDING_URLS: dict[str, tuple[float, str]] = {}
TRUSTED_FILE = Path(__file__).parent / "trusted_users.json"
LANG_FILE = Path(__file__).parent / "user_langs.json"
RAM_MEDIA_DIR = Path("/dev/shm/tg_media_dl")

TEXTS: dict[str, dict[str, str]] = {
    "uk": {
        "choose_lang": "🌐 Обери мову / Choose language / Выбери язык:",
        "lang_saved": "✅ Мову змінено на українську!\n\n👋 Кидай посилання на відео, фото або плейлист (YouTube, TikTok, Instagram, Facebook тощо) — я завантажу для тебе.\n\n🌐 Змінити мову: /lang",
        "link_expired": "⚠️ Посилання застаріло, надішли ще раз.",
        "choose_format": "Обери формат завантаження:",
        "btn_best": "🎬 Найкраще (MP4)",
        "btn_720": "📱 720p (MP4)",
        "btn_mp3": "🎵 Аудіо (MP3)",
        "btn_pl": "🎶 Весь плейлист у MP3",
        "btn_all": "♾ Усі",
        "pl_found": "🎶 Знайдено плейлист! Скільки треків завантажити у MP3?",
        "pl_ask": "🎶 Скільки треків завантажити у MP3?",
        "downloading": "⏳ Завантажую...",
        "downloading_pl": "⏳ Завантажую плейлист у MP3...",
        "pl_progress": "{icon} Качаю плейлист: надіслано {sent}{total} (готово ще {ready})...",
        "pl_sent": "⏳ Надіслано треків: {sent}{more}",
        "pl_more": " (ще качаю далі...)",
        "too_long": "❌ Відео занадто довге (ліміт 12 годин).",
        "compressing": "⏳ Файл важить {size:.1f} МБ (ліміт {max_mb} МБ), стискаю...",
        "too_big_local": "⚠️ Файл важить {size:.1f} МБ (ліміт {max_mb} МБ).\nЗбережено локально: <code>{path}</code>",
        "dl_fail": "❌ Не вдалося завантажити:\n<pre>{err}</pre>",
        "send_fail": "❌ Помилка надсилання: {err}",
    },
    "en": {
        "choose_lang": "🌐 Choose language / Обери мову / Выбери язык:",
        "lang_saved": "✅ Language set to English!\n\n👋 Send a link to any video, photo, or playlist (YouTube, TikTok, Instagram, Facebook, etc.) — I'll download it for you.\n\n🌐 Change language: /lang",
        "link_expired": "⚠️ Link expired, please send it again.",
        "choose_format": "Choose download format:",
        "btn_best": "🎬 Best (MP4)",
        "btn_720": "📱 720p (MP4)",
        "btn_mp3": "🎵 Audio (MP3)",
        "btn_pl": "🎶 Full playlist as MP3",
        "btn_all": "♾ All",
        "pl_found": "🎶 Playlist found! How many tracks to download as MP3?",
        "pl_ask": "🎶 How many tracks to download as MP3?",
        "downloading": "⏳ Downloading...",
        "downloading_pl": "⏳ Downloading playlist as MP3...",
        "pl_progress": "{icon} Downloading playlist: sent {sent}{total} ({ready} more ready)...",
        "pl_sent": "⏳ Tracks sent: {sent}{more}",
        "pl_more": " (still downloading...)",
        "too_long": "❌ Video is too long (12-hour limit).",
        "compressing": "⏳ File is {size:.1f} MB (limit {max_mb} MB), compressing...",
        "too_big_local": "⚠️ File is {size:.1f} MB (limit {max_mb} MB).\nSaved locally: <code>{path}</code>",
        "dl_fail": "❌ Failed to download:\n<pre>{err}</pre>",
        "send_fail": "❌ Failed to send: {err}",
    },
    "ru": {
        "choose_lang": "🌐 Выбери язык / Обери мову / Choose language:",
        "lang_saved": "✅ Язык изменён на русский!\n\n👋 Кидай ссылку на видео, фото или плейлист (YouTube, TikTok, Instagram, Facebook и т.д.) — я скачаю для тебя.\n\n🌐 Сменить язык: /lang",
        "link_expired": "⚠️ Ссылка устарела, отправь ещё раз.",
        "choose_format": "Выбери формат загрузки:",
        "btn_best": "🎬 Лучшее (MP4)",
        "btn_720": "📱 720p (MP4)",
        "btn_mp3": "🎵 Аудио (MP3)",
        "btn_pl": "🎶 Весь плейлист в MP3",
        "btn_all": "♾ Все",
        "pl_found": "🎶 Найден плейлист! Сколько треков скачать в MP3?",
        "pl_ask": "🎶 Сколько треков скачать в MP3?",
        "downloading": "⏳ Скачиваю...",
        "downloading_pl": "⏳ Скачиваю плейлист в MP3...",
        "pl_progress": "{icon} Качаю плейлист: отправлено {sent}{total} (готово ещё {ready})...",
        "pl_sent": "⏳ Отправлено треков: {sent}{more}",
        "pl_more": " (ещё качаю дальше...)",
        "too_long": "❌ Видео слишком длинное (лимит 12 часов).",
        "compressing": "⏳ Файл весит {size:.1f} МБ (лимит {max_mb} МБ), сжимаю...",
        "too_big_local": "⚠️ Файл весит {size:.1f} МБ (лимит {max_mb} МБ).\nСохранён локально: <code>{path}</code>",
        "dl_fail": "❌ Не удалось скачать:\n<pre>{err}</pre>",
        "send_fail": "❌ Ошибка отправки: {err}",
    },
}


def load_langs() -> dict[str, str]:
    if LANG_FILE.exists():
        try:
            return json.loads(LANG_FILE.read_text())
        except Exception:
            pass
    return {}


def save_langs(langs: dict[str, str]) -> None:
    LANG_FILE.write_text(json.dumps(langs))


def get_lang(user_id: int) -> str:
    lang = load_langs().get(str(user_id), "uk")
    return lang if lang in TEXTS else "uk"


def tr(user_id: int, key: str, **kwargs) -> str:
    tpl = TEXTS[get_lang(user_id)].get(key, TEXTS["uk"][key])
    return tpl.format(**kwargs) if kwargs else tpl


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇺🇦 Українська", callback_data="setlang:uk"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang:en"),
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang:ru"),
            ]
        ]
    )

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
GIF_EXTS = {".gif"}
AUDIO_EXTS = {".mp3", ".m4a", ".ogg", ".opus", ".wav", ".flac"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
TEMP_EXTS = {".part", ".ytdl", ".tmp", ".crdownload"}

URL_RE = re.compile(r"https?://[^\s<>\"']+")
SHORT_HOSTS = {"vm.tiktok.com", "vt.tiktok.com", "pin.it", "t.co", "bit.ly"}
TRACKING_PARAMS = {
    "si", "fbclid", "igshid", "igsh", "feature", "ref", "_t", "_r",
    "sender_device", "is_from_webapp",
}


def load_trusted() -> set[int]:
    if TRUSTED_FILE.exists():
        try:
            return set(json.loads(TRUSTED_FILE.read_text()))
        except Exception:
            pass
    return set()


def save_trusted(users: set[int]) -> None:
    TRUSTED_FILE.write_text(json.dumps(sorted(users)))


def is_allowed(user_id: int) -> bool:
    return config.ALLOWED_USER_ID == 0 or user_id == config.ALLOWED_USER_ID


def is_trusted(user_id: int) -> bool:
    return is_allowed(user_id) or (user_id in load_trusted())


def esc(text: str) -> str:
    return html.escape(text, quote=False)


async def safe_edit_text(message: Message, text: str, **kwargs) -> None:
    try:
        await message.edit_text(text, **kwargs)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e).lower():
            raise


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(tr(message.from_user.id, "choose_lang"), reply_markup=lang_kb())


@router.message(Command("lang"))
async def cmd_lang(message: Message):
    await message.answer(tr(message.from_user.id, "choose_lang"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("setlang:"))
async def cb_set_lang(cb: CallbackQuery):
    lang = cb.data.split(":", 1)[1]
    if lang not in TEXTS:
        return
    langs = load_langs()
    langs[str(cb.from_user.id)] = lang
    save_langs(langs)
    await safe_edit_text(cb.message, TEXTS[lang]["lang_saved"])
    await cb.answer()


@router.message(Command("trust"))
async def cmd_trust(message: Message):
    if not is_allowed(message.from_user.id):
        return
    arg = message.text.removeprefix("/trust").strip()
    if not arg.isdigit():
        await message.reply("Використання: <code>/trust 123456789</code>", parse_mode="HTML")
        return
    users = load_trusted()
    users.add(int(arg))
    save_trusted(users)
    await message.reply(f"✅ Користувача <code>{arg}</code> додано до довірених.", parse_mode="HTML")


@router.message(Command("untrust"))
async def cmd_untrust(message: Message):
    if not is_allowed(message.from_user.id):
        return
    arg = message.text.removeprefix("/untrust").strip()
    if not arg.isdigit():
        await message.reply("Використання: <code>/untrust 123456789</code>", parse_mode="HTML")
        return
    users = load_trusted()
    users.discard(int(arg))
    save_trusted(users)
    await message.reply(f"🗑 Користувача <code>{arg}</code> видалено з довірених.", parse_mode="HTML")


@router.message(Command("trusted"))
async def cmd_trusted(message: Message):
    if not is_allowed(message.from_user.id):
        return
    users = sorted(load_trusted())
    text = "👥 <b>Довірені:</b>\n" + (
        "\n".join(f"• <code>{u}</code>" for u in users) if users else "Список порожній."
    )
    await message.reply(text, parse_mode="HTML")


def normalize_url(url: str, mode: str = "") -> str:
    p = urlparse(url.strip())
    host = p.netloc.lower().removeprefix("www.")
    qs = parse_qs(p.query)
    if mode == "pl_mp3" and "youtube.com" in host and "list" in qs:
        list_id = qs["list"][0]
        if list_id.startswith("RD"):
            vid = qs["v"][0] if "v" in qs else (list_id[2:] if len(list_id) == 13 else "")
            if vid:
                return f"https://youtube.com/watch?v={vid}&list={list_id}"
        return f"https://youtube.com/playlist?list={list_id}"
    if host == "youtu.be" and p.path.strip("/"):
        vid = p.path.strip("/").split("/")[0]
        return f"https://youtube.com/watch?v={vid}"
    if "youtube.com" in host:
        if p.path.startswith("/playlist") and "list" in qs:
            return f"https://youtube.com/playlist?list={qs['list'][0]}"
        if "v" in qs:
            return f"https://youtube.com/watch?v={qs['v'][0]}"
        if p.path.startswith("/shorts/"):
            vid = p.path.removeprefix("/shorts/").strip("/").split("/")[0]
            if vid:
                return f"https://youtube.com/watch?v={vid}"
        if p.path.startswith("/post/"):
            pid = p.path.removeprefix("/post/").strip("/").split("/")[0]
            if pid:
                return f"https://youtube.com/post/{pid}"
    clean_qs = {
        k: v for k, v in qs.items()
        if k not in TRACKING_PARAMS and not k.startswith("utm_")
    }
    return urlunparse((p.scheme, host, p.path, "", urlencode(clean_qs, doseq=True), ""))


def classify_playlist_url(url: str) -> tuple[bool, bool]:
    p = urlparse(url.strip())
    host = p.netloc.lower().removeprefix("www.")
    qs = parse_qs(p.query)
    if "youtube.com" in host:
        if p.path.startswith("/playlist") and "list" in qs:
            return True, True
        if "list" in qs:
            return False, True
    if "soundcloud.com" in host and "/sets/" in p.path:
        return True, True
    return False, False


async def resolve_short_url(url: str) -> str:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    if host not in SHORT_HOSTS:
        return url
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=3),
                headers={"User-Agent": "Mozilla/5.0"},
            ) as resp:
                return str(resp.url) or url
    except Exception:
        return url


def is_likely_photo_url(url: str) -> bool:
    p = urlparse(url.lower())
    ext = Path(p.path).suffix
    if ext in IMAGE_EXTS or ext in GIF_EXTS:
        return True
    if "tiktok.com" in p.netloc and "/photo/" in p.path:
        return True
    if "youtube.com" in p.netloc and "/post/" in p.path:
        return True
    if "pinterest." in p.netloc or "pin.it" in p.netloc:
        return True
    return False


def ytdlp_format_args(mode: str) -> list[str]:
    if mode == "mp3":
        return ["-x", "--audio-format", "mp3"]
    if mode == "720":
        return ["-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b"]
    return ["-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"]


def extract_ytdlp_est_size(info: dict) -> int:
    sz = info.get("filesize") or info.get("filesize_approx") or 0
    if sz:
        return int(sz)
    req = info.get("requested_formats") or []
    return sum(int(f.get("filesize") or f.get("filesize_approx") or 0) for f in req)


def find_cached_media(cache_key: str) -> list[Path]:
    results = []
    for p in config.MEDIA_TMP_DIR.iterdir():
        if p.name.startswith(f"t_{cache_key}_") or p.name.startswith(f"p_{cache_key}_"):
            if p.is_dir():
                inner = [f for f in sorted(p.rglob("*")) if f.is_file() and f.suffix.lower() not in TEMP_EXTS]
                if inner:
                    return inner
            elif p.is_file() and p.suffix.lower() not in TEMP_EXTS and not p.stem.endswith("_tg"):
                results.append(p)
    return sorted(results)


async def download_with_gallery_dl(url: str, dest_dir: Path, trusted: bool) -> tuple[bool, list[Path], str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    args = [config.GALLERY_DL_BIN, "-D", str(dest_dir), "--no-mtime"]
    if not trusted:
        args.extend(["--filesize-max", "2G"])
    args.append(url)
    proc = await asyncio.create_subprocess_exec(*args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out, _ = await proc.communicate()
    files = [f for f in sorted(dest_dir.rglob("*")) if f.is_file() and f.suffix.lower() not in TEMP_EXTS]
    if proc.returncode == 0 and files:
        return True, files, ""
    return False, [], out.decode(errors="ignore").strip()


async def download_tikwm(url: str, dest_dir: Path, prefix_key: str, mode: str) -> list[Path]:
    if "tiktok.com" not in urlparse(url).netloc.lower():
        return []
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://www.tikwm.com/api/", params={"url": url}, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                if resp.status != 200:
                    return []
                payload = await resp.json()
            if payload.get("code") != 0 or not isinstance(payload.get("data"), dict):
                return []
            data = payload["data"]
            dest_dir.mkdir(parents=True, exist_ok=True)
            saved: list[Path] = []

            async def fetch(file_url: str, fname: str) -> None:
                if not file_url:
                    return
                async with session.get(file_url, timeout=aiohttp.ClientTimeout(total=30)) as r:
                    if r.status == 200:
                        b = await r.read()
                        if b:
                            p = dest_dir / fname
                            p.write_bytes(b)
                            saved.append(p)

            if mode == "mp3":
                await fetch(data.get("music") or "", f"{prefix_key}_tikwm.mp3")
                return saved
            images = data.get("images") or []
            if images:
                for idx, img_url in enumerate(images):
                    await fetch(img_url, f"{prefix_key}_slide_{idx + 1}.jpg")
                if data.get("music"):
                    await fetch(data["music"], f"{prefix_key}_tikwm.mp3")
                return saved
            video_url = data.get("play") or data.get("hdplay") or ""
            if video_url:
                await fetch(video_url, f"{prefix_key}_tikwm.mp4")
            return saved
    except Exception:
        return []


async def download_youtube_post(url: str, dest_dir: Path, prefix_key: str) -> list[Path]:
    p = urlparse(url)
    if "youtube.com" not in p.netloc.lower() or "/post/" not in p.path:
        return []
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        }
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return []
                page_html = await resp.text()
            m = re.search(r"var ytInitialData = (\{.*?\});</script>", page_html)
            if not m:
                return []
            data = json.loads(m.group(1))
            img_urls: list[str] = []

            def walk(obj):
                if isinstance(obj, dict):
                    if "backstageImageRenderer" in obj:
                        thumbs = obj["backstageImageRenderer"].get("image", {}).get("thumbnails", [])
                        if thumbs and thumbs[-1].get("url"):
                            img_urls.append(thumbs[-1]["url"])
                    for v in obj.values():
                        walk(v)
                elif isinstance(obj, list):
                    for v in obj:
                        walk(v)

            walk(data)
            if not img_urls:
                return []
            dest_dir.mkdir(parents=True, exist_ok=True)
            saved: list[Path] = []
            for idx, img_url in enumerate(img_urls):
                async with session.get(img_url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    if r.status != 200:
                        continue
                    ctype = (r.headers.get("Content-Type") or "").lower()
                    sub = ctype.split("/")[-1].split(";")[0].strip() if "image/" in ctype else "jpg"
                    ext = ".jpg" if sub == "jpeg" else (f".{sub}" if sub else ".jpg")
                    data_bytes = await r.read()
                    if data_bytes:
                        out_f = dest_dir / f"{prefix_key}_ytpost_{idx + 1}{ext}"
                        out_f.write_bytes(data_bytes)
                        saved.append(out_f)
            return saved
    except Exception:
        return []


async def download_direct_image(url: str, dest_dir: Path, prefix_key: str) -> list[Path]:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return []
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if not ctype.startswith("image/"):
                    return []
                ext = Path(urlparse(url).path).suffix.lower()
                if ext not in IMAGE_EXTS and ext not in GIF_EXTS:
                    sub = ctype.split("/")[-1].split(";")[0].strip()
                    ext = ".jpg" if sub == "jpeg" else f".{sub}"
                data = await resp.read()
                if not data:
                    return []
                dest_dir.mkdir(parents=True, exist_ok=True)
                out_file = dest_dir / f"{prefix_key}_image{ext}"
                out_file.write_bytes(data)
                return [out_file]
    except Exception:
        return []


def clean_audio_title(path: Path) -> str:
    name = path.stem
    m = re.match(r"^(?:[tp]_)?[0-9a-f]{12}_(.+)$", name)
    return m.group(1) if m else name


async def send_media_files(status_msg: Message, files: list[Path], mode: str, max_mb: int, user_id: int = 0) -> bool:
    images = [f for f in files if f.suffix.lower() in IMAGE_EXTS]
    gifs = [f for f in files if f.suffix.lower() in GIF_EXTS]
    audios = [f for f in files if f.suffix.lower() in AUDIO_EXTS]
    videos = [f for f in files if f.suffix.lower() in VIDEO_EXTS]

    if mode in {"mp3", "pl_mp3"} and audios:
        valid_audios = [a for a in audios if (a.stat().st_size / (1024 * 1024)) <= max_mb]
        if not valid_audios:
            return False
        if len(valid_audios) == 1:
            a = valid_audios[0]
            await status_msg.answer_audio(FSInputFile(a), title=clean_audio_title(a))
        else:
            for i in range(0, len(valid_audios), 10):
                chunk = [
                    InputMediaAudio(media=FSInputFile(a), title=clean_audio_title(a))
                    for a in valid_audios[i:i + 10]
                ]
                await status_msg.answer_media_group(chunk)
                if i + 10 < len(valid_audios):
                    await asyncio.sleep(0.5)
        return True

    sent_any = False
    first_photo_msg_id: int | None = None

    if images:
        if len(images) == 1:
            sent = await status_msg.answer_photo(FSInputFile(images[0]))
            first_photo_msg_id = sent.message_id
        else:
            for i in range(0, len(images), 10):
                chunk = [InputMediaPhoto(media=FSInputFile(img)) for img in images[i:i + 10]]
                sent_msgs = await status_msg.answer_media_group(chunk)
                if first_photo_msg_id is None and sent_msgs:
                    first_photo_msg_id = sent_msgs[0].message_id
        sent_any = True

    for g in gifs:
        sent = await status_msg.answer_animation(FSInputFile(g))
        if first_photo_msg_id is None:
            first_photo_msg_id = sent.message_id
        sent_any = True

    for v in videos:
        size_mb = v.stat().st_size / (1024 * 1024)
        send_v = v
        compressed: Path | None = None
        if size_mb > max_mb:
            await safe_edit_text(status_msg, tr(user_id, "compressing", size=size_mb, max_mb=max_mb))
            compressed = v.with_name(v.stem + "_tg.mp4")
            ff = await asyncio.create_subprocess_exec(
                "ffmpeg", "-y", "-i", str(v),
                "-vf", "scale='min(1280,iw)':-2",
                "-c:v", "libx264", "-crf", "28", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "128k", str(compressed),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            await ff.wait()
            if compressed.exists() and (compressed.stat().st_size / (1024 * 1024)) <= max_mb:
                send_v = compressed
                size_mb = send_v.stat().st_size / (1024 * 1024)

        if size_mb > max_mb:
            await safe_edit_text(
                status_msg,
                tr(user_id, "too_big_local", size=size_mb, max_mb=max_mb, path=esc(str(v))),
                parse_mode="HTML",
            )
            return False

        await status_msg.answer_video(FSInputFile(send_v))
        if compressed and str(compressed).startswith(str(RAM_MEDIA_DIR)):
            compressed.unlink(missing_ok=True)
        sent_any = True

    if audios and (mode == "mp3" or ((images or gifs) and not videos)):
        for a in audios:
            await status_msg.answer_audio(FSInputFile(a), reply_to_message_id=first_photo_msg_id)
        sent_any = True

    if not sent_any:
        for f in files:
            await status_msg.answer_document(FSInputFile(f))
        sent_any = True

    return sent_any


async def process_media_download(
    status_msg: Message, user_id: int, url: str, mode: str, pl_limit: str = "25"
) -> None:
    trusted = is_trusted(user_id)
    prefix = "t_" if trusted else "p_"
    cache_id = f"{mode}:{pl_limit}" if mode == "pl_mp3" else mode
    cache_key = hashlib.md5(f"{normalize_url(url, mode)}|{cache_id}".encode()).hexdigest()[:12]
    max_mb = 1990 if config.LOCAL_BOT_API_URL else 49

    cached_files = find_cached_media(cache_key)
    ram_paths_to_clean: list[Path] = []

    if cached_files:
        for f in cached_files:
            os.utime(f, None)
        await safe_edit_text(status_msg, tr(user_id, "downloading"))
        files_to_send = cached_files
    else:
        await safe_edit_text(status_msg, tr(user_id, "downloading"))
        est_size = 0
        ytdlp_ok = False
        ytdlp_err = ""
        use_ram = False
        files_to_send: list[Path] = []

        if mode == "pl_mp3":
            pl_url = normalize_url(url, "pl_mp3")
            use_ram = psutil.virtual_memory().available > 1024 * 1024**2
            dl_txt = tr(user_id, "downloading_pl")
            base_status = dl_txt.replace("⏳ ", "⏳⚡ ", 1) if (use_ram and is_allowed(user_id)) else dl_txt
            await safe_edit_text(status_msg, base_status)

            base_dir = RAM_MEDIA_DIR if use_ram else config.MEDIA_TMP_DIR
            pl_dir = base_dir / f"{prefix}{cache_key}_pl"
            pl_dir.mkdir(parents=True, exist_ok=True)
            if use_ram:
                ram_paths_to_clean.append(pl_dir)

            limit_args = [] if trusted else ["--max-filesize", "100M"]
            pl_end_args = [] if pl_limit == "all" else ["--playlist-end", pl_limit]
            out_tpl = str(pl_dir / "%(playlist_index)03d_%(title).60s.%(ext)s")
            args = [
                "nice", "-n", "10",
                config.YTDLP_BIN,
                "-x", "--audio-format", "mp3", "--audio-quality", "2",
                "--embed-thumbnail", "--add-metadata",
                "--concurrent-fragments", "4",
                "--postprocessor-args", "ffmpeg:-threads 2",
                "--yes-playlist", *pl_end_args, "--ignore-errors",
                *limit_args, "-o", out_tpl, pl_url,
            ]
            proc = await asyncio.create_subprocess_exec(*args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            sent_names: set[str] = set()
            sent_count = 0
            last_shown_ready = -1

            async def flush_ready_mp3(final: bool = False) -> None:
                nonlocal sent_count, last_shown_ready
                now = time.time()
                all_files = list(pl_dir.iterdir())
                active_stems = {f.stem for f in all_files if f.is_file() and f.suffix.lower() not in AUDIO_EXTS}
                ready = sorted(
                    f for f in all_files
                    if f.is_file()
                    and f.suffix.lower() in AUDIO_EXTS
                    and f.name not in sent_names
                    and (final or (f.stem not in active_stems and (now - f.stat().st_mtime) > 1.5))
                    and (f.stat().st_size / (1024 * 1024)) <= max_mb
                )
                while len(ready) >= 10 or (final and ready):
                    batch = ready[:10]
                    ready = ready[10:]
                    if len(batch) == 1:
                        await status_msg.answer_audio(FSInputFile(batch[0]), title=clean_audio_title(batch[0]))
                    else:
                        chunk = [InputMediaAudio(media=FSInputFile(a), title=clean_audio_title(a)) for a in batch]
                        await status_msg.answer_media_group(chunk)
                    for a in batch:
                        sent_names.add(a.name)
                        if use_ram:
                            a.unlink(missing_ok=True)
                    sent_count += len(batch)
                    last_shown_ready = -1
                    await safe_edit_text(
                        status_msg,
                        tr(user_id, "pl_sent", sent=sent_count, more="" if final else tr(user_id, "pl_more")),
                    )
                    await asyncio.sleep(0.5)

                if not final and len(ready) != last_shown_ready:
                    last_shown_ready = len(ready)
                    icon = "⏳⚡" if (use_ram and is_allowed(user_id)) else "⏳"
                    total_part = "" if pl_limit == "all" else f"/{pl_limit}"
                    await safe_edit_text(
                        status_msg,
                        tr(user_id, "pl_progress", icon=icon, sent=sent_count, total=total_part, ready=len(ready)),
                    )

            comm_task = asyncio.create_task(proc.communicate())
            while not comm_task.done():
                await asyncio.sleep(2)
                await flush_ready_mp3(final=False)

            out, _ = await comm_task
            await flush_ready_mp3(final=True)

            if sent_count > 0:
                await status_msg.delete()
                for p in ram_paths_to_clean:
                    if str(p).startswith(str(RAM_MEDIA_DIR)):
                        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
                return
            ytdlp_err = out.decode(errors="ignore").strip()
        elif mode == "photo":
            use_ram = psutil.virtual_memory().available > 512 * 1024**2
            if use_ram and is_allowed(user_id):
                await safe_edit_text(status_msg, "⏳⚡ Завантажую...")
            base_dir = RAM_MEDIA_DIR if use_ram else config.MEDIA_TMP_DIR
            gdl_dir = base_dir / f"{prefix}{cache_key}_gdl"
            if use_ram:
                ram_paths_to_clean.append(gdl_dir)

            files_to_send = await download_youtube_post(url, gdl_dir, f"{prefix}{cache_key}")
            if not files_to_send:
                files_to_send = await download_direct_image(url, gdl_dir, f"{prefix}{cache_key}")
            if not files_to_send:
                ok_gdl, gdl_files, gdl_err = await download_with_gallery_dl(url, gdl_dir, trusted)
                if ok_gdl:
                    files_to_send = gdl_files
                else:
                    files_to_send = await download_tikwm(url, gdl_dir, f"{prefix}{cache_key}", mode)
                    if not files_to_send:
                        ytdlp_err = gdl_err or "Не вдалося знайти фото в пості"
        else:
            fmt_args = ytdlp_format_args(mode)
            probe_fmt = ["-f", "ba/b"] if mode == "mp3" else fmt_args
            probe = await asyncio.create_subprocess_exec(
                config.YTDLP_BIN, "--dump-json", "--no-playlist", *probe_fmt, url,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
            probe_out, _ = await probe.communicate()
            try:
                info = json.loads(probe_out.decode(errors="ignore"))
                dur = info.get("duration") or 0
                if not trusted and dur > 43200:
                    await safe_edit_text(status_msg, tr(user_id, "too_long"))
                    return
                est_size = extract_ytdlp_est_size(info)
            except Exception:
                pass

            avail_ram = min(psutil.virtual_memory().available, shutil.disk_usage("/dev/shm").free)
            use_ram = 0 < est_size and (est_size + 512 * 1024**2) < avail_ram
            if use_ram and is_allowed(user_id):
                await safe_edit_text(status_msg, "⏳⚡ Завантажую...")

            target_dir = RAM_MEDIA_DIR if use_ram else config.MEDIA_TMP_DIR
            target_dir.mkdir(parents=True, exist_ok=True)
            work_dir = target_dir / f".tmp_{prefix}{cache_key}"
            shutil.rmtree(work_dir, ignore_errors=True)
            work_dir.mkdir(parents=True, exist_ok=True)
            out_tpl = str(work_dir / f"{prefix}{cache_key}_%(title).50s.%(ext)s")
            limit_args = [] if trusted else ["--max-filesize", "2G"]
            args = [config.YTDLP_BIN, *fmt_args, *limit_args, "--no-playlist", "-o", out_tpl, url]

            proc = await asyncio.create_subprocess_exec(*args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out, _ = await proc.communicate()
            raw_files = [
                f for f in work_dir.glob(f"{prefix}{cache_key}_*")
                if f.is_file() and f.suffix.lower() not in TEMP_EXTS
            ]
            yt_files: list[Path] = []
            if proc.returncode == 0 and raw_files:
                for rf in raw_files:
                    dest_f = target_dir / rf.name
                    rf.replace(dest_f)
                    yt_files.append(dest_f)
            shutil.rmtree(work_dir, ignore_errors=True)

            if yt_files:
                ytdlp_ok = True
                files_to_send = yt_files
                if use_ram:
                    ram_paths_to_clean.extend(yt_files)
            else:
                ytdlp_err = out.decode(errors="ignore").strip()
                ram_fb = psutil.virtual_memory().available > 512 * 1024**2
                fb_base = RAM_MEDIA_DIR if ram_fb else config.MEDIA_TMP_DIR
                gdl_dir = fb_base / f"{prefix}{cache_key}_gdl"
                if ram_fb:
                    ram_paths_to_clean.append(gdl_dir)
                fb_files = await download_youtube_post(url, gdl_dir, f"{prefix}{cache_key}")
                if not fb_files:
                    fb_files = await download_direct_image(url, gdl_dir, f"{prefix}{cache_key}")
                if not fb_files:
                    ok_gdl, gdl_files, gdl_err = await download_with_gallery_dl(url, gdl_dir, trusted)
                    if ok_gdl:
                        fb_files = gdl_files
                    else:
                        fb_files = await download_tikwm(url, gdl_dir, f"{prefix}{cache_key}", mode)
                        if not fb_files and gdl_err:
                            ytdlp_err = f"{ytdlp_err}\n{gdl_err}"
                if fb_files:
                    files_to_send = fb_files
                    if ram_fb and is_allowed(user_id):
                        await safe_edit_text(status_msg, "⏳⚡ Завантажую...")

        if not files_to_send and not ytdlp_ok:
            err = ytdlp_err[-400:] if ytdlp_err else "Unknown error"
            await safe_edit_text(
                status_msg, tr(user_id, "dl_fail", err=esc(err)), parse_mode="HTML"
            )
            for p in ram_paths_to_clean:
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            return

    try:
        ok = await send_media_files(status_msg, files_to_send, mode, max_mb, user_id=user_id)
        if ok:
            await status_msg.delete()
    except Exception as e:
        await safe_edit_text(status_msg, tr(user_id, "send_fail", err=esc(str(e))), parse_mode="HTML")
    finally:
        for p in ram_paths_to_clean:
            if str(p).startswith(str(RAM_MEDIA_DIR)):
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def playlist_count_kb(key: str, user_id: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="10", callback_data=f"dl:{key}:pl_mp3:10"),
                InlineKeyboardButton(text="25", callback_data=f"dl:{key}:pl_mp3:25"),
                InlineKeyboardButton(text="50", callback_data=f"dl:{key}:pl_mp3:50"),
            ],
            [
                InlineKeyboardButton(text="65", callback_data=f"dl:{key}:pl_mp3:65"),
                InlineKeyboardButton(text="100", callback_data=f"dl:{key}:pl_mp3:100"),
                InlineKeyboardButton(text=tr(user_id, "btn_all"), callback_data=f"dl:{key}:pl_mp3:all"),
            ],
        ]
    )


@router.callback_query(F.data.startswith("plask:"))
async def cb_playlist_ask(cb: CallbackQuery):
    key = cb.data.split(":", 1)[1]
    if key not in PENDING_URLS:
        await cb.answer(tr(cb.from_user.id, "link_expired"), show_alert=True)
        return
    await safe_edit_text(
        cb.message,
        tr(cb.from_user.id, "pl_ask"),
        reply_markup=playlist_count_kb(key, cb.from_user.id),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("dl:"))
async def cb_download_media(cb: CallbackQuery):
    parts = cb.data.split(":")
    key, mode = parts[1], parts[2]
    pl_limit = parts[3] if len(parts) > 3 else "25"
    entry = PENDING_URLS.get(key)
    if not entry:
        await cb.answer(tr(cb.from_user.id, "link_expired"), show_alert=True)
        return
    _, url = entry
    await cb.answer()
    await process_media_download(cb.message, cb.from_user.id, url, mode, pl_limit=pl_limit)


@router.message(F.text)
async def handle_text_messages(message: Message):
    uid = message.from_user.id
    match = URL_RE.search(message.text or "")
    if not match:
        return
    url = match.group(0).rstrip(".,);]>\"'")
    resolved_url = await resolve_short_url(url)

    if is_likely_photo_url(resolved_url):
        status_msg = await message.reply(tr(uid, "downloading"))
        await process_media_download(status_msg, uid, resolved_url, "photo")
        return

    now = time.time()
    stale = [k for k, (ts, _) in PENDING_URLS.items() if now - ts > 86400]
    for k in stale:
        PENDING_URLS.pop(k, None)

    key = uuid.uuid4().hex[:8]
    PENDING_URLS[key] = (now, resolved_url)

    is_pure_pl, has_pl = classify_playlist_url(resolved_url)
    if is_pure_pl:
        await message.reply(
            tr(uid, "pl_found"),
            reply_markup=playlist_count_kb(key, uid),
        )
        return

    rows = [
        [
            InlineKeyboardButton(text=tr(uid, "btn_best"), callback_data=f"dl:{key}:best"),
            InlineKeyboardButton(text=tr(uid, "btn_720"), callback_data=f"dl:{key}:720"),
        ],
        [
            InlineKeyboardButton(text=tr(uid, "btn_mp3"), callback_data=f"dl:{key}:mp3"),
        ],
    ]
    if has_pl:
        rows.append([InlineKeyboardButton(text=tr(uid, "btn_pl"), callback_data=f"plask:{key}")])

    await message.reply(tr(uid, "choose_format"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def cleanup_media_once() -> None:
    limit_bytes = 50 * 1024**3
    entries = list(config.MEDIA_TMP_DIR.iterdir())
    sizes: dict[Path, tuple[float, int]] = {}
    total_size = 0
    for p in entries:
        try:
            if p.is_file():
                st = p.stat()
                sizes[p] = (st.st_mtime, st.st_size)
                total_size += st.st_size
            elif p.is_dir():
                dir_files = [f for f in p.rglob("*") if f.is_file()]
                if not dir_files:
                    shutil.rmtree(p, ignore_errors=True)
                    continue
                sz = sum(f.stat().st_size for f in dir_files)
                mt = max(f.stat().st_mtime for f in dir_files)
                sizes[p] = (mt, sz)
                total_size += sz
        except Exception:
            pass

    if total_size <= limit_bytes:
        return

    now = time.time()
    remaining = []
    for p, (mt, sz) in sizes.items():
        if sz > 2 * 1024**3:
            ttl = 30 * 86400
        elif p.name.startswith("t_") or sz <= 20 * 1024 * 1024:
            ttl = 36000
        else:
            ttl = 3600
        if (now - mt) > ttl:
            total_size -= sz
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        else:
            remaining.append((mt, sz, p))

    if total_size > limit_bytes:
        for _, sz, p in sorted(remaining, key=lambda x: x[0]):
            if total_size <= limit_bytes:
                break
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            total_size -= sz


async def cleanup_media_loop():
    while True:
        await asyncio.sleep(600)
        cleanup_media_once()


async def main():
    if not config.BOT_TOKEN or config.BOT_TOKEN == "your_bot_token_here":
        raise RuntimeError("Вкажи BOT_TOKEN у файлі .env")
    if config.LOCAL_BOT_API_URL:
        session = AiohttpSession(
            api=TelegramAPIServer.from_base(config.LOCAL_BOT_API_URL, is_local=True)
        )
        bot = Bot(token=config.BOT_TOKEN, session=session)
    else:
        bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher()
    from music_search import music_router
    dp.include_router(music_router)
    dp.include_router(router)
    asyncio.create_task(cleanup_media_loop())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
