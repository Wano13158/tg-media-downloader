# 📥 TG Media Downloader Bot

> **[🇺🇦 Українська версія (Ukrainian)](README.uk.md)** · **[🇷🇺 Русская версия (Russian)](README.ru.md)**

Fast asynchronous Telegram bot (**aiogram 3**) for downloading **videos, photos, slideshows, and MP3 playlists** from YouTube, TikTok, Instagram, Facebook, Pinterest, and more.

---

## ✨ Key Features

- **Smart Auto-Detection:**
  - **Photos, carousels & posts** (including YouTube Community `/post/...`, TikTok `/photo/...`, Pinterest, and direct image URLs) download immediately without extra menus.
  - For TikTok photo slideshows with music, the audio track is sent as a **reply directly to the photo**.
  - **Videos** offer quality selection: `Best (MP4)`, `720p (MP4)`, or `Audio (MP3)`.
  - **TikTok Bypass:** Automatic fallback to `gallery-dl` and `tikwm.com` API (handles `Region locked` posts).
- **MP3 Playlists (Live Batch Streaming):**
  - Choose track count: `10`, `25`, `50`, `65`, `100`, or `All` (also supports YouTube Mix `RD...`).
  - Embeds cover art and metadata (`--embed-thumbnail --add-metadata`).
  - Streams batches of **10 tracks as they finish downloading** with live progress updates and frees RAM immediately.
- **RAM-First Downloading (`/dev/shm`):**
  - Checks available memory before downloading; stores files in `/dev/shm` and deletes them right after sending to minimize SSD wear.
- **Normalized URL Caching & 50 GB Cap:**
  - Strips tracking parameters (`?si=`, `fbclid`, `utm_*`) and normalizes `youtu.be` / `/shorts/` / `/post/`.
  - Auto-cleanup triggers only when disk cache exceeds **50 GB** (LRU eviction).
- **Up to 2 GB File Limit:**
  - Includes `docker-compose.yml` for a local `telegram-bot-api` server (raises Telegram limit from 50 MB to **2 GB**), with automatic `ffmpeg` compression fallback otherwise.
- **Access Tiers:**
  - Admin (`/trust`, `/untrust`, `/trusted`) and trusted users have no duration/size limits; public users are capped at **12 hours / 2 GB**.

---

## 🚀 Quick Start

```bash
git clone https://github.com/Wano13158/tg-media-downloader.git
cd tg-media-downloader
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Edit .env with BOT_TOKEN and ALLOWED_USER_ID
.venv/bin/python3 bot.py
```

*(Optional) Enable 2 GB uploads via local Bot API:*
```bash
# Set TELEGRAM_API_ID, TELEGRAM_API_HASH, LOCAL_BOT_API_URL=http://127.0.0.1:8081 in .env
docker compose up -d
```

---
> 🌐 **[Перейти до українського опису →](README.uk.md)**
