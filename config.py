import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID", "0") or 0)

MEDIA_TMP_DIR = Path(os.getenv("MEDIA_TMP_DIR", "./cache")).resolve()
MEDIA_TMP_DIR.mkdir(parents=True, exist_ok=True)

YTDLP_BIN = os.getenv("YTDLP_BIN", "yt-dlp").strip()
GALLERY_DL_BIN = os.getenv("GALLERY_DL_BIN", "gallery-dl").strip()
LOCAL_BOT_API_URL = os.getenv("LOCAL_BOT_API_URL", "").strip().rstrip("/")
