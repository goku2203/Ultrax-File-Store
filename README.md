# ⚡ UltraFileStoreBot v2.1 Pro

Clean, ultra-fast, modular Telegram File Store Bot with **dedicated `script.py`**, **Full Auto-Delete Suite**, **Silent User Mode**, **Force-Sub Banner Image**, **Log Channel Startup Alerts** & **100% live `/settings` control**.

## ✨ What's New in v2.1 Pro
- **📝 Custom `script.py`:** Edit all bot texts, button labels, About/Help/Admin pages & Log messages in one clean file.
- **🔇 Silent User Mode (Default ON):** Users only see the clean `/start` page (**My Plan, About, Help, Admin**) — zero unwanted replies/reactions on random messages, links, files, or commands (toggleable in `/settings`).
- **🖼️ Force-Sub Banner Image + Auto-Delete on Join:** Set a custom Force-Sub photo in `/settings` — once the user joins or requests, the Force-Sub prompt vanishes automatically!
- **⏱️ Full Auto-Delete Control Panel:**
  - Files & Warning Notice Auto-Delete
  - **Verification Success Auto-Delete** (with live ON/OFF & timer)
  - **Force-Sub Prompt Auto-Delete on Join**
  - **Settings Prompts + Admin Sent Input/ID Auto-Delete** (updates panel in-place with zero chat clutter!)
  - **Batch/Template & Temp Notice Auto-Delete**
- **📋 Log Channel + Render Startup Alert:** Sends **"🚀 Bot Started Successfully!"** to `LOG_CHANNEL_ID` on every Render deploy/restart, plus New User, VIP Pro, Ban & Broadcast logs.
- **⬅️ Admin Back Button:** Smooth in-place `⬅️ Back` button from Settings/Batch/Stats back to Admin `/start` (works on both Start Photo & Text!).

## 🚀 Render Deploy
1. Push this project to GitHub.
2. Create a **Web Service** on Render -> Build: `pip install -r requirements.txt`, Start: `python3 bot.py`.
3. Add Env Vars: `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `DB_CHANNEL_ID`, `LOG_CHANNEL_ID`, `MONGO_URI`.
4. Send `/settings` to your bot and customize everything live!
