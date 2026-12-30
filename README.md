<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,11,20&height=220&section=header&text=UltraFileStoreBot%20Pro&fontSize=48&fontColor=ffffff&animation=fadeIn&fontAlignY=38&desc=v2.3%20Pro%20Render-Fixed%20%E2%80%A2%20Fast%20%E2%80%A2%20Clean%20%E2%80%A2%20100%25%20Live%20Customizable&descAlignY=60&descSize=18" width="100%" alt="header"/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=3000&pause=800&color=00D8FF&center=true&vCenter=true&multiline=false&width=720&height=60&lines=%E2%9A%A1+Ultra-Fast+Telegram+File+Store+Bot;%E2%9A%A1+Turbo+0ms+Verify+Pool;%F0%9F%94%97+3-Mode+URL+Shortener+%2B+Verify+System;%F0%9F%93%A1+Batch+from+Any+Private+Channel;%F0%9F%94%87+Silent+Auto-Delete+%E2%80%A2+Zero+Clutter;%F0%9F%8E%AC+Auto-Cleaning+Post+Template+Builder;%F0%9F%91%A4+Full+User+Controls+%26+Maintenance+Mode;%F0%9F%9B%A0%EF%B8%8F+Control+Everything+Live+via+%2Fsettings" alt="Typing SVG" />
</a>

<br/>

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pyrofork](https://img.shields.io/badge/Pyrofork-2.3.45+-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Version](https://img.shields.io/badge/Version-2.3%20Pro%20Render--Fixed-ff69b4?style=for-the-badge)

<p>
  <a href="#-features">✨ Features</a> •
  <a href="#-whats-new-in-v23-pro">🆕 What's New</a> •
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
| ⚡ | **Turbo 0ms Verify Pool** | Verify links are pre-shortened in a background pool for instant pages |
| 🔗 | **3-Mode URL Shortener** | Direct • Per-Link Verify • Unlimited Pass Verify |
| 📡 | **Any Private Channel Batch** | `/batch` from DB Channel **or** any private channel (Bot must be Admin) |
| 🧹 | **Clean Multi-File Batch** | Uploaded files auto-delete & one `Finish Batch (N files)` button updates in-place |
| 👤 | **User Controls** | Maintenance Mode, User Replies, Protect Content, Public Upload, VIP FSub Skip, `/start` button visibility |
| 📋 | **1-Tap Copy Link** | Native copyable link button on every file / link sent |
| 🔇 | **Silent Auto-Delete** | Files + warning deleted quietly when timer ends — no "Files Deleted" text |
| 🎬 | **Template Builder** | `/post` builds 480p / 720p / 1080p + custom quality posts, poster photo, parallel link generation |
| 💎 | **VIP / Pro Users** | `/addpro` with `7d`, `1mo`, `12h`, `lifetime` durations |
| 📢 | **Force-Sub** | Multi-channel + join-request support, banner image, prompt auto-deletes on join |
| 🛡️ | **Protect Content** | Block forwarding / saving of delivered files |
| 📝 | **Custom `script.py`** | Edit every text, emoji & button label in one file (HTML supported) |
| 🚫 | **Custom `/cancel`** | Change the message or turn it OFF completely |
| 🤫 | **Silent User Mode** | Normal users get **zero** replies except `/start` (toggleable) |
| 👑 | **Multi-Admin** | Owner = super-admin, add extra admins live |
| 🔄 | **Reset Controls** | `/settings` → `♻️ Reset Data` wipes users / links, `🔄 Reset Settings` restores every setting to default — each with a confirm screen |
| 📣 | **Broadcast** | Normal + pinned broadcast to all users |
| 🚦 | **Ban System** | `/ban`, `/unban`, `/banlist` |
| 💾 | **Dual Database** | MongoDB (recommended) with built-in SQLite fallback |
| 🌐 | **Keep-Alive Server** | Built-in `/health` endpoint for Render / Koyeb / Railway / Heroku |

---

## 🆕 What's New in v2.3 Pro

<details open>
<summary><b>🛠️ Render-Fixed Build</b> — smooth first-time deploy</summary>

- 🌐 **Web server starts first**, so Render's port check passes instantly
- 🐍 **Python pinned to 3.11.11** (`.python-version` + `render.yaml`) — no more event-loop crash on newer Python
- 🔢 **Safe env parsing** — a wrong or empty `API_ID` / `OWNER_ID` / `DB_CHANNEL_ID` logs a clear error instead of crashing
- 📄 **`render.yaml` included** for one-click Blueprint deploy
- 🪶 **Lighter `requirements.txt`** — only the packages the bot really needs

</details>

<details open>
<summary><b>⚡ Turbo 0ms Verify Page Engine</b> — <code>/settings → URL Shortener → Turbo Pool</code></summary>

Per-Link & Unlimited verify links are **pre-shortened in a background pool**, with instant RAM token lookup and non-blocking cleanup — so users never wait on the verify page.

</details>

<details open>
<summary><b>🧹 Clean Multi-File Batch Upload</b> — <code>/batch</code></summary>

Every uploaded file is auto-deleted and the same **`Finish Batch (N files)`** button updates **in-place**. Private Channel Range Batches still supported.

</details>

<details open>
<summary><b>🔄 Reset Settings Button</b> — <code>/settings → 🔄 Reset Settings</code></summary>

One tap (with a confirm screen) sets **all bot settings back to default** — Auto-Delete, Shortener, Messages, Templates, Force-Sub, Admins & Log Channel.

- 🛡️ **Users, Join Requests & Stored Links stay 100% untouched**
- 🧹 Shortener / invite-link caches are cleared automatically
- 📋 Action is logged to the Log Channel
- ♻️ Need to wipe users & links instead? Use the separate **Reset Data** button

</details>

<details>
<summary><b>👤 Dedicated User Controls</b> — <code>/settings → User Controls</code></summary>

- 🔧 **Maintenance Mode** (with custom message)
- 🤫 **User Replies** (Silent / ON)
- 🛡️ **Protect Content**
- 📤 **Public Upload**
- 💎 **VIP FSub Skip**
- 🔘 **/start button visibility** — `My Plan`, `About`, `Help`, `Admin`

</details>

<details>
<summary><b>🎬 Upgraded Quality Template Builder</b> — <code>/post</code></summary>

`480p / 720p / 1080p` + **custom qualities**, poster photo, auto-deletes sent files, and **parallel link generation**.

</details>

<details>
<summary><b>📋 1-Tap Native Copy Link Button</b></summary>

Every file or link the bot sends gets an automatic one-tap copyable link button.

</details>

<details>
<summary><b>📢 Force-Sub Banner Image</b></summary>

Add a banner image to the Force-Sub prompt — works with Join-Request FSub and auto-deletes on join.

</details>

<details>
<summary><b>🔗 Still Included from v2.2</b></summary>

3-Mode URL Shortener • Silent File Auto-Delete • Custom `/cancel` message & toggle • Any Private Channel `/batch`.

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

## Automatic posts

[How to set up and use automatic posts](AUTOMATIC.md)

1. In the bot’s private chat open **/settings → My Channel** and save a destination ID. Give the bot posting rights in both the storage and destination channels.
2. Choose **/settings → Post mode → Automatic**. Manual is the default. Admins can send videos or documents directly, or open **/post**. Use one title per draft.
3. Send up to 100 files in any order. Filenames such as `Sky (2025) S01E03 Tam+Eng 720p.mkv` and `Sky 1080p Part 2.mkv` provide tags. Each quality gets one download link with files sorted by season, episode and part. The preview updates after a two-second pause. Use **Files** to correct unrecognized tags.
4. **Customize** lets you change this post’s fields, emoji tags, bold style, download labels, layout and output format. Set defaults for future drafts in **Post mode**. Use **Add image** for a photo or direct HTTPS image URL.
5. **Done** creates a private result. **My Channel** immediately sends the post to the selected destination. **/post** refreshes the current preview. **/cancel** discards the draft. Preview links are real and stored files remain available after cancellation.

The Render setup uses one free web service. Set `MONGO_URI` to keep your settings and links when you deploy an update. Use **/stats** to check the database. Render Free may erase local SQLite data on restart. A restart also clears open drafts. If the service is asleep, open **/health** to wake it up. Hosting limits still apply.

Run the offline integration tests with `python -m unittest discover -s tests -v`.

## 🚀 Deploy

### ☁️ Render (Web Service)

1. Push this project to **GitHub**.
2. On [Render](https://render.com) choose **New → Blueprint** (uses the included `render.yaml`) **or** create a **Web Service** manually.
3. Manual setup → **Build Command:** `pip install -r requirements.txt`
4. Manual setup → **Start Command:** `python3 bot.py`
5. The Blueprint sets Python **3.11.11** in `render.yaml`.
6. Add the [environment variables](#-environment-variables).
7. Send `/settings` to your bot and customize everything live! 🎉

> ✅ The built-in web server opens port `8080` first, so Render's health check passes right away.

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
# Set the required environment variables or save them in a local .env file.
python3 bot.py
```

> 💡 Also works on **Koyeb, Railway & Heroku** — a `Procfile`, `Dockerfile` (Python 3.11) and `render.yaml` are included.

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
├── render.yaml         # ☁️ Render Blueprint
├── .python-version     # 🐍 Pins Python 3.11.11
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
