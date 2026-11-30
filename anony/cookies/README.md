<p align="center">
    <b>Fixing "Download failed" — YouTube cookies</b>
</p>

<p align="center">
    YouTube blocks datacenter IPs (Heroku, Render, VPS, etc.) with
    <i>"Sign in to confirm you're not a bot"</i>. Adding cookies fixes it.
</p>

<p align="center">
    Export your YouTube cookies in <b>Netscape format</b> (use the
    "Get cookies.txt LOCALLY" browser extension), then use <b>any one</b> of:
</p>

1. **COOKIES_URL** — upload the file to batbin.me / pastebin (raw) / gist (raw)
   and put the direct link in the env variable. Multiple links are separated
   by a space.
2. **COOKIES_FILE** — put `cookies.txt` in this folder and set
   `COOKIES_FILE=anony/cookies/cookies.txt`.
3. **COOKIES_CONTENT** — paste the raw cookie text (or its base64) directly in
   the env variable. Best for Heroku/Render where file uploads are painful.

> `*.txt` files in this folder are git-ignored, so your cookies are never
> pushed to GitHub. Never commit cookies to a public repository.
