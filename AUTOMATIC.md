# Automatic posts

Send the bot files for one movie, TV series or anime. The bot sorts them by quality, season, episode and part. You can check the preview before you publish.

## Set up the bot

1. Extract the full ZIP and use it as your project folder. Keep your existing environment variables. Keep your bot token and database password private.
2. Give the bot admin access and **Post Messages** permission in both channels. The bot saves files in the private storage channel set by `DB_CHANNEL_ID`. It publishes posts to the channel you choose in **My Channel**.
3. Start the bot. In your private chat, open **/settings → My Channel → Add channel / group**. Send the channel ID, such as `-1001234567890`, or forward a post from that channel.
4. The bot selects the first channel you add. If you save more than one, tap the one you want. Check for the ✅ mark.
5. Open **/settings → Post mode → Automatic**. The bot starts in Manual mode. All admins share the mode, saved style and channel. Each admin has a separate draft.

## Create a post

Send or forward up to 100 videos or documents for one title. You can also start with `/post`. You can send the files in any order.

```text
Blue Sky (2025) S01E03 English 720p.mkv
Blue Sky (2025) S01E01 English 480p.mkv
Blue Sky (2025) S01E01 English 720p.mkv
Blue Sky (2025) S01E02 English 720p.mkv
Blue Sky (2025) S01E01 English 1080p.mkv
```

The preview updates about two seconds after the last file is saved. Telegram or a link shortener may take longer. In this example, the 720p link delivers episodes 1, 2 and 3 in order. The 480p and 1080p links each deliver episode 1. Send more files to update the preview.

Movie parts work the same way. If you send `Sky 1080p Part 2.mkv` before `Sky 1080p Part 1.mkv`, viewers still get Part 1 first. The bot keeps files with the same name. Use **Files → Edit filename** if a file has no episode or part number.

### What happens to your uploads?

After the bot saves a copy in the storage channel and adds its message ID to the draft, it deletes your upload from your private chat. If the copy fails, the upload stays in the chat. If Telegram blocks deletion, the saved file still appears in the draft. Forwarding a file leaves the original channel or group post in place.

## Edit the preview

| Control | What it does |
| --- | --- |
| **Files** | Choose a quality for any file marked ⚠️. Use **Edit filename** to fix tags in the draft or **Remove** to leave a file out. |
| **Add image** | Send a Telegram photo or a direct HTTPS image link. You can replace or remove the image later. |
| **Customize** | Change the title, year and language. Each field has its own label, emoji and text style. |
| **Header / Footer** | Add up to 300 characters each above or below the post. You can use multiple lines and emoji. Send `none` to clear the text. |
| **Separator** | Choose a symbol between each label and value, such as `:`, `•` or `→`. Send `none` for a space. |
| **Link row** | Choose **Bold** or **Regular** for download links in **Links** or **Both** mode. |
| **Buttons / Links / Both** | Show download buttons, text links or both. Choose **Row** or **Column** for the buttons. |

**Customize** changes only the current post. To save a style for new posts, use **/settings → Post mode**.

- Paste labels such as `🎥 Title`, `📆 Year` or `🔊 Language`. Send `none` for a label to show only its value.
- Send `auto` for a value to read it from the file again. Send `none` for a value to hide the whole line. You can also enter missing details yourself.
- Try `⬇️ {quality} • {count} files` as the download label. The bot fills in the quality and file count. Telegram buttons use plain text.
- If a photo caption is too long, the bot turns full URLs into clickable labels. If the caption still exceeds the limit, shorten the text or remove the image.

## Finish or cancel

Check the file count, links and channel before you publish.

- **Done** sends the final post to your private chat. You can share it later.
- **My Channel** sends the post to the selected channel immediately. Viewers see the post and download options. Admin controls stay private.
- **/post** shows your current draft again.
- **/cancel** closes the draft. Saved files and preview links remain available.

Finish or cancel the current draft before starting another title. To switch back, choose **/settings → Post mode → Manual**.

## Run on Render Free

The included `render.yaml` sets up one free web service with eight workers. For an existing service, check the plan and worker count in Render.

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `python3 bot.py` |
| Health check | `/health` |

Set `MONGO_URI` to a database such as MongoDB Atlas Free to keep settings and links across restarts. Use `/stats` to check which database is active. If MongoDB is unavailable, the bot may switch to SQLite. Render Free can erase local SQLite data when the service restarts or you deploy an update.

Open drafts live in memory. After a restart, send the files again or forward them from the storage channel. The bot copies files within Telegram without downloading or converting the videos.

Render Free may put an idle service to sleep. A Telegram message may not wake it. Open the service's `/health` URL and wait for a response before trying again. Hosting and database usage limits still apply.
