# TG Media Downloader Bot

Fast Telegram bot for downloading **videos, photos, slideshows, and MP3 playlists** from YouTube, TikTok, Instagram, Facebook, Pinterest, etc.

*[Українська версія нижче](#-українська-версія)*

## Features
- **Auto-detection (Photo vs Video vs Playlist):**
  - Sends photos/carousels/slideshows immediately without extra menus (including YouTube Community `/post/...` and TikTok `/photo/...` with audio reply).
  - Video links offer quality selection: `Best (MP4)`, `720p (MP4)`, or `Audio (MP3)`.
  - Playlists offer track count selection (`10`, `25`, `50`, `65`, `100`, `All`) and **stream batches of 10 tracks** directly while downloading, with embedded cover art and metadata.
- **RAM-first Downloading:** Downloads to `/dev/shm` (RAM) when enough free memory is available and deletes immediately after sending to reduce SSD wear.
- **Smart Cache:** Normalized URL caching with automatic 50 GB disk cap cleanup (LRU-style by last access).
- **2 GB File Limit Support:** Optional local `telegram-bot-api` Docker setup (`docker-compose.yml`), plus automatic `ffmpeg` compression fallback if using the standard 50 MB Bot API.
- **Access Tiers:** Admin (`/trust`, `/untrust`, `/trusted`) and trusted users have no duration/size limits; public users are limited to 12 hours / 2 GB.

## Quick Start
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Edit .env with your BOT_TOKEN and ALLOWED_USER_ID
.venv/bin/python3 bot.py
```

*(Optional) Enable 2 GB uploads via local Bot API:*
```bash
# Set TELEGRAM_API_ID, TELEGRAM_API_HASH, LOCAL_BOT_API_URL=http://127.0.0.1:8081 in .env
docker compose up -d
```

---

## 🇺🇦 Українська версія

Швидкий Telegram-бот для завантаження **відео, фото, слайдшоу та плейлистів у MP3** з YouTube, TikTok, Instagram, Facebook, Pinterest тощо.

### Можливості
- **Автовизначення контенту:** фото, каруселі та YouTube Community-пости (`/post/...`) завантажуються одразу; до TikTok-слайдшоу звук надсилається відповіддю (reply) на фото.
- **Плейлисти в MP3:** вибір кількості треків (`10 / 25 / 50 / 65 / 100 / Усі`), обкладинки та теги, відправка пачками по 10 треків **одразу під час завантаження**.
- **Завантаження в ОЗУ (`/dev/shm`):** економить ресурс SSD, автоматично очищаючись після відправки.
- **До 2 ГБ без стиснення:** підтримка локального `telegram-bot-api` у Docker (або авто-стиснення через `ffmpeg` для стандартного ліміту 50 МБ).
