# UltraFileStoreBot v2.3 Pro

Clean, ultra-fast, modular Telegram File Store Bot with **Turbo 0ms Verify Pool**, **Clean In-Place Multi-File Batch**, **User Controls**, **Private Channel Batching** & **100% live `/settings` control**.

## Features
- **Turbo 0ms Verify Page Engine:** Pre-shortens Per-Link & Unlimited verify links in a background pool (`/settings -> URL Shortener -> Turbo Pool`), uses 0ms RAM token lookup & non-blocking cleanup.
- **3-Mode URL Shortener:** Direct | Per-Link Verify (auto-deletes previous verify prompt & success) | Unlimited Pass Verify.
- **Clean Multi-File Batch Upload (`/batch`):** Auto-deletes every uploaded file and updates the same `Finish Batch (N files)` button in-place + supports Private Channel Range Batches.
- **Dedicated User Controls (`/settings -> User Controls`):** Maintenance Mode, User Replies (Silent/ON), Protect Content, Public Upload, VIP FSub Skip & `/start` button visibility (`My Plan`, `About`, `Help`, `Admin`).
- **Quality Template Builder (`/post`):** `480p / 720p / 1080p` + custom qualities, poster photo, auto-deletes sent files, parallel link generation.
- **1-Tap Native Copy Link Button:** Automatic copyable link when sending any file or link.
- **Force-Sub Banner Image + Join-Request FSub + Auto-Delete on Join.**
- **VIP / Pro Users (`/addpro`, `/delpro`, `/prolist`, `/myplan`) & Moderation (`/ban`, `/unban`, `/broadcast`, `/pbroadcast`).**

## Render Environment Variables
- Required: `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `DB_CHANNEL_ID`
- Recommended: `MONGO_URI`, `LOG_CHANNEL_ID`, `PORT=8080`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python3 bot.py`
