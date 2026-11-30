import os
from os import getenv
from dotenv import load_dotenv

load_dotenv()


def _list_env(name: str) -> list[str]:
    """Split an env var into a clean list (space or comma separated)."""
    raw = (getenv(name) or "").replace(",", " ")
    return [item.strip() for item in raw.split() if item.strip()]


def _asset(env_name: str, local_path: str, fallback_url: str) -> str:
    """
    Prefer a local bundled asset (works even when image hosts are blocked),
    but still allow the user to override it with an env variable.
    """
    value = (getenv(env_name) or "").strip()
    if value:
        return value
    if os.path.exists(local_path):
        return local_path
    return fallback_url


class Config:
    def __init__(self):
        self.API_ID = int(getenv("API_ID", 0))
        self.API_HASH = getenv("API_HASH")

        self.BOT_TOKEN = getenv("BOT_TOKEN")
        self.MONGO_URL = getenv("MONGO_URL")

        self.LOGGER_ID = int(getenv("LOGGER_ID", 0))
        self.OWNER_ID = int(getenv("OWNER_ID", 0))

        self.DURATION_LIMIT = int(getenv("DURATION_LIMIT", 60)) * 60
        self.QUEUE_LIMIT = int(getenv("QUEUE_LIMIT", 20))
        self.PLAYLIST_LIMIT = int(getenv("PLAYLIST_LIMIT", 20))

        self.SESSION1 = getenv("SESSION", None)
        self.SESSION2 = getenv("SESSION2", None)
        self.SESSION3 = getenv("SESSION3", None)

        self.SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL", "https://t.me/fallenx")
        self.SUPPORT_CHAT = getenv("SUPPORT_CHAT", "https://t.me/DevilsHeavenMF")

        self.AUTO_LEAVE: bool = getenv("AUTO_LEAVE", "False").lower() == "true"
        self.AUTO_END: bool = getenv("AUTO_END", "False").lower() == "true"

        self.THUMB_GEN: bool = getenv("THUMB_GEN", "True").lower() == "true"
        self.VIDEO_PLAY: bool = getenv("VIDEO_PLAY", "True").lower() == "true"

        self.LANG_CODE = getenv("LANG_CODE", "en")

        # Cookies can be supplied in three ways (all optional):
        #   COOKIES_URL     -> one or more direct links to a Netscape cookies.txt
        #                      (batbin.me, pastebin raw, gist raw, any direct link)
        #   COOKIES_FILE    -> path to a local Netscape cookies.txt
        #   COOKIES_CONTENT -> raw Netscape cookie text or its base64 encoding
        self.COOKIES_URL = [
            url for url in _list_env("COOKIES_URL")
            if url.startswith(("http://", "https://"))
        ]
        self.COOKIES_FILE = (getenv("COOKIES_FILE") or "").strip() or None
        self.COOKIES_CONTENT = (getenv("COOKIES_CONTENT") or "").strip() or None

        # Local assets are bundled with the repo so the bot keeps working even
        # when catbox.moe / te.legra.ph are blocked by the hosting provider.
        self.DEFAULT_THUMB = _asset(
            "DEFAULT_THUMB",
            "assets/default_thumb.jpg",
            "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
        )
        self.PING_IMG = _asset(
            "PING_IMG",
            "assets/ping.jpg",
            "https://files.catbox.moe/haagg2.png",
        )
        self.START_IMG = _asset(
            "START_IMG",
            "assets/start.jpg",
            "https://files.catbox.moe/zvziwk.jpg",
        )

    def check(self):
        missing = [
            var
            for var in ["API_ID", "API_HASH", "BOT_TOKEN", "MONGO_URL", "LOGGER_ID", "OWNER_ID", "SESSION1"]
            if not getattr(self, var)
        ]
        if missing:
            raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
