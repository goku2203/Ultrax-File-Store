"""Offline integration tests using the real router, Pyrofork buttons and SQLite."""
import asyncio
import random
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

from pyrogram import enums, raw
from pyrogram.parser.html import HTML
from config import Config
from helper.database import db
from helper.utils import USER_LOCKS, USER_STATES, runtime
from plugins import automatic as ap, autolink, delivery, settings, template

UID = 123
CHANNEL = -1001234567890


def incoming(mid, name=None, *, text=None, photo=None, uid=UID, caption=None):
    return NS(id=mid, chat=NS(id=uid), from_user=NS(id=uid), video=None,
              document=NS(file_name=name) if name else None, photo=photo,
              text=text, caption=caption, reply_text=AsyncMock(), delete=AsyncMock(),
              copy=AsyncMock(return_value=NS(id=mid)))


class Telegram:
    def __init__(self):
        self.sent = []
        self.deleted = []
        self.fail_channel = False

    async def send_message(self, uid, text, reply_markup=None, **kw):
        if uid < 0 and self.fail_channel:
            raise RuntimeError("no permission")
        msg = NS(id=len(self.sent) + 1000, chat=NS(id=uid), text=text,
                 reply_markup=reply_markup, photo=None, media=False)
        self.sent.append(msg)
        return msg

    async def send_photo(self, uid, poster, caption, reply_markup=None):
        msg = await self.send_message(uid, caption, reply_markup)
        msg.photo = poster
        msg.media = True
        return msg

    async def edit_message_text(self, chat_id, message_id, text, reply_markup, **kwargs):
        msg = self.sent[message_id - 1000]
        msg.text, msg.reply_markup = text, reply_markup

    async def edit_message_caption(self, chat_id, message_id, caption, reply_markup, **kwargs):
        await self.edit_message_text(chat_id, message_id, caption, reply_markup)

    async def delete_messages(self, uid, ids):
        self.deleted.extend(ids)

    async def get_chat(self, value):
        return NS(id=value, type=enums.ChatType.CHANNEL, title="My cinema")


def buttons(msg):
    return [b for row in msg.reply_markup.inline_keyboard for b in row]


class ParseTests(unittest.TestCase):
    def test_tags_and_parts(self):
        for filename, expected in [
            ("Sky (2025) S02E10 Tamil+English 720p Part 02.mkv", (720, 2, (10,), 2, "2025")),
            ("Sky.Season.1.Episode.3.1080p.Pt.1.mkv", (1080, 1, (3,), 1, "")),
            ("Sky.1x02.480p.mkv", (480, 1, (2,), None, "")),
            ("[Group] Sky - 1012 [1080p] [JPN].mkv", (1080, None, (1012,), None, "")),
            ("Sky 4K.mkv.002", (2160, None, (), 2, "")),
            ("Sky 1920x1080 CD1.mkv", (1080, None, (), 1, "")),
            ("Sky S01E480 720p.mkv", (720, 1, (480,), None, "")),
            ("Sky (2024) 1080p Part-10.mkv", (1080, None, (), 10, "2024")),
            ("Sky S01E01-03 720p.mkv", (720, 1, (1, 2, 3), None, "")),
            ("Sky 720MB Tamil.mkv", (0, None, (), None, "")),
        ]:
            with self.subTest(filename=filename):
                e = ap.parse(1, filename)
                self.assertEqual((e.quality, e.season, e.episodes, e.part, e.year), expected)
                self.assertEqual(e.title, "Sky")

    def test_video_height_and_priority(self):
        self.assertEqual(ap.parse(1, None, "Sky", 1080).quality, 1080)
        self.assertEqual(ap.parse(1, "Sky 480p.mp4", "720p", 1080).quality, 480)
        self.assertEqual(ap.parse(1, "Sky 1080p 2024.mkv").part, None)
        self.assertEqual(ap.parse(1, "Sky P02 1080p.mkv").part, 2)

    def test_caption(self):
        e = ap.parse(1, None, "Sky (2024) S01E02 480p Tam + Eng")
        self.assertEqual(ap.details([e]), {"title": "Sky", "year": "2024", "language": "Tamil + English"})
        self.assertEqual(ap.summary([e]), "S01E02")

    def test_native_language_tag_shows_english_name(self):
        entry = ap.parse(1, "Sky (2025) \u0ba4\u0bae\u0bbf\u0bb4\u0bcd 720p.mkv")
        self.assertEqual(ap.details([entry])["language"], "Tamil")

    def test_equal_names_retained(self):
        files = [ap.parse(i, f"Sky 1080p Part {part}.mkv")
                 for i, part in enumerate([10, 2, 1, 2])]
        self.assertEqual([e.mid for e in ap.grouped(files)[1080]], [2, 1, 3, 0])


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        USER_STATES.clear()
        USER_LOCKS.clear()
        self.client = Telegram()
        for obj, key, val in [(Config, "OWNER_ID", UID), (Config, "SQLITE_PATH", ":memory:"),
                              (db, "use_mongo", False), (runtime, "bot_username", "TestBot"),
                              (ap, "QUIET_SECONDS", 0.03)]:
            self.enterContext(patch.object(obj, key, val))
        await db.connect()
        self.addCleanup(db.sqlite_conn.close)
        await db.update_setting("automatic_mode", True)
        await db.update_setting("auto_delete", False)

    @property
    def data(self):
        return USER_STATES[UID]["data"]

    def callback(self, action):
        panel = self.client.sent[self.data["dash_msg_id"] - 1000]
        value = f"ap:{self.data['rev']}:{action}"
        self.assertIn(value, [b.callback_data for b in buttons(panel)])
        return NS(from_user=NS(id=UID), data=value, message=panel, answer=AsyncMock())

    async def tap(self, action):
        await ap.automatic_callback(self.client, self.callback(action))

    async def upload(self, name, mid=1):
        msg = incoming(mid, name)
        await autolink.private_router(self.client, msg)
        msg.copy.assert_awaited_once_with(chat_id=Config.DB_CHANNEL_ID)
        msg.delete.assert_awaited_once_with()

    async def flush(self):
        await template._start_builder_session(self.client, UID, UID)

    async def test_copy_before_delete_and_failed_copy_kept(self):
        msg = incoming(77, "Sky 720p.mkv")
        msg.video, msg.document = msg.document, None

        async def copy(chat_id):
            self.assertEqual(chat_id, Config.DB_CHANNEL_ID)
            msg.delete.assert_not_awaited()
            return NS(id=1234)

        msg.copy.side_effect = copy
        await autolink.private_router(self.client, msg)
        msg.delete.assert_awaited_once_with()
        self.assertEqual(self.data["files"][0].mid, 1234)
        for failure in [RuntimeError("storage failed"), NS(id=0)]:
            failed = incoming(78, "Sky 1080p.mkv")
            failed.copy.side_effect = [failure]
            with self.assertLogs(ap.log, "ERROR"):
                await autolink.private_router(self.client, failed)
            failed.delete.assert_not_awaited()
            failed.reply_text.assert_awaited_once()
        self.assertEqual(len(self.data["files"]), 1)
        await self.flush()

    async def test_telegram_delete_rejection_preserves_preview(self):
        msg = incoming(99, "Sky 480p.mkv")
        msg.delete.side_effect = RuntimeError("deletion unavailable")
        await autolink.private_router(self.client, msg)
        await self.flush()
        self.assertEqual(self.data["links"][480][0], (99,))
        self.assertIn("preview", self.data)

    async def test_saved_design_and_per_post_overrides(self):
        panel = await self.client.send_message(UID, "settings")
        fields = {"header": "🎬 Today\nA & B", "footer": "📣 <Channel>", "separator": ":"}
        for key, value in fields.items():
            field = "ap_" + key
            self.assertIn(field, settings.EDIT_PROMPTS)
            state = {"field": field, "prompt_id": 45, "panel_msg_id": panel.id}
            USER_STATES[UID] = {"mode": "edit_setting", "data": state}
            with patch.object(settings, "schedule_confirmation_cleanup"):
                await autolink.private_router(self.client, incoming(46, text=value))
        cb = NS(from_user=NS(id=UID), answer=AsyncMock(),
                message=NS(chat=NS(id=UID), id=99, media=False, edit_text=AsyncMock()))
        for key in ("both", "link_bold"):
            cb.data = "set:ap:" + key
            await settings.settings_callback_router(self.client, cb)
        await db.load_settings()
        await db.update_setting("direct_share_chats", [{"id": CHANNEL, "title": "Cinema"}])
        await self.upload("Sky (2024) Tamil 720p.mkv")
        await self.flush()
        text, rows, _ = self.data["preview"]
        url = rows[0][0].url
        parsed = await HTML(None).parse(text)
        self.assertTrue(parsed["message"].startswith("🎬 Today\nA & B\n\n🎬 Title : Sky"))
        self.assertIn("Year : 2024", parsed["message"])
        self.assertIn("Language : Tamil", parsed["message"])
        self.assertTrue(parsed["message"].endswith("📣 <Channel>"))
        self.assertTrue(any(isinstance(e, raw.types.MessageEntityTextUrl) and e.url == url
                            for e in parsed["entities"]))
        self.assertEqual(sum(isinstance(e, raw.types.MessageEntityBold) for e in parsed["entities"]), 2)
        for key, value in [("header", "Updated"), ("footer", "none"), ("separator", "•")]:
            await self.tap("style")
            await self.tap("label:" + key)
            await autolink.private_router(self.client, incoming(47, text=value))
        await self.tap("style")
        await self.tap("link_bold")
        await self.tap("links")
        await self.tap("preview")
        await self.tap("image")
        await autolink.private_router(self.client, incoming(48, photo=NS(file_id="poster")))
        text, rows, _ = self.data["preview"]
        self.assertTrue(text.startswith("Updated\n\n<b>🎬 Title • Sky</b>"))
        self.assertTrue(text.endswith("📥 720p · " + url))
        self.assertFalse(rows)
        self.assertEqual(ap.style_defaults()["footer"], fields["footer"])
        self.assertTrue(ap.style_defaults()["link_bold"])
        await self.tap("channel")
        sent = self.client.sent[-2]
        self.assertEqual((sent.text, sent.photo, sent.chat.id), (text, "poster", CHANNEL))

    async def test_long_caption_preserves_footer_and_link(self):
        await self.upload("Sky 720p.mkv")
        self.data["style"].update(header="a"*300, footer="b"*300, output="links", link_bold=True)
        self.data["poster"] = "image"
        long_url = "https://example.org/" + "x"*500
        self.data["links"][720] = ((1,), long_url)
        await self.flush()
        text = self.data["preview"][0]
        self.assertIn(f'<b><a href="{long_url}">📥 720p</a></b>', text)
        self.assertTrue(text.endswith("b"*300))
        self.data["style"].update(header="🎬"*300, footer="📢"*300)
        await self.flush()
        self.assertNotIn("preview", self.data)
        self.assertIn("1024", self.client.sent[-1].text)
        await self.tap("remove_image")
        self.assertIn("preview", self.data)

    async def test_shuffled_25_automatic_preview_and_cache(self):
        names = [(q, e) for q, n in [(1080, 10), (480, 10), (720, 5)] for e in range(1, n+1)]
        random.Random(3).shuffle(names)
        await asyncio.gather(*(self.upload(f"Blue Sky (2025) S01E{e:02} Tam+Eng {q}p.mkv", mid)
                               for mid, (q, e) in enumerate(names, 1)))
        for _ in range(100):
            if self.client.sent:
                break
            await asyncio.sleep(.01)
        self.assertEqual(len(self.client.sent), 1)
        result = self.client.sent[0]
        self.assertIn("720p · S01E01–05", result.text)
        self.assertIn("1080p · S01E01–10", result.text)
        urls = [b for b in buttons(result) if b.url]
        self.assertEqual([b.text for b in urls], ["📥 480p", "📥 720p", "📥 1080p"])
        for q, b in zip([480, 720, 1080], urls):
            doc = await db.get_link(b.url.split("?start=")[1])
            expected = sorted((ep, i) for i, (quality, ep) in enumerate(names, 1) if quality == q)
            self.assertEqual(doc["msg_ids"], [i for ep, i in expected])
        await self.tap("style")
        await self.tap("both")
        await self.tap("column")
        await self.tap("year_bold")
        await self.tap("label:title")
        await autolink.private_router(self.client, incoming(40, text="🎞 Name & <Title>"))
        await self.tap("style")
        await self.tap("value:year")
        await autolink.private_router(self.client, incoming(41, text="2024"))
        await self.tap("image")
        await autolink.private_router(self.client, incoming(42, photo=NS(file_id="pic")))
        preview = self.client.sent[-1]
        self.assertIn("🎞 Name &amp; &lt;Title&gt;", preview.text)
        self.assertIn("<b>📅 Year · 2024</b>", preview.text)
        self.assertIn(urls[1].url, preview.text)
        self.assertEqual(preview.photo, "pic")
        self.assertEqual(len(preview.reply_markup.inline_keyboard[0]), 1)
        self.assertEqual(db.sqlite_conn.execute("SELECT count(*) FROM links").fetchone()[0], 3)
        await self.tap("done")
        self.assertNotIn(UID, USER_STATES)
        self.assertEqual(self.client.sent[-1].text, preview.text)
        self.assertEqual(self.client.sent[-1].photo, "pic")
        self.assertIn("tpl:share:mine", [b.callback_data for b in buttons(self.client.sent[-1])])

    async def test_channel_and_duplicate_taps(self):
        await self.upload("Blue.1080p.Part.2.mkv", 11)
        await self.upload("Blue.1080p.Part.1.mkv", 15)
        await self.flush()
        await self.tap("channel")
        await autolink.private_router(self.client, incoming(42, text=str(CHANNEL)))
        await db.load_settings()
        self.assertEqual(ap.my_channel(), CHANNEL)
        self.assertFalse(any(m.chat.id < 0 for m in self.client.sent))
        await self.tap("image")
        await autolink.private_router(self.client, incoming(43, photo=NS(file_id="poster")))
        cb = self.callback("channel")
        await asyncio.gather(*(ap.automatic_callback(self.client, cb) for _ in range(2)))
        sent, = [m for m in self.client.sent if m.chat.id < 0]
        self.assertEqual(sent.chat.id, CHANNEL)
        self.assertEqual(sent.photo, "poster")
        self.assertTrue(all(b.url for b in buttons(sent)))
        doc = await db.get_link(buttons(sent)[0].url.split("=")[1])
        self.assertEqual(doc["msg_ids"], [15, 11])

    async def test_unknown_quality_fix_links_only_and_failed_send(self):
        await db.update_setting("direct_share_chats", [{"id": CHANNEL, "title": "Cinema"}])
        await self.upload("Sky 2023 Tamil.mkv")
        await self.flush()
        self.assertNotIn("preview", self.data)
        await self.tap("files")
        await self.tap("file:0")
        await self.tap("quality:0:480")
        await self.tap("style")
        await self.tap("links")
        await self.tap("preview")
        self.client.fail_channel = True
        with self.assertLogs(ap.log, "ERROR"):
            await self.tap("channel")
        self.assertIn("preview", self.data)
        self.client.fail_channel = False
        await self.tap("channel")
        sent = self.client.sent[-2]
        self.assertIn("https://t.me/TestBot?start=get_", sent.text)
        self.assertIsNone(sent.reply_markup)

    async def test_manual_default_and_settings_persistence(self):
        await db.update_setting("automatic_mode", False)
        await self.flush()
        self.assertEqual(USER_STATES[UID]["mode"], "tpl_kind")
        await ap.clear_input_prompts(self.client, UID, UID)
        cb = NS(from_user=NS(id=UID), answer=AsyncMock(),
                message=NS(chat=NS(id=UID), id=99, media=False, edit_text=AsyncMock()))
        for key in ("auto", "language_bold", "links"):
            cb.data = "set:ap:" + key
            await settings.settings_callback_router(self.client, cb)
        await db.load_settings()
        await self.flush()
        self.assertTrue(self.data["style"]["language_bold"])
        self.assertEqual(self.data["style"]["output"], "links")

    async def test_old_preview_rejected_and_cancel_stops_timer(self):
        await self.upload("Sky 720p.mkv")
        await self.flush()
        old = self.callback("done")
        await self.upload("Sky 480p.mkv", 2)
        await ap.automatic_callback(self.client, old)
        self.assertEqual(len(self.data["files"]), 2)
        await ap.clear_input_prompts(self.client, UID, UID)
        await asyncio.sleep(.08)
        self.assertEqual(len(self.client.sent), 1)

    async def test_changed_channel_requires_new_preview(self):
        await db.update_setting("direct_share_chats", [{"id": CHANNEL, "title": "One"}])
        await self.upload("Sky 720p.mkv")
        await self.flush()
        await db.update_setting("direct_share_chats", [{"id": CHANNEL - 1, "title": "Two"}])
        await self.tap("channel")
        self.assertFalse(any(m.chat.id < 0 for m in self.client.sent))
        await self.tap("channel")
        self.assertEqual(self.client.sent[-2].chat.id, CHANNEL - 1)

    async def test_retag_and_remove(self):
        await self.upload("Sky 1080p S01E03.mkv", 1)
        await self.upload("Sky 720p S01E05.mkv", 2)
        await self.flush()
        await self.tap("files")
        await self.tap("file:1")
        await self.tap("rename:1")
        await autolink.private_router(self.client, incoming(3, text="Sky S01E01 1080p.mkv"))
        self.assertEqual(self.data["links"][1080][0], (2, 1))
        await self.tap("files")
        await self.tap("file:0")
        await self.tap("drop:0")
        self.assertEqual(self.data["links"][1080][0], (2,))
        self.assertIn("S01E01", self.data["preview"][0])

    async def test_settings_label_round_trip(self):
        panel = await self.client.send_message(UID, "settings")
        state = {"field": "ap_title", "prompt_id": 45, "panel_msg_id": panel.id}
        USER_STATES[UID] = {"mode": "edit_setting", "data": state}
        with patch.object(settings, "schedule_confirmation_cleanup"):
            await autolink.private_router(self.client, incoming(46, text="🍀 Title"))
        await db.load_settings()
        await self.upload("Sky 480p.mkv")
        await self.flush()
        self.assertIn("🍀 Title · Sky", self.data["preview"][0])

    async def test_non_admin_rejected(self):
        await autolink.private_router(self.client, incoming(1, "Sky 480p.mkv", uid=999))
        self.assertNotIn(999, USER_STATES)
        await self.upload("Sky 720p.mkv")
        await self.flush()
        cb = self.callback("done")
        cb.from_user.id = 999
        await ap.automatic_callback(self.client, cb)
        self.assertIn(UID, USER_STATES)
        self.assertEqual(len(self.client.sent), 1)

    async def test_delivery_respects_recorded_order(self):
        await db.save_link("bat_demo", "batch_list", [9, 2, 4], UID)
        copied = []

        async def copy(mid, **kwargs):
            copied.append(mid)
            return NS(id=mid)

        self.client.get_messages = AsyncMock(return_value=[
            NS(id=i, empty=False, copy=lambda mid=i, **kw: copy(mid, **kw)) for i in [2, 4, 9]
        ])
        with patch.object(db, "increment_download", AsyncMock()):
            await delivery.deliver_payload(self.client, incoming(3), "bat_demo")
            await asyncio.sleep(0)
        self.assertEqual(copied, [9, 2, 4])
