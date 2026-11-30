# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import re
import glob
import base64
import random
import shutil
import asyncio
import platform
import zipfile
import urllib.request
import aiohttp
import yt_dlp
from pathlib import Path

from py_yt import Playlist, VideosSearch

from anony import config, logger
from anony.helpers import Track, utils


DENO_VERSION = os.getenv("DENO_VERSION", "v2.9.8")
DENO_DIR = Path(".deno/bin")


def _deno_target() -> str | None:
    machine = platform.machine().lower()
    system = platform.system().lower()
    if system not in ("linux", "darwin"):
        return None
    arch = {"x86_64": "x86_64", "amd64": "x86_64",
            "aarch64": "aarch64", "arm64": "aarch64"}.get(machine)
    if not arch:
        return None
    return f"{arch}-{'apple-darwin' if system == 'darwin' else 'unknown-linux-gnu'}"


def ensure_deno() -> bool:
    """
    Make sure a JS runtime exists for yt-dlp's nsig/n challenges.

    Without one, YouTube returns formats with no URL and yt-dlp raises
    "Requested format is not available". Hosting providers that ignore the
    Dockerfile (Nixpacks / buildpacks) do not ship deno, so a local copy is
    installed on first boot and prepended to PATH.
    """
    if shutil.which("deno"):
        return True

    exe = DENO_DIR / "deno"
    if exe.exists():
        os.chmod(exe, 0o755)
        os.environ["PATH"] = f"{DENO_DIR.resolve()}{os.pathsep}{os.environ.get('PATH', '')}"
        if shutil.which("deno"):
            logger.info("Using previously installed local deno.")
            return True

    target = _deno_target()
    if not target:
        logger.warning(
            "Cannot auto-install deno on %s/%s; YouTube downloads may fail.",
            platform.system(), platform.machine(),
        )
        return False

    url = (
        f"https://github.com/denoland/deno/releases/download/{DENO_VERSION}"
        f"/deno-{target}.zip"
    )
    try:
        DENO_DIR.mkdir(parents=True, exist_ok=True)
        archive = DENO_DIR / "deno.zip"
        logger.info("Installing deno %s for YouTube challenge solving...", DENO_VERSION)
        with urllib.request.urlopen(url, timeout=120) as resp, open(archive, "wb") as out:
            shutil.copyfileobj(resp, out)
        with zipfile.ZipFile(archive) as zf:
            zf.extract("deno", DENO_DIR)
        archive.unlink(missing_ok=True)
        os.chmod(exe, 0o755)
        os.environ["PATH"] = f"{DENO_DIR.resolve()}{os.pathsep}{os.environ.get('PATH', '')}"
        ok = shutil.which("deno") is not None
        logger.info("Deno installed at %s (%s).", exe, "ok" if ok else "failed")
        return ok
    except Exception as ex:
        logger.warning("Automatic deno install failed: %s", ex)
        return False


class DummyLogger:
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


class YouTube:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.cookies = []
        self.checked = False
        self.cookie_dir = "anony/cookies"
        self.warned = False
        logger.info(
            "yt-dlp %s | JS runtime: deno %s",
            yt_dlp.version.__version__,
            "found" if shutil.which("deno") else "MISSING (downloads may fail)",
        )
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?"
        )
        self.iregex = re.compile(
            r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)"
            r"(?!/(watch\?v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11}"
            r"|playlist\?list=PL[A-Za-z0-9_-]+|[A-Za-z0-9_-]{11}))\S*"
        )

    # ------------------------------------------------------------------ #
    # Cookies
    # ------------------------------------------------------------------ #
    def _has_deno(self) -> bool:
        return ensure_deno()

    def _valid_cookie_file(self, path: str) -> bool:
        try:
            if not os.path.isfile(path) or os.path.getsize(path) < 50:
                return False
            with open(path, "r", encoding="utf-8", errors="ignore") as file:
                head = file.read(8192)
            return (
                "netscape" in head.lower()
                or ".youtube.com\t" in head
                or "youtube.com\t" in head
            )
        except OSError:
            return False

    def _write_cookie_content(self) -> None:
        """Support COOKIES_CONTENT (raw Netscape text or base64)."""
        raw = config.COOKIES_CONTENT
        if not raw:
            return
        path = os.path.join(self.cookie_dir, "env_cookies.txt")
        if os.path.exists(path) and self._valid_cookie_file(path):
            return
        try:
            data = raw
            if "youtube.com" not in data:
                try:
                    data = base64.b64decode(raw).decode("utf-8", "ignore")
                except Exception:
                    pass
            if "youtube.com" not in data:
                logger.warning("COOKIES_CONTENT does not look like a cookies file.")
                return
            os.makedirs(self.cookie_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as file:
                file.write(data)
            logger.info("Cookies loaded from COOKIES_CONTENT.")
        except Exception as ex:
            logger.warning("Failed to load COOKIES_CONTENT: %s", ex)

    def get_cookies(self) -> str | None:
        if not self.checked:
            os.makedirs(self.cookie_dir, exist_ok=True)
            self._write_cookie_content()

            if config.COOKIES_FILE and self._valid_cookie_file(config.COOKIES_FILE):
                self.cookies.append(config.COOKIES_FILE)
            elif config.COOKIES_FILE:
                logger.warning("COOKIES_FILE is set but invalid/missing: %s", config.COOKIES_FILE)

            for file in sorted(os.listdir(self.cookie_dir)):
                if not file.endswith(".txt"):
                    continue
                path = os.path.join(self.cookie_dir, file)
                if path not in self.cookies and self._valid_cookie_file(path):
                    self.cookies.append(path)
            self.checked = True

        if not self.cookies:
            if not self.warned:
                self.warned = True
                logger.warning(
                    "Cookies are missing; YouTube downloads might fail. "
                    "Set COOKIES_URL, COOKIES_FILE or COOKIES_CONTENT."
                )
            return None
        return random.choice(self.cookies)

    async def save_cookies(self, urls: list[str]) -> None:
        """Download cookies from any direct link (batbin, pastebin raw, gist...)."""
        if not urls:
            return
        os.makedirs(self.cookie_dir, exist_ok=True)
        logger.info("Saving cookies from urls...")
        timeout = aiohttp.ClientTimeout(total=45)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for url in urls:
                try:
                    link = url
                    if "batbin.me" in url and "/raw/" not in url:
                        name = url.rstrip("/").split("/")[-1]
                        link = f"https://batbin.me/raw/{name}"
                    async with session.get(link, allow_redirects=True) as resp:
                        resp.raise_for_status()
                        data = await resp.read()

                    text = data.decode("utf-8", "ignore")
                    if "youtube.com" not in text:
                        logger.warning("Cookies from %s look invalid; skipping.", url)
                        continue

                    name = re.sub(
                        r"[^A-Za-z0-9_.-]",
                        "_",
                        url.rstrip("/").split("/")[-1] or "cookies",
                    )
                    if not name.endswith(".txt"):
                        name += ".txt"
                    path = os.path.join(self.cookie_dir, name)
                    with open(path, "wb") as file:
                        file.write(data)

                    self.cookies = [c for c in self.cookies if c != path]
                    self.cookies.append(path)
                    self.checked = True
                    logger.info("Cookies saved: %s", path)
                except Exception as ex:
                    logger.warning("Failed to fetch cookies from %s: %s", url, ex)
        if self.cookies:
            logger.info("Cookies ready (%s file(s)).", len(self.cookies))
        else:
            logger.warning("No valid cookies could be saved; downloads may fail.")

    # ------------------------------------------------------------------ #
    # URL helpers
    # ------------------------------------------------------------------ #
    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def invalid(self, url: str) -> bool:
        return bool(re.match(self.iregex, url))

    # ------------------------------------------------------------------ #
    # Search
    # ------------------------------------------------------------------ #
    @staticmethod
    def _thumb_from(data: dict) -> str | None:
        thumbs = data.get("thumbnails") or []
        if thumbs:
            url = thumbs[-1].get("url")
            if url:
                return url.split("?")[0]
        vid = data.get("id")
        return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None

    async def _search_ytdlp(self, query: str) -> dict | None:
        """Fallback search using yt-dlp when py-yt fails."""
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "extract_flat": True,
            "default_search": "ytsearch1",
            "nocheckcertificate": True,
            "logger": DummyLogger(),
        }
        cookie = self.get_cookies()
        if cookie:
            opts["cookiefile"] = cookie

        def _run():
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch1:{query}", download=False)
                entries = (info or {}).get("entries") or []
                return entries[0] if entries else None

        try:
            return await asyncio.to_thread(_run)
        except Exception as ex:
            logger.warning("yt-dlp search failed: %s", ex)
            return None

    async def search(self, query: str, m_id: int, video: bool = False) -> Track | None:
        data = None
        try:
            _search = VideosSearch(query, limit=1, with_live=False)
            results = await _search.next()
            if results and results.get("result"):
                data = results["result"][0]
        except Exception as ex:
            logger.warning("py-yt search failed: %s", ex)

        if not data:
            data = await self._search_ytdlp(query)
        if not data:
            return None

        vid = data.get("id")
        if not vid:
            return None
        duration = data.get("duration") or "0:00"
        channel = data.get("channel") or {}
        channel_name = (
            channel.get("name") if isinstance(channel, dict) else channel
        ) or data.get("uploader") or "Unknown"

        return Track(
            id=vid,
            channel_name=channel_name,
            duration=duration,
            duration_sec=utils.to_seconds(duration),
            message_id=m_id,
            title=(data.get("title") or "Unknown")[:25],
            thumbnail=self._thumb_from(data),
            url=data.get("link") or data.get("webpage_url") or self.base + vid,
            view_count=(data.get("viewCount") or {}).get("short")
            if isinstance(data.get("viewCount"), dict)
            else data.get("view_count"),
            video=video,
        )

    async def playlist(self, limit: int, user: str, url: str, video: bool) -> list[Track | None]:
        tracks = []
        try:
            plist = await Playlist.get(url)
            for data in (plist.get("videos") or [])[:limit]:
                vid = data.get("id")
                if not vid:
                    continue
                duration = data.get("duration") or "0:00"
                channel = data.get("channel") or {}
                track = Track(
                    id=vid,
                    channel_name=(
                        channel.get("name") if isinstance(channel, dict) else channel
                    ) or "Unknown",
                    duration=duration,
                    duration_sec=utils.to_seconds(duration),
                    title=(data.get("title") or "Unknown")[:25],
                    thumbnail=self._thumb_from(data),
                    url=(data.get("link") or self.base + vid).split("&list=")[0],
                    user=user,
                    view_count="",
                    video=video,
                )
                tracks.append(track)
        except Exception as ex:
            logger.warning("Playlist fetch failed: %s", ex)
        return tracks

    # ------------------------------------------------------------------ #
    # Download
    # ------------------------------------------------------------------ #
    def _find_downloaded(self, video_id: str, video: bool = False) -> str | None:
        if not video_id:
            return None

        if video:
            exts = ["mp4", "mkv"]
            patterns = [f"downloads/{video_id}_v.*"]
        else:
            exts = ["webm", "m4a", "opus", "mp3", "ogg"]
            patterns = [f"downloads/{video_id}.*"]

        for ext in exts:
            path = f"downloads/{video_id}{'_v' if video else ''}.{ext}"
            if os.path.exists(path) and os.path.getsize(path) > 0:
                return path

        matches = []
        for pattern in patterns:
            matches.extend(glob.glob(pattern))
        matches.sort(key=os.path.getmtime, reverse=True)
        for match in matches:
            if match.endswith((".part", ".ytdl", ".temp")):
                continue
            if "_v." not in match and video:
                continue
            if os.path.getsize(match) > 0:
                return match
        return None

    @staticmethod
    def _cleanup(video_id: str) -> None:
        for match in glob.glob(f"downloads/{video_id}*.*"):
            if match.endswith((".part", ".ytdl", ".temp")):
                try:
                    os.remove(match)
                except OSError:
                    pass

    def _run_download(self, url: str, opts: dict) -> str | None:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                return None
            if info.get("entries"):
                info = next((e for e in info["entries"] if e), None)
            if not info:
                return None

            for download in info.get("requested_downloads") or []:
                path = download.get("filepath")
                if path and os.path.exists(path) and os.path.getsize(path) > 0:
                    return path

            try:
                path = ydl.prepare_filename(info)
            except Exception:
                path = None
            if path and os.path.exists(path) and os.path.getsize(path) > 0:
                return path

            return self._find_downloaded(
                info.get("id") or "",
                video=info.get("vcodec") not in (None, "none"),
            )

    async def download(self, video_id: str, video: bool = False) -> str | None:
        if not video_id:
            return None
        os.makedirs("downloads", exist_ok=True)

        existing = self._find_downloaded(video_id, video=video)
        if existing:
            return existing

        url = self.base + video_id
        cookie = self.get_cookies()

        base_opts = {
            "outtmpl": "downloads/%(id)s_v.%(ext)s" if video else "downloads/%(id)s.%(ext)s",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "geo_bypass": True,
            "overwrites": False,
            "logger": DummyLogger(),
            "nocheckcertificate": True,
            "retries": 3,
            "fragment_retries": 5,
            "extractor_retries": 2,
            "socket_timeout": 30,
            "concurrent_fragment_downloads": 4,
            "noprogress": True,
        }
        # Same cookiefile is reused for every attempt (never dropped).
        if cookie:
            base_opts["cookiefile"] = cookie

        # yt-dlp needs a JS runtime (deno/node/bun/quickjs) to solve YouTube's
        # nsig / n challenges. Without it formats come back URL-less and yt-dlp
        # raises "Requested format is not available".
        if self._has_deno():
            base_opts["remote_components"] = ["ejs:github"]
        else:
            logger.warning(
                "No JS runtime (deno) available; YouTube nsig/n challenges "
                "cannot be solved and formats may be missing."
            )

        if video:
            # Format fallbacks, always ending with plain "best".
            fmt = (
                "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=720]+bestaudio/"
                "bestvideo+bestaudio/best[height<=720]/best"
            )
            extra = {"merge_output_format": "mp4"}
        else:
            # Some accounts get only muxed (progressive) formats; prefer the
            # smallest muxed stream over a full 1080p file, still ending in "best".
            fmt = (
                "bestaudio[acodec=opus]/bestaudio[ext=m4a]/"
                "bestaudio/best[height<=360]/best"
            )
            extra = {}

        # One player_client per attempt, in this order.
        clients = ["tv", "web_safari", "mweb", "web_embedded"]

        async def _attempt_all(round_no: int) -> str | None:
            for index, client in enumerate(clients, start=1):
                opts = {
                    **base_opts,
                    **extra,
                    "format": fmt,
                    "extractor_args": {"youtube": {"player_client": [client]}},
                }
                try:
                    path = await asyncio.to_thread(self._run_download, url, opts)
                    if path:
                        logger.info(
                            "Downloaded %s via player_client=%s -> %s",
                            video_id, client, path,
                        )
                        return path
                    logger.warning(
                        "Download attempt %s/%s (round %s) for %s "
                        "(player_client=%s) produced no file.",
                        index, len(clients), round_no, video_id, client,
                    )
                except yt_dlp.utils.DownloadError as ex:
                    logger.warning(
                        "Download attempt %s/%s (round %s) for %s "
                        "(player_client=%s) failed: %s",
                        index, len(clients), round_no, video_id, client,
                        str(ex).strip().replace("\n", " | ")[:500],
                    )
                except Exception as ex:
                    logger.warning(
                        "Download attempt %s/%s (round %s) for %s "
                        "(player_client=%s) error: %s: %s",
                        index, len(clients), round_no, video_id, client,
                        type(ex).__name__,
                        str(ex).strip().replace("\n", " | ")[:500],
                    )
                self._cleanup(video_id)
            return None

        path = await _attempt_all(1)
        if path:
            return path

        # Cookies may simply be stale. Refresh them once and try again.
        if config.COOKIES_URL:
            logger.info("Refreshing cookies and retrying %s once...", video_id)
            try:
                await self.save_cookies(config.COOKIES_URL)
                fresh = self.get_cookies()
                if fresh:
                    base_opts["cookiefile"] = fresh
            except Exception as ex:
                logger.warning("Cookie refresh failed: %s", ex)
            path = await _attempt_all(2)
            if path:
                return path

        logger.error(
            "All download attempts failed for %s (tried player_client=%s).",
            video_id, ", ".join(clients),
        )
        return None
