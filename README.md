# ⚡ UltraFileStoreBot v2.2 Pro

Clean, ultra-fast, modular Telegram File Store Bot with **3-Mode URL Shortener**, **Private Channel Batching**, **Silent Auto-Delete**, **Custom `script.py`**, **Auto-Cleaning Post Builder** & **100% live `/settings` control**.

## ✨ What's New in v2.2 Pro
- **🔗 3-Mode URL Shortener (`/settings -> URL Shortener`):**
  1. **Direct Mode:** Shortens every share link directly.
  2. **Per-Link Verify Mode:** Requires verification for every clicked link & **auto-deletes previous verify prompts/messages** automatically!
  3. **Unlimited Pass Verify Mode:** Verify once for X hours of unlimited fast file access.
- **🔇 Silent File Auto-Delete:** Deletes delivered files & warning notice silently when timer finishes — no `Files Deleted!` text or retry button (toggleable in `/settings -> Auto-Delete`).
- **🚫 Custom `/cancel` Message & ON/OFF Toggle:** Customize or completely disable `Active action cancelled.` in `/settings -> Messages & Pages` (+ inline Cancel button on prompts).
- **🎬 Clean Template Builder (`/post`):** Uploaded files for `480p / 720p / 1080p` are auto-deleted from chat right after saving to DB Channel, updating the dashboard in-place.
- **📡 Any Private Channel `/batch`:** Create instant range or multi-file batches from your **DB Channel OR ANY Private Channel** (just forward or paste `t.me/c/...` links; Bot must be Admin there).
- **ℹ️ Clean About Page & Simple Startup Log:** Removed technical Framework/Database lines from User About page; Log Channel gets a crisp 1-line **`✅ Bot Started Successfully!`** on Render deploy/restart.

## 🚀 Render Deploy
1. Push this project to GitHub.
2. Create a **Web Service** on Render -> Build: `pip install -r requirements.txt`, Start: `python3 bot.py`.
3. Add Env Vars: `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `DB_CHANNEL_ID`, `LOG_CHANNEL_ID`, `MONGO_URI`.
4. Send `/settings` to your bot and customize everything live!
