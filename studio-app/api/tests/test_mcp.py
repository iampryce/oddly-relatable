"""barnaby-studio-mcp over real HTTP: a real server, the MCP client library, the OAuth flow claude.ai uses, and a
whole production through the tools. Stand-ins: the footage source, the voice and YouTube (nothing leaves the machine)."""
import asyncio
import base64
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import socket
import threading
import time
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import httpx
import httpx2
import uvicorn
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client

from oddstudio import config, mcp_server, net, oauth, options, rights, voice, workflow, youtube
from oddstudio.models import Candidate, Job, McpOperation, OAuthRecord, Project, Publication
from oddstudio.providers import ALL, Hit

from .helpers import PASSWORD, StudioTest, make_clip
from .test_workflow import tone_voice

REDIRECT = "http://localhost:53999/callback"
TOOLS = """search_footage search_story_footage get_video_metadata analyse_video inspect_video_source check_usage_rights
register_permission acquire_footage list_media_assets get_asset_details create_story generate_narration_script
update_script get_story_project generate_voiceover preview_voiceover create_video_project assemble_short render_video
get_render_status get_render_result generate_youtube_metadata prepare_youtube_upload publish_to_youtube
get_youtube_publish_status get_job_status cancel_job get_production_history get_video_frames record_video_observations
approve_script list_formats update_story search_scene_footage preview_candidates reject_candidate
get_transcript make_clips find_clip_moments suggest_clip_moments
get_editor_timeline preview_editor_segment update_editor_segment
get_caption_timeline get_caption_styles create_caption update_caption delete_caption update_caption_style preview_caption
preview_caption_timeline update_caption_timeline
list_branding_kits get_branding_kit get_story_branding preview_branding apply_branding_kit
create_branding_kit update_branding_kit duplicate_branding_kit remove_branding_kit set_channel_branding_kit
set_story_branding_changes add_branding_picture approve_final_video
get_framing analyse_framing preview_framing_shot adjust_framing_shot approve_framing discard_framing
set_framing_all_shots restore_framing get_default_clip_style set_default_clip_style
get_subtitles transcribe_clip edit_subtitle_words regenerate_subtitle_cues edit_subtitle_cues approve_subtitles disable_subtitles retry_job
get_dashboard list_stories list_jobs list_published list_voices get_studio_options update_studio_options save_youtube_details get_audio_events mark_published_by_hand unmark_published_by_hand""".split()


class McpServer(StudioTest):
    def setUp(self):
        super().setUp()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        os.environ["MCP_PUBLIC_URL"] = self.base
        config.reset_settings()
        self.start()

    def start(self):
        self.server = uvicorn.Server(uvicorn.Config(mcp_server.app(), host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.time() + 10
        while not self.server.started:
            self.assertLess(time.time(), deadline, "server did not start")
            time.sleep(0.02)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(10)

    def tearDown(self):
        self.stop()
        super().tearDown()

    # -- OAuth as claude.ai does it: discover, register, authorize with PKCE, sign in, exchange

    def register(self, http, redirect=REDIRECT):
        return http.post("/register", json={"client_name": "Claude", "redirect_uris": [redirect],
                                            "token_endpoint_auth_method": "none",
                                            "grant_types": ["authorization_code", "refresh_token"],
                                            "response_types": ["code"], "scope": "studio"})

    def authorize(self, http, client_id, password=PASSWORD):
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        r = http.get("/authorize", params={"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
                                           "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz",
                                           "scope": "studio", "resource": self.base + "/mcp"})
        self.assertEqual(r.status_code, 302, r.text)
        consent = r.headers["location"]
        self.assertIn("Owner password", http.get(consent).text)
        r = http.post(consent, data={"email": "owner@example.com", "password": password})
        return r, verifier

    def sign_in(self):
        with httpx.Client(base_url=self.base) as http:
            client_id = self.register(http).json()["client_id"]
            r, verifier = self.authorize(http, client_id)
            self.assertEqual(r.status_code, 302, r.text)
            back = parse_qs(urlsplit(r.headers["location"]).query)
            self.assertEqual(back["state"], ["xyz"])
            form = {"grant_type": "authorization_code", "code": back["code"][0], "client_id": client_id,
                    "redirect_uri": REDIRECT, "code_verifier": verifier, "resource": self.base + "/mcp"}
            token = http.post("/token", data=form)
            self.assertEqual(token.status_code, 200, token.text)
            self.assertEqual(http.post("/token", data=form).status_code, 400)      # a code works once
            return client_id, token.json()

    def session(self, token, work):
        async def go():
            async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60) as http:
                async with Client(streamable_http_client(self.base + "/mcp", http_client=http)) as client:
                    return await work(client)
        return asyncio.run(go())

    def call(self, name, /, **args):
        async def go(client):
            return await client.call_tool(name, args)
        r = self.session(self.token, go)
        if r.is_error:
            raise AssertionError(r.content[0].text)
        return r.structured_content or r.content

    def refused(self, name, /, **args):
        with self.assertRaises(AssertionError) as e:
            self.call(name, **args)
        return str(e.exception)

    def test_nothing_without_signing_in(self):
        with httpx.Client(base_url=self.base) as http:
            r = http.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(r.status_code, 401)
            self.assertIn("resource_metadata", r.headers["www-authenticate"])
            meta = http.get("/.well-known/oauth-protected-resource/mcp").json()
            self.assertEqual(meta["resource"], self.base + "/mcp")
            self.assertIn("/register", http.get("/.well-known/oauth-authorization-server").json()["registration_endpoint"])
            self.assertEqual(http.post("/mcp", headers={"Authorization": "Bearer nope"}, json={}).status_code, 401)
            self.assertEqual(self.register(http, "http://evil.example/cb").status_code, 400)
            client_id = self.register(http).json()["client_id"]
            r, _ = self.authorize(http, client_id, password="wrong-password-000")
            self.assertEqual(r.status_code, 401)
            self.assertNotIn("location", r.headers)
        os.environ["AUTH_DISABLED"] = "true"        # the dashboard's open mode must not open this server
        config.reset_settings()
        with httpx.Client(base_url=self.base) as http:
            self.assertEqual(http.post("/mcp", json={}).status_code, 401)

    def test_a_paid_voice_gives_the_price_first_and_a_permission_request_names_the_right_people(self):
        options.put(self.db, "voice", {"provider": "elevenlabs", "elevenlabs_voice_id": "abc123"})
        story = workflow.create_project(self.db, "t", "p")
        story.script, story.script_version, story.script_approved = {"scenes": [{"narration": "x" * 1000}]}, 1, True
        c = Candidate(project_id=story.id, provider="youtube", external_id="y", source_url="https://example.org/clip",
                      title="A kind neighbour", creator="Ann", rights=rights.assess("youtube", "youtube"))
        self.db.add(c)
        self.db.commit()
        self.token = self.sign_in()[1]["access_token"]
        with mock.patch.dict(voice.PROVIDERS, {"elevenlabs": mock.Mock(side_effect=AssertionError("spent money"))}):
            sample = self.call("preview_voiceover", text="y" * 100)
            self.assertEqual((sample["spent"], sample["estimated_usd"]), (0, 0.03))
            out = self.call("generate_voiceover", story_id=story.id)
            self.assertEqual((out["spent"], out["estimate"]["usd"]), (0, 0.3))
        self.assertEqual(self.db.query(Job).count(), 0)
        message = self.call("check_usage_rights", candidate_id=c.id)["permission_request_message"]
        self.assertIn("Ann", message.splitlines()[0])
        self.assertIn("(https://example.org/clip)", message)

    def test_every_tool_declares_the_hints_claude_requires(self):
        self.token = self.sign_in()[1]["access_token"]

        async def listed(client):
            return await client.list_tools()
        for t in self.session(self.token, listed).tools:
            self.assertIsNotNone(t.annotations, t.name)
            self.assertIsNotNone(t.annotations.read_only_hint, t.name)
            self.assertIsNotNone(t.annotations.destructive_hint, t.name)

    def test_a_flood_of_registrations_cannot_lock_the_owner_out(self):
        with mock.patch.object(oauth, "MAX_CLIENTS", 3):
            client_id = self.sign_in()[0]
            with httpx.Client(base_url=self.base) as http:
                for _ in range(5):
                    self.assertEqual(self.register(http).status_code, 201)
        kept = {r.key for r in self.db.query(OAuthRecord).filter_by(kind="client")}
        self.assertEqual(len(kept), 3)
        self.assertIn(client_id, kept)      # the signed-in client stays

    def test_refresh_rotates_and_tokens_are_hashed(self):
        client_id, token = self.sign_in()
        stored = json.dumps([[r.key, r.data] for r in self.db.query(OAuthRecord)])
        self.assertNotIn(token["access_token"], stored)
        self.assertNotIn(token["refresh_token"], stored)
        with httpx.Client(base_url=self.base) as http:
            form = {"grant_type": "refresh_token", "refresh_token": token["refresh_token"], "client_id": client_id}
            new = http.post("/token", data=form)
            self.assertEqual(new.status_code, 200, new.text)
            self.assertEqual(http.post("/token", data=form).status_code, 400)
            old = {"Authorization": f"Bearer {token['access_token']}"}
            self.assertEqual(http.post("/mcp", headers=old, json={}).status_code, 401)

    def test_everything_the_dashboard_shows_can_be_read(self):
        self.token = self.sign_in()[1]["access_token"]
        sid = self.call("create_story", brief="a test idea", title="Idea", content_format="comedy", channel="")["story_id"]
        dash = self.call("get_dashboard")
        self.assertIn("needs_you", dash)
        self.assertEqual([s["id"] for s in self.call("list_stories")["stories"]], [sid])
        self.call("list_jobs")
        self.call("list_published")
        self.assertIn("voice", self.call("get_studio_options"))
        self.assertEqual(self.call("update_studio_options", section="voice", values={"speed": 1.1})["speed"], 1.1)
        self.assertIn("spending limit", self.refused("update_studio_options", section="spending", values={"monthly_limit_usd": 500}))
        self.call("save_youtube_details", story_id=sid, title="A title", description="Words")
        self.assertEqual(self.call("get_story_project", story_id=sid)["youtube"]["title"], "A title")

    def test_tools_are_listed_and_narrow(self):
        _, token = self.sign_in()

        async def go(client):
            return (await client.list_tools()).tools
        tools = {t.name: t for t in self.session(token["access_token"], go)}
        self.assertEqual(sorted(tools), sorted(TOOLS))
        self.assertTrue(all(t.description for t in tools.values()))
        for t in tools.values():
            self.assertNotIn("db", t.input_schema.get("properties", {}), t.name)
        for word in ("shell", "exec", "delete", "secret", "setting", "confirm_permission", "upload_file"):
            # delete_caption takes text off a video (every earlier version is kept); nothing deletes files or stories
            self.assertFalse([n for n in tools if word in n and n not in ("delete_caption", "get_studio_options", "update_studio_options")], word)
        self.assertTrue(tools["publish_to_youtube"].annotations.destructive_hint)

    def test_claude_can_plan_every_format(self):
        token = self.sign_in()[1]["access_token"]

        async def go(client):
            async def call(name, **args):
                r = await client.call_tool(name, args)
                self.assertFalse(r.is_error, f"{name}: {r.content}")
                return r.structured_content

            listed = await call("list_formats")
            keys = [f["content_format"] for f in listed["formats"]]
            self.assertEqual(len(keys), 6)
            for key in keys:
                made = await call("create_story", title=f"A {key} idea", content_format=key, channel="Kids Animation")
                sid = made["story_id"]
                self.assertEqual(made["content_format"], key)
                if key == "documentary":       # no storyboard without real footage
                    r = await client.call_tool("generate_narration_script", {"story_id": sid})
                    self.assertTrue(r.is_error)
                    continue
                await call("generate_narration_script", story_id=sid)
                saved = await call("update_script", story_id=sid, title=key, scenes=[
                    {"visual": f"an opening shot for {key}", "narration": f"This is the {key} one."}])
                self.assertEqual(saved["state"], "awaiting_visuals")

        self.session(token, go)

    def test_settings_are_never_silently_replaced(self):
        """Story 3: comedy, 30 s and 16:9 were asked for, and a documentary with no length at 9:16 was stored."""
        self.token = self.sign_in()[1]["access_token"]
        asked = {"title": "The Muted Presentation", "brief": "Comedy, 30 seconds, 16:9 wide.",
                 "channel": "Action Animation"}
        self.assertIn("content_format", self.refused("create_story", **asked))                  # format left out
        self.assertIn("does not accept: aspect_ratio, duration, format", self.refused(
            "create_story", **asked, format="comedy", duration=30, aspect_ratio="16:9"))         # wrong names
        self.assertEqual(self.db.query(Project).count(), 0)
        sent = self.db.query(McpOperation).order_by(McpOperation.id.desc()).first()
        self.assertFalse(sent.ok)
        self.assertEqual((sent.arguments["format"], sent.arguments["duration"]), ("comedy", 30))
        self.assertNotIn("content_format", sent.arguments)                                       # nothing filled in

        right = {"content_format": "comedy", "target_seconds": 30, "aspect": "16:9"}
        made = self.call("create_story", **asked, **right)
        stored = self.call("get_story_project", story_id=made["story_id"])
        for key, value in {**right, "channel": "Action Animation"}.items():
            self.assertEqual((made[key], stored[key]), (value, value), key)

    def test_settings_can_be_corrected_until_the_script_is_approved(self):
        self.token = self.sign_in()[1]["access_token"]
        sid = self.call("create_story", title="Muted", content_format="documentary",       # story 3 as it was stored
                        channel="Action Animation")["story_id"]
        fixed = self.call("update_story", story_id=sid, content_format="comedy", target_seconds=30,
                          aspect="16:9")
        self.assertEqual((fixed["content_format"], fixed["channel"], fixed["target_seconds"], fixed["aspect"]),
                         ("comedy", "Action Animation", 30, "16:9"))
        self.db.expire_all()
        self.assertEqual(self.db.get(Project, sid).edit["max_seconds"], 38)
        self.assertIn("which setting", self.refused("update_story", story_id=sid))
        self.call("update_script", story_id=sid, title="Muted", scenes=[{"visual": "a muted man", "narration": "Hi."}])
        self.assertIn("cannot have", self.refused("update_story", story_id=sid, content_format="documentary"))

        p = self.db.get(Project, sid)
        self.db.refresh(p)
        p.script_approved = True
        self.db.commit()
        self.assertIn("locked", self.refused("update_story", story_id=sid, aspect="1:1"))
        api = self.client()
        self.assertEqual(api.patch(f"/api/stories/{sid}/settings", json={"aspect": "1:1"}).status_code, 409)
        self.assertEqual(api.patch(f"/api/stories/{sid}/settings", json={"ratio": "1:1"}).status_code, 422)

    def test_claude_can_manage_and_use_branding_kits(self):
        from oddstudio import branding_service
        self.token = self.sign_in()[1]["access_token"]
        kit = branding_service.create(self.db, "House", "", {"outro": {"mode": "custom", "text": "See you", "seconds": 3.0, "background": "#00FF00"}})
        made = self.call("create_story", title="T", brief="A short.", channel="Action Animation", content_format="comedy",
                         target_seconds=30, aspect="16:9")
        sid = made["story_id"]
        listed = self.call("list_branding_kits")
        self.assertEqual([k["name"] for k in listed["kits"]], ["House"])
        self.assertNotIn("config", listed["kits"][0])
        self.assertEqual(self.call("get_branding_kit", kit_id=kit.id)["config"]["outro"]["text"], "See you")
        self.assertIsNone(self.call("get_story_branding", story_id=sid)["kit"])              # no kit: renders as it always did
        self.assertIn("no branding kit", self.refused("preview_branding", story_id=sid))
        self.assertIn("either", self.refused("preview_branding"))

        applied = self.call("apply_branding_kit", story_id=sid, kit_id=kit.id)
        self.assertEqual(applied["kit"]["name"], "House")
        pic = self.call("preview_branding", kit_id=kit.id, aspect="16:9", moment="end")
        self.assertTrue(any(getattr(c, "type", "") == "image" for c in pic))
        self.assertTrue(any(getattr(c, "type", "") == "image" for c in self.call("preview_branding", story_id=sid)))
        self.assertIsNone(self.call("apply_branding_kit", story_id=sid)["kit"])             # taken off again
        self.assertEqual(self.call("get_branding_kit", kit_id=kit.id)["version"], kit.version)   # the kit never changed
        self.assertIn("no such", self.refused("apply_branding_kit", story_id=sid, kit_id=9999))

        # full control of kits and their use, without rendering, approving or publishing anything
        new = self.call("create_branding_kit", name="Night", config={"outro": {"mode": "custom", "text": "Night", "seconds": 2.0, "background": "#112233"}})
        self.assertEqual((new["name"], new["version"]), ("Night", 1))
        changed = self.call("update_branding_kit", kit_id=new["id"], name="Night v2", version=1)
        self.assertEqual((changed["name"], changed["version"]), ("Night v2", 2))
        self.assertIn("changed elsewhere", self.refused("update_branding_kit", kit_id=new["id"], name="X", version=1))
        self.assertTrue(self.call("duplicate_branding_kit", kit_id=new["id"])["name"].endswith("copy"))
        self.assertIn("channel_defaults", self.call("set_channel_branding_kit", channel="Action Animation", kit_id=new["id"]))
        self.assertIsNone(self.db.get(Project, sid).branding.get("kit_id"))                    # suggested, never applied by itself
        self.call("apply_branding_kit", story_id=sid, kit_id=new["id"])
        mine = self.call("set_story_branding_changes", story_id=sid, changes={"outro": {"text": "Only here"}})
        self.assertEqual(mine["overrides"]["outro"]["text"], "Only here")
        self.assertEqual(self.call("get_branding_kit", kit_id=new["id"])["config"]["outro"]["text"], "Night")   # the kit is untouched
        for bad in ("http://example.com/a.png", "https://127.0.0.1/a.png", "https://localhost/a.png", "https://10.0.0.5/a.png",
                    "https://169.254.169.254/latest/meta-data", "https://[::1]/a.png", "https://user:pw@example.com/a.png"):
            self.assertTrue(self.refused("add_branding_picture", kit_id=new["id"], kind="logo", image_url=bad), bad)   # never fetched
        import io
        from unittest import mock
        from PIL import Image as PIL
        buf = io.BytesIO()
        PIL.new("RGBA", (64, 64), (200, 30, 30, 255)).save(buf, "PNG")
        with mock.patch("oddstudio.net.public_picture", return_value=buf.getvalue()):
            with_logo = self.call("add_branding_picture", kit_id=new["id"], kind="logo", image_url="https://example.com/logo.png")
        self.assertTrue(with_logo["logo"])
        self.assertEqual(with_logo["version"], changed["version"] + 1)
        with mock.patch("oddstudio.net.public_picture", return_value=b"not a picture"):
            self.assertIn("picture", self.refused("add_branding_picture", kit_id=new["id"], kind="logo", image_url="https://example.com/x"))
        self.assertIn("out of date", self.refused("approve_final_video", story_id=sid, render_id=1))     # nothing rendered yet
        from oddstudio import branding as brand_mod, timeline as timeline_mod
        from oddstudio.models import Render
        p = self.db.get(Project, sid)
        r = Render(project_id=sid, script_version=p.script_version, video_key="x.mp4", duration=5.0,
                   timeline_revision=timeline_mod.revision(self.db, p), branding=brand_mod.stamp(p))
        self.db.add(r)
        self.db.commit()
        self.assertTrue(self.call("approve_final_video", story_id=sid, render_id=r.id)["approved"])
        self.call("set_story_branding_changes", story_id=sid, changes={"outro": {"text": "Later"}})   # branding moved on
        r2 = Render(project_id=sid, script_version=p.script_version, video_key="y.mp4", duration=5.0,
                    timeline_revision=timeline_mod.revision(self.db, p), branding="old")
        self.db.add(r2)
        self.db.commit()
        self.assertIn("out of date", self.refused("approve_final_video", story_id=sid, render_id=r2.id))   # stale: never approved
        self.assertTrue(self.call("remove_branding_kit", kit_id=new["id"])["archived"])         # in use: archived, not lost

    def test_claude_can_run_the_whole_framing_flow(self):
        from oddstudio import timeline as timeline_mod
        from oddstudio.models import Asset, ProjectAsset
        self.token = self.sign_in()[1]["access_token"]
        story = workflow.create_project(self.db, "t", "p", aspect="1:1")
        a = Asset(kind="footage", title="film", storage_key="f.mp4", duration=30.0, width=1280, height=720)
        self.db.add(a)
        self.db.commit()
        self.db.add(ProjectAsset(project_id=story.id, asset_id=a.id))
        self.db.commit()
        made = {"version": 1, "state": "proposed", "span": [1.0, 10.0, a.id], "window": 0.3164, "source": [1280, 720],
                "shots": [{"start": 1.0, "end": 10.0, "keys": [[1.0, 0.2], [10.0, 0.2]], "manual": False, "faces": 1, "fit": 1.0,
                           "clipped": 0, "action": False, "note": ""}]}
        clip = {"id": "clip1", "asset_id": a.id, "in": 1.0, "out": 10.0, "sound": True, "fit": "crop", "reframe": made}
        timeline_mod.save(self.db, story, {"clips": [clip]}, 0, "test")
        v = self.call("get_framing", story_id=story.id)
        self.assertEqual(v["clips"][0]["status"], "proposed")
        self.assertEqual(v["clips"][0]["reframe"]["shots"][0]["shot"], 0)
        self.assertTrue(v["problems"])      # said as information ...
        self.assertEqual(self.call("render_video", story_id=story.id)["kind"], "render")      # ... a proposed framing does not stop a render
        moved = self.call("adjust_framing_shot", story_id=story.id, clip_id="clip1", shot=0, revision=v["revision"], centre=0.7)
        self.assertTrue(moved["clips"][0]["reframe"]["shots"][0]["manual"])
        self.assertIn("changed", self.refused("approve_framing", story_id=story.id, clip_id="clip1", revision=v["revision"]))   # old revision
        with mock.patch("oddstudio.reframe_service.picture", return_value=b"\xff\xd8jpeg"):
            self.call("preview_framing_shot", story_id=story.id, clip_id="clip1", shot=0, centre=0.5)
        done = self.call("approve_framing", story_id=story.id, clip_id="clip1", revision=moved["revision"])
        self.assertEqual(done["clips"][0]["status"], "approved")
        self.assertEqual(self.call("discard_framing", story_id=story.id, clip_id="clip1", revision=done["revision"])["clips"][0]["status"], "none")
        job = self.call("analyse_framing", story_id=story.id)
        self.assertEqual(job["kind"], "reframe")
        self.assertIn("only a failed", self.refused("retry_job", job_id=job["job_id"]))
        self.assertEqual(self.call("get_subtitles", story_id=story.id, clip_id="clip1")["clip_id"], "clip1")

    def test_claude_looks_at_results_before_downloading(self):
        self.token = self.sign_in()[1]["access_token"]
        picture = self.tmp / "t.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=1", "-frames:v", "1",
                        str(picture)], check=True)
        found = [Hit(provider="wikimedia", external_id="1", title="Volunteers clearing mud", source_url="https://x.test/1",
                     download_url="https://upload.wikimedia.org/1.webm", thumbnail_url="https://upload.wikimedia.org/1.jpg",
                     license_name="CC0", duration=20)]
        sid = self.call("create_story", title="Mud", content_format="documentary")["story_id"]
        with mock.patch.object(ALL["wikimedia"], "search", return_value=found), \
                mock.patch.object(net, "thumbnail", return_value=picture.read_bytes()), \
                mock.patch.object(net, "download", side_effect=AssertionError("downloaded")):
            out = self.call("search_scene_footage", story_id=sid, scenes=[{"description": "Volunteers clear mud",
                "subject": ["volunteers", "mud"], "category": "documentary", "queries": ["flood cleanup"]}])
            cid = out["scenes"][0]["results"][0]["candidate_id"]
            shown = self.call("preview_candidates", story_id=sid, scene=1)
            self.assertEqual([c.type for c in shown], ["text", "text", "image"])
            self.assertIn("CC0", shown[1].text)
            self.assertIn("https://x.test/1", shown[1].text)
            self.call("reject_candidate", candidate_id=cid, reason="not a flood")
            self.assertEqual([c.type for c in self.call("preview_candidates", story_id=sid, scene=1)], ["text"])

    def test_a_production_from_claude(self):
        self.token = self.sign_in()[1]["access_token"]
        clip = make_clip(self.tmp / "c.mp4", 4)
        hit = Hit(provider="wikimedia", external_id="File:K.webm", title="Volunteers carry sandbags",
                  source_url="https://commons.wikimedia.org/wiki/File:K.webm", creator="Ann", duration=4, width=640,
                  height=360, license_name="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
                  download_url="https://upload.wikimedia.org/k.webm")
        blocked = Hit(provider="wikimedia", external_id="File:N.webm", title="Sandbags again", creator="Bo",
                      source_url="https://commons.wikimedia.org/wiki/File:N.webm", license_name="CC BY-NC 4.0",
                      download_url="https://upload.wikimedia.org/n.webm")
        wiki = ALL["wikimedia"]

        def fetch(http, h, dst, max_bytes, progress=None):
            shutil.copy(clip, dst)
            return h

        with mock.patch.object(wiki, "search", lambda http, q, limit: [hit, blocked]), \
                mock.patch.object(wiki, "acquire", fetch), mock.patch.object(wiki, "resolve", lambda http, h: h), \
                mock.patch.dict(voice.PROVIDERS, {"piper": tone_voice}):
            found = self.call("search_footage", query="volunteers sandbags flood", sources=["wikimedia"])
            sid = found["story_id"]
            good, bad = found["candidates"]
            self.assertEqual((good["rights_status"], bad["rights_status"]), ("allowed", "prohibited"))
            self.assertEqual(self.call("search_footage", query="sandbags", story_id=sid, sources=["wikimedia"],
                                       licence="reusable", min_height=720)["total"], 0)
            self.assertTrue(self.call("inspect_video_source", candidate_id=good["candidate_id"])["download"]["available"])

            # A permission Claude records is not a permission until the owner confirms it in the dashboard.
            self.call("register_permission", candidate_id=bad["candidate_id"], granted_by="Bo",
                      evidence="Bo agreed by message on 2026-12-01 to editing and monetised use.")
            self.assertEqual(self.client().post(f"/api/candidates/{bad['candidate_id']}/permission/confirm").status_code, 200)
            self.assertTrue(self.call("check_usage_rights", candidate_id=bad["candidate_id"])["can_be_acquired"])

            job = self.call("acquire_footage", candidate_id=good["candidate_id"], checked_source=True)
            self.run_jobs()
            aid = self.call("get_job_status", job_id=job["job_id"])["result"]["asset_id"]
            self.assertEqual(self.call("list_media_assets", story_id=sid)["total"], 1)
            self.call("analyse_video", asset_id=aid, story_id=sid)
            self.run_jobs()
            self.assertEqual(self.call("analyse_video", asset_id=aid)["status"], "done")
            frames = self.call("get_video_frames", asset_id=aid, count=3)
            self.assertEqual(sum(c.type == "image" for c in frames), 3)
            self.call("record_video_observations", asset_id=aid, summary="A test pattern.",
                      moments=[{"start": 0, "end": 2, "visible": "colour bars"}], established=["colour bars"],
                      not_established=["who or where"], concerns=[])
            self.assertEqual(self.call("generate_narration_script", story_id=sid)["footage"][0]["asset_id"], aid)

            self.call("update_script", story_id=sid, title="Many hands", scenes=[
                {"asset_id": aid, "start": 0, "end": 2, "narration": "Everyone carried something."},
                {"asset_id": aid, "start": 2, "end": 4, "narration": "We do not know their names."}])
            self.assertIn("approved", self.refused("generate_voiceover", story_id=sid))
            self.assertIn("changed", self.refused("approve_script", story_id=sid, version=9, users_words="yes"))
            self.call("approve_script", story_id=sid, version=1, users_words="Approve that script")
            self.call("generate_voiceover", story_id=sid)
            self.run_jobs()
            self.call("create_video_project", story_id=sid, caption_words=2)
            plan = self.call("assemble_short", story_id=sid)
            self.assertTrue(plan["ready"], plan["missing"])
            render = self.call("render_video", story_id=sid)
            self.run_jobs()
            status = self.call("get_render_status", job_id=render["job_id"])
            self.assertEqual(status["status"], "done", status["error"])
            shown = self.call("get_render_result", story_id=sid)
            self.assertEqual(sum(c.type == "image" for c in shown), 4)
            self.assertIn("/api/media/rf/renders/", shown[0].text)

            meta = self.call("generate_youtube_metadata", story_id=sid, title="Many hands", description="A flood day.")
            self.assertIn("Ann", meta["youtube"]["description"])
            self.assertFalse(self.call("prepare_youtube_upload", story_id=sid)["ready"])
            project = self.call("get_story_project", story_id=sid)
            self.assertEqual(project["state"], "awaiting_final_approval")
            rid = project["render"]["render_id"]
            with mock.patch.object(youtube, "configured", lambda: True), \
                    mock.patch.object(youtube, "upload_video", return_value="abc123") as upload:
                # approving the video is optional now: publishing still needs the owner's explicit confirm=True
                self.assertIn("confirmation", self.refused("publish_to_youtube", story_id=sid, render_id=rid,
                                                           privacy="private", confirm=False))
                self.assertEqual(self.db.query(Publication).count(), 0)
                self.call("publish_to_youtube", story_id=sid, render_id=rid, privacy="private", confirm=True)
                self.run_jobs()
                upload.assert_called_once()
            self.assertEqual(self.call("get_youtube_publish_status", story_id=sid)["publications"][0]["url"],
                             "https://youtu.be/abc123")
            self.assertEqual(self.call("get_story_project", story_id=sid)["state"], "published")

            self.stop()                 # a restart keeps the sign-in and the work
            self.start()
            history = self.call("get_production_history", story_id=sid)
            self.assertTrue(any("approved publishing" in e["what"] for e in history["events"]))

        ops = self.db.query(McpOperation).all()
        self.assertTrue(any(o.tool == "publish_to_youtube" and not o.ok for o in ops))
        self.assertGreater(len(ops), 25)
        self.assertEqual(self.db.query(Candidate).count(), 2)
