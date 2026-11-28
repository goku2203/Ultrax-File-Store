# ⚡ Ultra-Fast Customizable Telegram File Store Bot

Modular, production-ready Telegram File Store Bot with **100% live /settings customization**, automatic link generation, fast single/batch delivery, URL shortener (Direct & Verify modes), auto-delete controls, and a Movie/File Quality Template Builder (`480p`, `720p`, `1080p`, etc.).

## 📁 Modular Structure
- `bot.py` — Main launcher & plugin loader
- `config.py` — Env vars & default settings
- `database.py` — Async MongoDB + SQLite fallback + RAM cache
- `utils.py` — Shortener, Force-Sub, Auto-Delete & link helpers
- `web_server.py` — Keep-alive server (Render/Koyeb)
- `plugins/delivery.py` — Fast single & batch delivery engine
- `plugins/settings.py` — Full live `/settings` control panel
- `plugins/batch.py` — `/batch` (Range & Multi-file upload)
- `plugins/template.py` — `/post` quality template builder
- `plugins/autolink.py` — Automatic instant link on any file send
- `plugins/start.py` — `/start`, `/help`, `/ping`, `/cancel`
- `plugins/admin.py` — `/stats`, `/broadcast`

## 🚀 Quick Deploy
1. Upload this folder to your **GitHub Repository**.
2. Set Environment Variables (`API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `DB_CHANNEL_ID`, optional `MONGO_URI`).
3. Make the bot **Admin** in your `DB_CHANNEL_ID`.
4. Deploy on **Render / Koyeb / Railway / Heroku / VPS** (`python3 bot.py`).
5. Send `/settings` to customize everything live!
