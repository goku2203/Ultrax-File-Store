# ⚡ UltraFileStoreBot v2.0 Pro

Clean, ultra-fast, modular Telegram File Store Bot built from scratch with **100% live `/settings` control**.

## ✨ Key Features
- **Instant Auto-Link + 1-Tap Copy Buttons:** Send any file or link -> get an instant shareable link with native `📋 Copy Link` button.
- **Fast Single & Batch (`/batch`):** Channel Range Batch (100+ files in 1s) & Multi-File Upload Batch.
- **Normal + Join-Request Force-Sub:** Toggle any FSub channel between `Normal` and `Req-Join 🚪` live inside `/settings`!
- **VIP / Premium Users (`/addpro`, `/delpro`, `/prolist`, `/myplan`):** VIP users automatically bypass URL shortener / verification.
- **Movie / Quality Template Builder (`/post`):** Build ready-to-forward `480p / 720p / 1080p / 4K` posts with poster & auto-shortened links.
- **URL Shortener (Direct + Verify Modes):** Built-in LRU cache + live API tester.
- **Auto-Delete Controls:** Custom timer, warning text, post-delete message & automatic `♻️ Get Files Again` button.
- **DB Channel Auto-Button:** Automatically attach `📥 Get File` buttons to posts dropped in your DB channel.
- **Moderation & Pin Broadcast:** `/ban`, `/unban`, `/banlist`, `/broadcast`, `/pbroadcast`.
- **Hybrid Database:** MongoDB (recommended on Render) with automatic SQLite fallback + 0ms RAM settings cache.

## 📁 Folder Structure
- `bot.py`, `config.py`, `web_server.py`
- `helper/database.py`, `helper/utils.py`
- `plugins/delivery.py`, `plugins/settings.py`, `plugins/join_request.py`, `plugins/pro_users.py`, `plugins/channel_post.py`, `plugins/batch.py`, `plugins/template.py`, `plugins/autolink.py`, `plugins/start.py`, `plugins/admin.py`

## 🚀 Render Deploy
1. Push this project to GitHub.
2. Create a **Web Service** on Render -> Build: `pip install -r requirements.txt`, Start: `python3 bot.py`.
3. Add Env Vars: `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `DB_CHANNEL_ID`, `MONGO_URI`.
4. Send `/settings` to your bot and customize everything live!
