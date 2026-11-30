# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import asyncio
import aiohttp
from PIL import (Image, ImageDraw, ImageEnhance,
                 ImageFilter, ImageFont, ImageOps)

from anony import config, logger
from anony.helpers import Track


class Thumbnail:
    def __init__(self):
        self.rect = (914, 514)
        self.fill = (255, 255, 255)
        self.muted = (190, 190, 190)
        self.font1 = ImageFont.truetype("anony/helpers/Raleway-Bold.ttf", 34)
        self.font2 = ImageFont.truetype("anony/helpers/Inter-Light.ttf", 28)
        self.session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        timeout = aiohttp.ClientTimeout(total=20)
        self.session = aiohttp.ClientSession(timeout=timeout)

    async def close(self) -> None:
        if self.session:
            await self.session.close()

    async def save_thumb(self, output_path: str, url: str) -> bool:
        """Download an image, retrying once. Returns True on success."""
        if not url:
            return False
        if self.session is None or self.session.closed:
            await self.start()
        for attempt in range(2):
            try:
                async with self.session.get(url) as resp:
                    if resp.status != 200:
                        logger.warning("Thumbnail HTTP %s for %s", resp.status, url)
                    else:
                        data = await resp.read()
                        if len(data) > 500:
                            with open(output_path, "wb") as file:
                                file.write(data)
                            return True
            except Exception as ex:
                logger.warning("Thumbnail fetch failed (%s): %s", url, ex)
            await asyncio.sleep(1)
        return False

    async def _local_default(self) -> str | None:
        """Return a usable local fallback thumbnail (never a dead URL)."""
        path = config.DEFAULT_THUMB
        if path and os.path.exists(path):
            return path
        if path and path.startswith("http"):
            output = "cache/default_thumb.jpg"
            if os.path.exists(output) and os.path.getsize(output) > 500:
                return output
            if await self.save_thumb(output, path):
                return output
        return None

    async def generate(self, song: Track, size=(1280, 720)) -> str | None:
        temp = f"cache/temp_{song.id}.jpg"
        output = f"cache/{song.id}.png"
        try:
            if os.path.exists(output) and os.path.getsize(output) > 500:
                return output

            url = song.thumbnail or f"https://i.ytimg.com/vi/{song.id}/hqdefault.jpg"
            if not await self.save_thumb(temp, url):
                # hqdefault is almost always available even when the search
                # result returns a broken / expiring thumbnail URL.
                if not await self.save_thumb(
                    temp, f"https://i.ytimg.com/vi/{song.id}/hqdefault.jpg"
                ):
                    return await self._local_default()

            thumb = ImageOps.exif_transpose(Image.open(temp)).convert("RGB")
            thumb = ImageOps.fit(thumb, size, method=Image.LANCZOS)
            blur = thumb.filter(ImageFilter.GaussianBlur(25))
            image = ImageEnhance.Brightness(blur).enhance(0.40)

            _rect = ImageOps.fit(
                thumb, self.rect,
                method=Image.LANCZOS, centering=(0.5, 0.5),
            )
            mask = Image.new("L", self.rect, 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                (0, 0, self.rect[0], self.rect[1]),
                radius=15,
                fill=255,
            )
            _rect.putalpha(mask)
            image.paste(_rect, (183, 30), _rect)

            draw = ImageDraw.Draw(image)
            channel = (song.channel_name or "Unknown")[:25]
            views = song.view_count or ""
            meta = f"{channel} | {views}" if views else channel
            draw.text((50, 558), meta, font=self.font2, fill=self.muted)

            title = (song.title or "Unknown")[:50]
            draw.text((50, 596), title, font=self.font1, fill=self.fill)

            # Progress bar: played part + remaining part, right aligned duration.
            draw.text((40, 648), "0:01", font=self.font1, fill=self.fill)
            draw.line([(140, 668), (1160, 668)], fill=(120, 120, 120), width=5)
            draw.line([(140, 668), (160, 668)], fill=self.fill, width=5)

            duration = song.duration or "0:00"
            dur_width = draw.textlength(duration, font=self.font1)
            draw.text((1230 - dur_width, 648), duration, font=self.font1, fill=self.fill)

            image.save(output, "PNG")
            try:
                os.remove(temp)
            except OSError:
                pass
            return output
        except Exception as ex:
            logger.warning("Thumbnail generation failed for %s: %s", song.id, ex)
            try:
                if os.path.exists(temp):
                    os.remove(temp)
            except OSError:
                pass
            return await self._local_default()
