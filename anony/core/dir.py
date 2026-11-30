# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import shutil
from pathlib import Path

from anony import logger


def ensure_dirs():
    """
    Ensure that the necessary directories exist.

    ffmpeg is mandatory (streaming + merging), while deno is optional: it is
    only used by yt-dlp for YouTube's JS challenges. Missing deno should not
    stop the bot from booting.
    """
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg must be installed and accessible in the system PATH.")

    if not shutil.which("deno"):
        logger.warning(
            "Deno not found. YouTube downloads may fail on some videos; "
            "install deno or set COOKIES_URL/COOKIES_FILE."
        )

    for dir in ["cache", "downloads"]:
        Path(dir).mkdir(parents=True, exist_ok=True)
    logger.info("Cache directories updated.")
