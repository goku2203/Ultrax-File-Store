<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,11,20&height=220&section=header&text=UltraFileStoreBot%20Pro&fontSize=48&fontColor=ffffff&animation=fadeIn&fontAlignY=38&desc=v2.2%20Pro%20%E2%80%A2%20Fast%20%E2%80%A2%20Clean%20%E2%80%A2%20100%25%20Live%20Customizable&descAlignY=60&descSize=18" width="100%" alt="header"/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=3000&pause=800&color=00D8FF&center=true&vCenter=true&multiline=false&width=720&height=60&lines=%E2%9A%A1+Ultra-Fast+Telegram+File+Store+Bot;%F0%9F%94%97+3-Mode+URL+Shortener+%2B+Verify+System;%F0%9F%93%A1+Batch+from+Any+Private+Channel;%F0%9F%94%87+Silent+Auto-Delete+%E2%80%A2+Zero+Clutter;%F0%9F%8E%AC+Auto-Cleaning+Post+Template+Builder;%F0%9F%9B%A0%EF%B8%8F+Control+Everything+Live+via+%2Fsettings" alt="Typing SVG" />
</a>

<br/>

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pyrofork](https://img.shields.io/badge/Pyrofork-2.3.45+-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Version](https://img.shields.io/badge/Version-2.2%20Pro-ff69b4?style=for-the-badge)

<p>
  <a href="#-features">✨ Features</a> •
  <a href="#-whats-new-in-v22-pro">🆕 What's New</a> •
  <a href="#-commands">🤖 Commands</a> •
  <a href="#-deploy">🚀 Deploy</a> •
  <a href="#-environment-variables">🔐 Variables</a> •
  <a href="#-project-structure">📁 Structure</a>
</p>

</div>

---

## 📖 About

**UltraFileStoreBot Pro** is a clean, ultra-fast, **modular Telegram File Store Bot**.
Store files in a private DB Channel, generate shareable deep links, protect them with a URL shortener + verification, and let the bot auto-clean everything — all controlled **live from Telegram** with `/settings`. No redeploy needed for any change. ⚡

---

## ✨ Features

| | Feature | Description |
|---|---|---|
| 🔗 | **3-Mode URL Shortener** | Direct • Per-Link Verify • Unlimited Pass Verify |
| 📡 | **Any Private Channel Batch** | `/batch` from DB Channel **or** any private channel (Bot must be Admin) |
| 🔇 | **Silent Auto-Delete** | Files + warning deleted quietly when timer ends — no "Files Deleted" text |
| 🎬 | **Template Builder** | `/post` builds 480p / 720p / 1080p posts and auto-cleans uploads |
| 💎 | **VIP / Pro Users** | `/addpro` with `7d`, `1mo`, `12h`, `lifetime` durations |
| 📢 | **Force-Sub** | Multi-channel + join-request support, prompt auto-deletes on join |
| 🛡️ | **Protect Content** | Block forwarding / saving of delivered files |
| 📝 | **Custom `script.py`** | Edit every text, emoji & button label in one file (HTML supported) |
| 🚫 | **Custom `/cancel`** | Change the message or turn it OFF completely |
| 🤫 | **Silent User Mode** | Normal users get **zero** replies except `/start` (toggleable) |
| 👑 | **Multi-Admin** | Owner = super-admin, add extra admins live |
| 📣 | **Broadcast** | Normal + pinned broadcast to all users |
| 🚦 | **Ban System** | `/ban`, `/unban`, `/banlist` |
| 💾 | **Dual Database** | MongoDB (recommended) with built-in SQLite fallback |
| 🌐 | **Keep-Alive Server** | Built-in `/health` endpoint for Render / Koyeb / Railway / Heroku |

---

## 🆕 What's New in v2.2 Pro

<details open>
<summary><b>🔗 3-Mode URL Shortener</b> — <code>/settings → URL Shortener</code></summary>

1. **Direct Mode** → Shortens every share link directly.
2. **Per-Link Verify Mode** → Verification for every clicked link, **previous verify prompts are auto-deleted**.
3. **Unlimited Pass Verify Mode** → Verify once, get **X hours** of unlimited fast access.

</details>

<details>
<summary><b>🔇 Silent File Auto-Delete</b></summary>

Delivered files and the warning notice vanish silently when the timer finishes — no `Files Deleted!` text, no retry button. Toggle in `/settings → Auto-Delete`.

</details>

<details>
<summary><b>🚫 Custom /cancel Message & Toggle</b></summary>

Customize or disable `Active action cancelled.` from `/settings → Messages & Pages` (plus an inline **Cancel** button on prompts).

</details>

<details>
<summary><b>🎬 Clean Template Builder (/post)</b></summary>

Files uploaded for `480p / 720p / 1080p` are auto-deleted from chat right after saving to the DB Channel, and the dashboard updates **in-place**.

</details>

<details>
<summary><b>📡 Any Private Channel /batch</b></summary>

Create instant range or multi-file batches from your **DB Channel or ANY private channel** — just forward a post or paste `t.me/c/...` links.

</details>

<details>
<summary><b>ℹ️ Clean About Page & Simple Startup Log</b></summary>

Technical Framework/Database lines removed from the user About page. Log Channel gets one crisp line: **`✅ Bot Started Successfully!`**

</details>

---

## 🤖 Commands

### 👤 User
| Command | What it does |
|---|---|
| `/start` | Start the bot / open shared file links |
| `/help` | Help page |
| `/myplan` | Check your Free / VIP plan & verification status |
| `/ping` | Check bot responsiveness |
| `/cancel` | Cancel the active action |

### 👑 Admin
| Command | What it does |
|---|---|
| `/settings` | **Live control panel** for the whole bot |
| `/genlink` | Generate a link for a single file |
| `/batch` | Create a multi-file / range batch link |
| `/post` or `/template` | Quality-template post builder |
| `/addpro <id> <time>` | Give VIP (e.g. `7d`, `1mo`, `12h`, `lifetime`) |
| `/delpro <id>` | Remove VIP |
| `/prolist` | List all VIP users |
| `/broadcast` / `/pbroadcast` | Broadcast / pinned broadcast |
| `/ban` • `/unban` • `/banlist` | Manage banned users |
| `/stats` | Bot statistics |

---

## 🚀 Deploy

### ☁️ Render (Web Service)

1. Push this project to **GitHub**.
2. Create a **Web Service** on [Render](https://render.com).
3. Set **Build Command:** `pip install -r requirements.txt`
4. Set **Start Command:** `python3 bot.py`
5. Add the [environment variables](#-environment-variables).
6. Send `/settings` to your bot and customize everything live! 🎉

### 🐳 Docker

```bash
docker build -t ultrafilestorebot .
docker run -d --env-file .env -p 8080:8080 ultrafilestorebot
```

### 💻 Local / VPS

```bash
git clone https://github.com/<your-username>/UltraFileStoreBot-Pro
cd UltraFileStoreBot-Pro
pip install -r requirements.txt
cp .env.example .env      # then fill in your values
python3 bot.py
```

> 💡 Also works on **Koyeb, Railway & Heroku** — a `Procfile` and `runtime.txt` (Python 3.11.9) are included.

---

## 🔐 Environment Variables

| Variable | Required | Description |
|---|:---:|---|
| `API_ID` | ✅ | Telegram API ID from [my.telegram.org](https://my.telegram.org) |
| `API_HASH` | ✅ | Telegram API Hash |
| `BOT_TOKEN` | ✅ | Bot token from [@BotFather](https://t.me/BotFather) |
| `OWNER_ID` | ✅ | Your Telegram user ID (super-admin) |
| `DB_CHANNEL_ID` | ✅ | Private channel ID where files are stored (Bot must be Admin) |
| `LOG_CHANNEL_ID` | ⚪ | Channel for logs & startup message |
| `MONGO_URI` | ⭐ | MongoDB URI (free Atlas recommended; SQLite is used if empty) |
| `DB_NAME` | ⚪ | Database name — default `UltraFileStoreBot` |
| `PORT` | ⚪ | Web server port — default `8080` |
| `WORKERS` | ⚪ | Pyrogram workers — default `32` |

---

## 📁 Project Structure

```text
UltraFileStoreBot-Pro/
├── bot.py              # 🚀 Main entry point
├── config.py           # ⚙️ Env config + default live settings
├── script.py           # 📝 All texts & messages (edit here!)
├── web_server.py       # 🌐 Keep-alive /health server
├── helper/
│   ├── database.py     # 💾 MongoDB + SQLite layer
│   └── utils.py        # 🧰 Shared helpers
├── plugins/
│   ├── start.py        # 👋 /start, /help, /cancel, /ping
│   ├── settings.py     # 🛠️ Live /settings panel
│   ├── batch.py        # 📡 Batch links
│   ├── template.py     # 🎬 /post template builder
│   ├── autolink.py     # 🔗 Auto link generator & router
│   ├── delivery.py     # 📦 File delivery + auto-delete
│   ├── join_request.py # 📢 Force-sub join handling
│   ├── pro_users.py    # 💎 VIP system
│   ├── channel_post.py # 📣 Channel post handling
│   └── admin.py        # 👑 Stats, broadcast, ban
├── Dockerfile
├── Procfile
├── requirements.txt
└── .env.example
```

---

## 🛠️ Tech Stack

<div align="center">

![Python](https://img.shields.io/badge/-Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Pyrogram](https://img.shields.io/badge/-Pyrofork-2CA5E0?style=flat-square&logo=telegram&logoColor=white)
![aiohttp](https://img.shields.io/badge/-aiohttp-2C5BB4?style=flat-square&logo=aiohttp&logoColor=white)
![Motor](https://img.shields.io/badge/-Motor-47A248?style=flat-square&logo=mongodb&logoColor=white)
![uvloop](https://img.shields.io/badge/-uvloop-FF6F00?style=flat-square)
![SQLite](https://img.shields.io/badge/-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)

</div>

---

## 💖 Credits

<div align="center">

Made with ❤️ by **Tech Gokul**

[![YouTube](https://img.shields.io/badge/YouTube-Tech%20Gokul-FF0000?style=for-the-badge&logo=youtube&logoColor=white)](https://youtube.com/@tech_gokul)

⭐ **Star this repo if it helped you!** ⭐

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=16&duration=2500&pause=600&color=F7B93E&center=true&vCenter=true&width=420&height=30&lines=Thanks+for+visiting!+%F0%9F%92%99;Happy+Botting!+%F0%9F%A4%96%E2%9A%A1" alt="footer typing" />

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,11,20&height=120&section=footer" width="100%" alt="footer"/>

</div>
