"""Music search & MP3 downloader (YouTube / SoundCloud) with 'Wrong track?' pagination."""
import asyncio
import html
import json
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config

music_router = Router()

MUSIC_SEARCH_CACHE: dict[str, dict] = {}
MUSIC_PAGE_SIZE = 5


def _esc(s: str) -> str:
    return html.escape(str(s or ""))


def _fmt_duration(sec) -> str:
    try:
        total = int(float(sec or 0))
    except Exception:
        return ""
    if total <= 0:
        return ""
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def _wrong_track_kb(sid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔁 Не тот трек?", callback_data=f"mus:list:{sid}:0")]
        ]
    )


def render_picker_page(sid: str, page: int = 0) -> tuple[str, InlineKeyboardMarkup] | None:
    item = MUSIC_SEARCH_CACHE.get(sid)
    if not item:
        return None
    tracks: list[dict] = item.get("tracks") or []
    query: str = item.get("query") or ""
    src: str = item.get("source") or "yt"
    if not tracks:
        return None
    total = len(tracks)
    total_pages = max(1, (total + MUSIC_PAGE_SIZE - 1) // MUSIC_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * MUSIC_PAGE_SIZE
    end = min(start + MUSIC_PAGE_SIZE, total)

    src_label = "SoundCloud" if src == "sc" else "YouTube"
    lines = [f"🎵 <b>{src_label}: «{_esc(query)}»</b> (стр. {page + 1}/{total_pages}):\n"]
    num_row: list[InlineKeyboardButton] = []
    for offset, tr_item in enumerate(tracks[start:end]):
        num = offset + 1
        g_idx = start + offset
        t_title = tr_item.get("title") or "Без названия"
        t_perf = tr_item.get("performer") or ""
        t_dur = _fmt_duration(tr_item.get("duration"))
        meta_parts = [p for p in (t_perf, t_dur) if p]
        meta_str = f" — <i>{_esc(' · '.join(meta_parts))}</i>" if meta_parts else ""
        lines.append(f"{num}. {_esc(t_title)}{meta_str}")
        num_row.append(InlineKeyboardButton(text=str(num), callback_data=f"mus:pick:{sid}:{g_idx}"))

    rows: list[list[InlineKeyboardButton]] = [num_row]
    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 0:
            nav_row.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"mus:list:{sid}:{page - 1}"))
        nav_row.append(InlineKeyboardButton(text=f"📄 {page + 1}/{total_pages}", callback_data="mus:noop"))
        if page + 1 < total_pages:
            nav_row.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"mus:list:{sid}:{page + 1}"))
        rows.append(nav_row)
    other_src = "yt" if src == "sc" else "sc"
    other_label = "🔍 Искать на YouTube" if other_src == "yt" else "☁️ Искать на SoundCloud"
    rows.append([InlineKeyboardButton(text=other_label, callback_data=f"mus:src:{sid}:{other_src}")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def search_tracks(query: str, source: str = "yt") -> tuple[list[dict], str]:
    prefix = "scsearch15" if source == "sc" else "ytsearch15"
    ytdlp = getattr(config, "YTDLP_BIN", "yt-dlp")
    proc = await asyncio.create_subprocess_exec(
        ytdlp,
        "--flat-playlist",
        "--dump-json",
        f"{prefix}:{query}",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=25)
    except asyncio.TimeoutError:
        proc.kill()
        return [], "Поиск трека занял слишком много времени."
    if proc.returncode != 0 or not out:
        return [], (err.decode(errors="ignore").strip()[-300:] or "трек не найден")

    tracks: list[dict] = []
    for raw_line in out.decode(errors="ignore").splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            info = json.loads(raw_line)
        except Exception:
            continue
        t_url = info.get("webpage_url") or info.get("url")
        if not t_url and info.get("id"):
            t_url = f"https://www.youtube.com/watch?v={info['id']}"
        if not t_url:
            continue
        tracks.append(
            {
                "url": t_url,
                "title": info.get("title") or "Трек",
                "performer": info.get("uploader") or info.get("channel") or "",
                "duration": info.get("duration") or 0,
            }
        )
    if not tracks:
        return [], "ничего не найдено"
    return tracks, ""


async def download_and_send_track(
    reply_target: Message,
    track: dict,
    sid: str | None = None,
) -> None:
    t_url = track.get("url") or ""
    t_title = track.get("title") or "Трек"
    t_perf = track.get("performer") or ""
    status_msg = await reply_target.reply(f"⏳ Качаю MP3: <b>{_esc(t_title)}</b>...", parse_mode="HTML")

    tmp_dir = tempfile.mkdtemp(prefix="mus_")
    ytdlp = getattr(config, "YTDLP_BIN", "yt-dlp")
    try:
        out_tmpl = os.path.join(tmp_dir, "%(title).80s.%(ext)s")
        proc = await asyncio.create_subprocess_exec(
            ytdlp,
            "-x",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "0",
            "--embed-thumbnail",
            "--write-thumbnail",
            "--add-metadata",
            "--no-playlist",
            "-o",
            out_tmpl,
            t_url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, err = await asyncio.wait_for(proc.communicate(), timeout=90)
        except asyncio.TimeoutError:
            proc.kill()
            await status_msg.edit_text("❌ Таймаут скачивания трека.")
            return

        mp3_files = sorted(Path(tmp_dir).glob("*.mp3"))
        if not mp3_files:
            err_txt = err.decode(errors="ignore").strip()[-400:] or "ошибка yt-dlp"
            await status_msg.edit_text(f"❌ Не удалось скачать MP3:\n<pre>{_esc(err_txt)}</pre>", parse_mode="HTML")
            return

        mp3_file = mp3_files[0]
        audio_kwargs: dict = {"title": t_title[:64]}
        if t_perf:
            audio_kwargs["performer"] = t_perf[:64]
        if sid and sid in MUSIC_SEARCH_CACHE and len(MUSIC_SEARCH_CACHE[sid].get("tracks") or []) > 1:
            audio_kwargs["reply_markup"] = _wrong_track_kb(sid)

        await reply_target.reply_audio(FSInputFile(mp3_file), **audio_kwargs)
        try:
            await status_msg.delete()
        except Exception:
            pass
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def handle_music_search(message: Message, query: str, source: str = "yt") -> None:
    clean_q = query.strip()
    if not clean_q:
        await message.reply("Укажи название трека, например: <code>/music Miyagi</code>", parse_mode="HTML")
        return
    tracks, err = await search_tracks(clean_q, source=source)
    if not tracks:
        await message.reply(f"❌ Не удалось найти трек: {_esc(err)}")
        return

    now = time.time()
    for k in [k for k, v in MUSIC_SEARCH_CACHE.items() if (now - float(v.get("ts") or 0)) > 3600]:
        MUSIC_SEARCH_CACHE.pop(k, None)
    while len(MUSIC_SEARCH_CACHE) > 200:
        MUSIC_SEARCH_CACHE.pop(next(iter(MUSIC_SEARCH_CACHE)), None)

    sid = uuid.uuid4().hex[:8]
    MUSIC_SEARCH_CACHE[sid] = {"query": clean_q, "source": source, "tracks": tracks, "ts": now}
    await download_and_send_track(message, tracks[0], sid=sid)


@music_router.message(Command("music"))
async def cmd_music(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    await handle_music_search(message, parts[1] if len(parts) > 1 else "", source="yt")


@music_router.message(Command("sc"))
async def cmd_sc(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    await handle_music_search(message, parts[1] if len(parts) > 1 else "", source="sc")


@music_router.callback_query(F.data == "mus:noop")
async def cb_music_noop(cb: CallbackQuery):
    await cb.answer()


@music_router.callback_query(F.data.startswith("mus:list:"))
async def cb_music_list(cb: CallbackQuery):
    parts = (cb.data or "").split(":")
    if len(parts) < 4 or not cb.message:
        return
    sid = parts[2]
    try:
        page = int(parts[3])
    except ValueError:
        page = 0
    rendered = render_picker_page(sid, page)
    if not rendered:
        await cb.answer("⚠️ Список треков устарел, поищи заново.", show_alert=True)
        return
    txt, kb = rendered
    await cb.message.reply(txt, reply_markup=kb, parse_mode="HTML")
    await cb.answer()


@music_router.callback_query(F.data.startswith("mus:pick:"))
async def cb_music_pick(cb: CallbackQuery):
    parts = (cb.data or "").split(":")
    if len(parts) < 4 or not cb.message:
        return
    sid = parts[2]
    try:
        idx = int(parts[3])
    except ValueError:
        return
    item = MUSIC_SEARCH_CACHE.get(sid)
    if not item:
        await cb.answer("⚠️ Список треков устарел, поищи заново.", show_alert=True)
        return
    tracks = item.get("tracks") or []
    if idx < 0 or idx >= len(tracks):
        await cb.answer("⚠️ Трек не найден.", show_alert=True)
        return
    await cb.answer("⏳ Качаю выбранный трек...")
    await download_and_send_track(cb.message, tracks[idx], sid=sid)


@music_router.callback_query(F.data.startswith("mus:src:"))
async def cb_music_src(cb: CallbackQuery):
    parts = (cb.data or "").split(":")
    if len(parts) < 4 or not cb.message:
        return
    sid, new_src = parts[2], parts[3]
    item = MUSIC_SEARCH_CACHE.get(sid)
    if not item:
        await cb.answer("⚠️ Список треков устарел, поищи заново.", show_alert=True)
        return
    await cb.answer("🔍 Ищу на другой платформе...")
    tracks, err = await search_tracks(item["query"], source=new_src)
    if not tracks:
        await cb.message.reply(f"❌ Не найдено: {_esc(err)}")
        return
    item["source"] = new_src
    item["tracks"] = tracks
    item["ts"] = time.time()
    rendered = render_picker_page(sid, 0)
    if rendered:
        txt, kb = rendered
        await cb.message.edit_text(txt, reply_markup=kb, parse_mode="HTML")
