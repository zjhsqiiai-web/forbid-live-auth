import asyncio
import ctypes
import gc
import heapq
import ipaddress
import json
import logging
import math
import os
import random
import re
import secrets
import socket
import sys
import textwrap
import time
import uuid
import warnings
from collections import OrderedDict, deque
from pathlib import Path
from urllib.parse import urlparse

import aiohttp
import av
import discord
import discord.opus
import imageio_ffmpeg
from keep_alive import keep_alive

try:
    import orjson
except ImportError:
    orjson = None

warnings.filterwarnings("ignore", category=DeprecationWarning)

_orig_showwarning = warnings.showwarning


def _drop_deprecation_warnings(message, category, filename, lineno, file=None, line=None):
    if isinstance(category, type) and issubclass(category, DeprecationWarning):
        return
    return _orig_showwarning(message, category, filename, lineno, file, line)


warnings.showwarning = _drop_deprecation_warnings

# 🤫 MASTER LOG SILENCER (Add Railway variable DEBUG_LOGS=1 anytime you want logs back)
_DEBUG_LOGS = os.environ.get("DEBUG_LOGS", "0").strip().lower() in ("1", "true", "yes")
_ORIG_PRINT = print

if not _DEBUG_LOGS:
    logging.disable(logging.CRITICAL)
    try:
        import flask.cli as _fcli
        _fcli.show_server_banner = lambda *a, **k: None
    except Exception:
        pass
    logging.getLogger("werkzeug").disabled = True

    def print(*args, **kwargs):
        msg = " ".join(str(a) for a in args)
        # Keep ONLY real errors/dead tokens visible (replace this `if` with `pass` for 100% blank logs)
        if any(k in msg for k in ("❌", "💀", "ERROR", "Critical", "Traceback")):
            _ORIG_PRINT(*args, **kwargs)
else:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s:%(name)s: %(message)s')
    for _noisy in ('discord', 'discord.http', 'discord.voice_state', 'discord.player', 'werkzeug'):
        logging.getLogger(_noisy).setLevel(logging.ERROR)


def _load_bundled_opus():
    if discord.opus.is_loaded():
        return
    av_dir = Path(av.__file__).resolve().parent
    # Strictly scoped to PyAV folders (never scans all of site-packages)
    search_roots = [av_dir, av_dir.parent / "av.libs"]
    patterns = ["libopus*.so*", "libopus*.dylib*", "opus*.dll"]
    for root in search_roots:
        if not root.exists():
            continue
        root_resolved = root.resolve()
        for pattern in patterns:
            for path in root.rglob(pattern):
                try:
                    resolved = path.resolve()
                    if not resolved.is_file() or not resolved.is_relative_to(root_resolved):
                        continue
                    discord.opus.load_opus(str(resolved))
                    if discord.opus.is_loaded():
                        print(f"✅ [opus] Loaded bundled libopus: {resolved.name}", flush=True)
                        return
                except Exception as e:
                    print(f"⚠️ [opus] Failed to load {path.name}: {e}", flush=True)
    print("❌ [opus] No bundled libopus found in PyAV — voice will fail", flush=True)


_load_bundled_opus()

def _ensure_ffmpeg_on_path():
    import shutil
    if shutil.which("ffmpeg"):
        return
    try:
        ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
        bin_dir = Path("/tmp/forb1d_bin")
        bin_dir.mkdir(parents=True, exist_ok=True)
        link_path = bin_dir / "ffmpeg"
        if not link_path.exists():
            link_path.symlink_to(ff_exe)
        os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '')}"
        print(f"🎬 [ffmpeg] Linked onto PATH: {link_path}", flush=True)
    except Exception as e:
        print(f"⚠️ [ffmpeg] PATH link warning: {e}", flush=True)


_ensure_ffmpeg_on_path()

# 🔥 UVLOOP ENGINE
if sys.platform != "win32":
    try:
        import uvloop
        asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        print("🚀 [SYSTEM] UVLOOP ENGINE ENGAGED. MAXIMUM SPEED UNLOCKED.", flush=True)
    except ImportError:
        print("⚠️ [SYSTEM] uvloop package not installed. Continuing with standard event loop.", flush=True)

if not discord.opus.is_loaded():
    try:
        discord.opus.load_opus('libopus.so.0')
        print("🔊 [System] Opus Audio Codec Loaded Successfully.", flush=True)
    except Exception as e:
        print(f"⚠️ [System] Opus load warning (safe to ignore if audio works): {e}", flush=True)


# Global registries & configuration
global_last_log = 0
CLIENTS = []
ACTIVE_SWARM = []
SLIDE_TARGETS = set()
SSPAM_TARGETS = {}
SGCNC_TARGETS = {}
AUTO_REACT_TARGETS = {}
GLOBAL_GCNC_ALL_TASKS = {}
BLACKLISTED_USERS = set()
GLOBAL_BLACKLIST_MODE = True  # Randos silently ignored by default after restarts
SWARM_LOCKED = False
_SWARM_UNLOCK_EVENT = None
TOTAL_NODES = 1


def _bot_slot(user_id: int):
    total = max(1, len(ACTIVE_SWARM), TOTAL_NODES)
    try:
        idx = ACTIVE_SWARM.index(user_id)
    except ValueError:
        idx = user_id % total
    return idx, total


def get_swarm_unlock_event():
    global _SWARM_UNLOCK_EVENT
    if _SWARM_UNLOCK_EVENT is None:
        _SWARM_UNLOCK_EVENT = asyncio.Event()
        if not SWARM_LOCKED:
            _SWARM_UNLOCK_EVENT.set()
    return _SWARM_UNLOCK_EVENT


def _mark_seen(store_name: str, key, max_size: int = 300) -> bool:
    """FIFO-bounded dedup: returns True once per key, evicting only the oldest entry."""
    store = globals().setdefault(store_name, OrderedDict())
    if key in store:
        return False
    store[key] = True
    while len(store) > max_size:
        store.popitem(last=False)
    return True


def _is_safe_public_url(raw_url: str) -> bool:
    """Allows only public http(s) endpoints (blocks SSRF to localhost/LAN/metadata IPs)."""
    try:
        parsed = urlparse(raw_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
        if not infos:
            return False
        for _, _, _, _, sockaddr in infos:
            ip = ipaddress.ip_address(sockaddr[0])
            if not ip.is_global:
                return False
        return True
    except Exception:
        return False


PREFIX = "^"
MAIN_OWNER = 1578858538455924879
AUTHORIZED_USERS = []
FAST_BOOT = True

BROWSER_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Connection": "keep-alive"
}

gcnc_tasks = {}
spam_tasks = {}



class ForbidToken(discord.Client):
    def __init__(self, *args, **kwargs):
        # Cuts discord.py's internal message cache RAM by 95% across all bots (default is 1000)
        kwargs.setdefault("max_messages", 50)
        super().__init__(*args, **kwargs)
        self.raw_session = None
        self.processed_sspam_ids = set()
        self._bg_tasks_started = False  # Prevents duplicate background loops on reconnects
        self._last_presence_type = None

    def ensure_raw_session(self):
        """Lazily creates/reuses one bounded keep-alive session (never leaks on reconnect)."""
        if self.raw_session is not None and not self.raw_session.closed:
            return self.raw_session

        if orjson:
            def fast_json_dumps(obj):
                return orjson.dumps(obj).decode('utf-8')
        else:
            fast_json_dumps = json.dumps

        # Bounded pool (16 per bot instead of unlimited) stops TLS socket RAM bloat
        connector = aiohttp.TCPConnector(
            limit=16,
            limit_per_host=16,
            force_close=False,
            keepalive_timeout=30,
            ttl_dns_cache=300,
            enable_cleanup_closed=True
        )
        self.raw_session = aiohttp.ClientSession(
            connector=connector,
            json_serialize=fast_json_dumps,
            headers={
                "Authorization": str(self.http.token),
                "Content-Type": "application/json",
                "Connection": "keep-alive"
            }
        )
        return self.raw_session

    

    async def clear_presence_hard(self):
        """Wipes BOTH discord.py-self's cached reconnect presence AND live Gateway presence."""
        conn = getattr(self, "_connection", None)
        if conn is not None:
            if hasattr(conn, "_activity"):
                conn._activity = None
            if hasattr(conn, "_activities"):
                conn._activities = []
            if hasattr(conn, "_status"):
                conn._status = "online"
        if self.ws and getattr(self.ws, "open", False):
            try:
                await asyncio.wait_for(
                    self.ws.send_as_json({
                        "op": 3,
                        "d": {
                            "since": 0,
                            "activities": [],
                            "status": "online",
                            "afk": False,
                        },
                    }),
                    timeout=2.0,
                )
            except Exception:
                pass
        self._last_presence_type = "cleared"

    async def on_ready(self):
        print(f"🟢 [{self.user.name}] Self-Bot Account Operational.", flush=True)

        uid = getattr(self.user, 'id', None)
        if uid and uid not in ACTIVE_SWARM:
            ACTIVE_SWARM.append(uid)
            print(f"📊 [System] Swarm Capacity updated: {len(ACTIVE_SWARM)} Nodes Active.", flush=True)

        if globals().get("SWARM_LOCKED"):
            await self.clear_presence_hard()
        else:
            self.ensure_raw_session()

        # CRITICAL FIX: Only spawn background loops ONCE per bot (never duplicate on reconnect)
        if not self._bg_tasks_started:
            self._bg_tasks_started = True
            self.loop.create_task(self.ram_cleaner_loop())
            self.loop.create_task(self.immortal_presence_loop())

    async def get_rpc_image(self, app_id: str, image_url: str) -> str:
        """Converts any GIF/Avatar URL into a valid Discord mp:external asset key."""
        if image_url.startswith("mp:"):
            return image_url
        try:
            sess = self.ensure_raw_session()
            url = f"https://discord.com/api/v10/applications/{app_id}/external-assets"
            headers = {
                "Authorization": str(self.http.token),
                "Content-Type": "application/json",
            }
            async with sess.post(
                url,
                json={"urls": [image_url]},
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=8.0),
            ) as resp:
                raw_body = await resp.read()
                if resp.status == 200:
                    data = orjson.loads(raw_body) if orjson else json.loads(raw_body.decode("utf-8", errors="ignore"))
                    if data and isinstance(data, list) and isinstance(data[0], dict) and "external_asset_path" in data[0]:
                        return f"mp:{data[0]['external_asset_path']}"
        except Exception:
            pass
        return ""

    def stop_rgb_task(self):
        self.rgb_stream_active = False
        task = getattr(self, '_rgb_task', None)
        if task and not task.done():
            task.cancel()
        self._rgb_task = None

    async def immortal_presence_loop(self):
        await self.wait_until_ready()
        unlock_event = get_swarm_unlock_event()

        while not self.is_closed():
            try:
                # 🛑 Zero-CPU sleep while locked (wakes instantly on ^unlock)
                if globals().get("SWARM_LOCKED"):
                    if self._last_presence_type != "cleared":
                        await self.clear_presence_hard()
                    await unlock_event.wait()
                    continue

                is_locked = getattr(self, 'custom_stream_active', False) or getattr(self, 'rgb_stream_active', False)
                if not is_locked and self._last_presence_type != "streaming":
                    await self.change_presence(
                        status=discord.Status.online,
                        afk=False,
                        activity=discord.Activity(type=discord.ActivityType.streaming, name="FORB1D NETWORK // ONLINE", url="https://www.twitch.tv/forb1d")
                    )
                    self._last_presence_type = "streaming"
            except Exception:
                pass

            # Interruptible sleep so ^lock takes effect without waiting 6 mins
            await asyncio.sleep(random.uniform(180.0, 360.0))

    async def on_disconnect(self):
        uid = getattr(self.user, 'id', None)
        if uid and uid in ACTIVE_SWARM:
            ACTIVE_SWARM.remove(uid)
            print(f"⚠️ [System] {self.user.name} dropped connection! Swarm auto-healed to {len(ACTIVE_SWARM)} Nodes.", flush=True)

    async def on_resumed(self):
        uid = getattr(self.user, 'id', None)
        if uid and uid not in ACTIVE_SWARM:
            ACTIVE_SWARM.append(uid)
            print(f"♻️ [System] {self.user.name} resumed! Swarm restored to {len(ACTIVE_SWARM)} Nodes.", flush=True)

        if globals().get("SWARM_LOCKED"):
            await self.clear_presence_hard()

    async def on_message(self, message):
        if message.author == self.user:
            return

        # 🛑 FAST GHOST GATE: When locked, drop EVERY non-owner message in <0.001ms
        if globals().get("SWARM_LOCKED"):
            if message.author.id == MAIN_OWNER and message.content.startswith(PREFIX):
                _cmd = message.content.split()[0][len(PREFIX):].lower()
                if _cmd not in ("unlock", "lock"):
                    return
            else:
                return

        # =========================================================
        # ⚡ ATOMIC SMART GCNC MIRROR ENGINE (ZERO LAG / NO LOOPS) ⚡
        # =========================================================
        if isinstance(message.channel, discord.GroupChannel) and message.type == discord.MessageType.channel_name_change:
            if message.author.id in SGCNC_TARGETS:
                snap_name = SGCNC_TARGETS[message.author.id]
                async def atomic_gcnc_override(base_name=snap_name):
                    try:
                        if globals().get("SWARM_LOCKED"):
                            return
                        templates = [
                            f"⚡ 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {base_name} 】 ﷽﷽﷽",
                            f"👑 ＦＯＲＢ１Ｄ ＫＩ𝗡Ｇ ꧅ {base_name} ꧅ 𒐫𒐫𒐫",
                            f"☠️ 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ╳ {base_name} ╳ 𒈙𒈙𒈙",
                        ]
                        try:
                            my_math_id = ACTIVE_SWARM.index(self.user.id)
                        except ValueError:
                            my_math_id = 0

                        await asyncio.sleep(my_math_id * 0.03)
                        if globals().get("SWARM_LOCKED"):
                            return
                        chosen_template = templates[message.id % len(templates)][:100]

                        target_url = f"https://discord.com/api/v9/channels/{message.channel.id}"
                        ultra_headers = BROWSER_HEADERS.copy()
                        ultra_headers["Authorization"] = str(self.http.token)
                        raw_packet = orjson.dumps({"name": chosen_template}) if orjson else json.dumps({"name": chosen_template}).encode()
                        req_timeout = aiohttp.ClientTimeout(total=8.0)

                        sess = self.ensure_raw_session()
                        async with sess.patch(target_url, data=raw_packet, headers=ultra_headers, timeout=req_timeout) as resp:
                            body = await resp.read()
                            if resp.status == 429:
                                rate_data = orjson.loads(body) if orjson else json.loads(body)
                                await asyncio.sleep(float(rate_data.get("retry_after", 0.5)))
                                if not globals().get("SWARM_LOCKED"):
                                    async with sess.patch(target_url, data=raw_packet, headers=ultra_headers, timeout=req_timeout) as retry_resp:
                                        await retry_resp.read()
                    except Exception:
                        pass

                asyncio.create_task(atomic_gcnc_override())

        # =========================================================
        # ⚡ ULTIMATE PC & MOBILE OPTIMIZED SMART SPAM ENGINE ⚡
        # =========================================================
        author_id_int = message.author.id
        active_target_text = SSPAM_TARGETS.get(author_id_int) or SSPAM_TARGETS.get(str(author_id_int))

        if active_target_text and message.guild is None:
            if message.id not in self.processed_sspam_ids:
                self.processed_sspam_ids.add(message.id)
                if len(self.processed_sspam_ids) > 200:
                    self.processed_sspam_ids.clear()

                async def trigger_stunning_mobile_pc_spam(snap_text=active_target_text):
                    try:
                        if globals().get("SWARM_LOCKED"):
                            return
                        emojis = ["💀", "👑", "⚡", "🔥", "🔪", "🗡️", "⚔️", "🩸", "☠️", "🔱"]
                        chosen_emoji = emojis[message.id % len(emojis)]
                        stunning_templates = [
                            "👑 **𝙁𝙊𝙍𝘽1𝘿  //  𝗧𝗛𝗘  𝗞𝗜𝗡𝗚**\n> ⚡ `{user_text} ({emoji})` ➔ <@{target_id}>",
                            "⚡ **𝙁𝙊𝙍𝘽1𝘿  //  𝗢𝗩𝗘𝗥𝗟𝗢𝗥𝗗**\n> ☠️ `{user_text} ({emoji})` ➔ <@{target_id}>",
                            "🔥 **𝙁𝙊𝙍𝘽1𝘿  //  𝗦𝗨𝗣𝗥𝗘𝗠𝗘**\n> 👑 `{user_text} ({emoji})` ➔ <@{target_id}>",
                        ]
                        raw_template = stunning_templates[message.id % len(stunning_templates)]
                        base_content = (
                            raw_template
                            .replace("{user_text}", snap_text)
                            .replace("{emoji}", chosen_emoji)
                            .replace("{target_id}", str(message.author.id))
                        )
                        spaced_content = base_content.replace(" ", " \u200B")
                        multiplier = max(1, 1950 // (len(spaced_content) + 2))
                        final_content = "\n\n".join([spaced_content] * multiplier)[:1990]
                        raw_packet = orjson.dumps({"content": final_content}) if orjson else json.dumps({"content": final_content}).encode()

                        target_url = f"https://discord.com/api/v9/channels/{message.channel.id}/messages"
                        ultra_headers = BROWSER_HEADERS.copy()
                        ultra_headers["Authorization"] = str(self.http.token)
                        req_timeout = aiohttp.ClientTimeout(total=8.0)

                        sess = self.ensure_raw_session()
                        async with sess.post(target_url, data=raw_packet, headers=ultra_headers, timeout=req_timeout) as resp:
                            body = await resp.read()
                            if resp.status == 429:
                                rate_data = orjson.loads(body) if orjson else json.loads(body)
                                await asyncio.sleep(float(rate_data.get("retry_after", 0.3)))
                                if not globals().get("SWARM_LOCKED"):
                                    async with sess.post(target_url, data=raw_packet, headers=ultra_headers, timeout=req_timeout) as r2:
                                        await r2.read()
                            elif resp.status not in (200, 201):
                                print(f"⚠️ [SSPAM Error] Status: {resp.status}", flush=True)
                    except Exception as e:
                        print(f"⚠️ [SSPAM Critical Exception]: {e}", flush=True)

                asyncio.create_task(trigger_stunning_mobile_pc_spam())

        # =========================================================
        # 🎯 THE SLIDE ENGINE (SELF-HEALING + DYNAMIC SCALING) 🎯
        # =========================================================
        if message.author.id in SLIDE_TARGETS:
            if not hasattr(self, "_slide_queue"):
                self._slide_queue = deque(maxlen=3)
                self._slide_event = asyncio.Event()
                self._slide_worker_task = None
                self._slide_next_at = {}
                self._slide_last_err_log = 0.0

            self._slide_queue.append((message.channel.id, message.id, message.author.id))
            self._slide_event.set()

            if self._slide_worker_task is None or self._slide_worker_task.done():
                async def _slide_worker():
                    req_timeout = aiohttp.ClientTimeout(total=8.0)
                    ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                    ultra_headers["Authorization"] = str(self.http.token)
                    ultra_headers["Content-Type"] = "application/json"
                    _sp_hdr = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                    if _sp_hdr and "X-Super-Properties" not in ultra_headers:
                        ultra_headers["X-Super-Properties"] = _sp_hdr

                    def _j_dumps(obj):
                        return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                    def _j_loads(raw_b):
                        return orjson.loads(raw_b) if orjson else json.loads(raw_b.decode("utf-8", errors="ignore"))

                    try:
                        while not self.is_closed():
                            if not self._slide_queue:
                                self._slide_event.clear()
                                try:
                                    await asyncio.wait_for(self._slide_event.wait(), timeout=60.0)
                                except asyncio.TimeoutError:
                                    if not self._slide_queue:
                                        return
                                continue

                            ch_id, msg_id, author_id = self._slide_queue.popleft()
                            if globals().get("SWARM_LOCKED") or author_id not in SLIDE_TARGETS:
                                continue

                            my_idx, total_nodes = _bot_slot(self.user.id)
                            step = max(0.08, min(0.35, 1.2 / float(total_nodes)))
                            stagger = (my_idx * step) + random.uniform(0.01, 0.04)

                            now_m = time.monotonic()
                            if len(self._slide_next_at) > 200:
                                self._slide_next_at = {k: v for k, v in self._slide_next_at.items() if v > now_m}

                            bucket_ready = self._slide_next_at.get(ch_id, 0.0)
                            wait_before = max(stagger, bucket_ready - now_m)
                            if wait_before > 0:
                                await asyncio.sleep(wait_before)

                            if globals().get("SWARM_LOCKED") or author_id not in SLIDE_TARGETS:
                                continue

                            slide_roasts = [
                                # ✦ ꜰᴏʀʙɪᴅ · ᴅᴇᴠɪɴᴇ ꜱʜᴀʏᴀʀɪ
                                f"👑 ╮ ◈ ᴊᴀʙ ᴍᴀɪꜰɪʟ ᴍᴇɪɴ **FORBID** ᴋᴀ ɴᴀᴀᴍ ɢᴏᴏɴᴊᴛᴀ ʜᴀɪ ✦\n╰ ▸ ᴡᴀʜᴀɴ ʜᴀʀ ꜰᴀɪꜱʟᴀ ᴇᴋ ᴅᴇᴠᴛᴀ 🔥 ᴋɪ ᴛᴀʀᴀʜ ᴍᴀᴀɴᴀ ᴊᴀᴀᴛᴀ ʜᴀɪ <@{author_id}>",
                                f"╮ ⟡ ᴊɪꜱ ʙʀᴀʜᴍᴀɴᴅ ᴋɪ ᴛᴜ ʙᴀᴀᴛ ᴋᴀʀᴛᴀ ʜᴀɪ ɴᴀ 🔱 ❖\n╰ » ᴜꜱᴋᴀ ʜᴀʀ ʀᴜʟᴇ **FORBID** ᴋᴇ ɪꜱʜᴀᴀʀᴏɴ ᴘᴇ ᴄʜᴀʟᴛᴀ ʜᴀɪ <@{author_id}> ⚡",
                                f"💎 ╮ ⟠ ꜱᴀʙ ᴋᴜᴄʜ ᴍɪᴛ ꜱᴀᴋᴛᴀ ʜᴀɪ ɪꜱ ᴅᴜɴɪʏᴀ ᴍᴇɪɴ ◈\n╰ ‣ ᴘᴀʀ **FORBID** ᴋɪ ᴍᴀʜɪᴍᴀ ʜᴀᴍᴇꜱʜᴀ ᴀᴍᴀʀ ʀᴀʜᴇɢɪ <@{author_id}>",
                                f"╮ ❖ ᴊɪꜱᴋɪ ᴇᴋ ɴᴀᴢᴀʀ ꜱᴇ ᴛᴏᴏꜰᴀᴀɴ ⚡ ᴛʜᴀᴍ ᴊᴀᴀᴛᴇ ʜᴀɪɴ ❖\n╰ ─ ᴡᴏ **FORBID** ʜᴀɪ, ᴛᴜ ᴋɪꜱ ᴋʜᴇᴛ ᴋɪ ᴍᴜʟɪ ʜᴀɪ <@{author_id}> 🌪️",

                                # ❖ ꜰᴏʀʙɪᴅ · ꜱᴜᴘʀᴇᴍᴇ ᴘʀᴀɪꜱᴇ & ʀᴏᴀꜱᴛꜱ
                                f"🌩️ ╮ ✦ ᴀꜱᴍᴀᴀɴ ʙʜɪ ᴊʜᴜᴋ ᴊᴀᴀᴛᴀ ʜᴀɪ ᴊɪꜱᴋᴇ ꜱᴀᴀᴍɴᴇ ✦\n╰ ◄ ᴜꜱ **FORBID** ꜱᴇ ᴛᴜ ꜱɪᴅʜɪ ᴢᴜʙᴀᴀɴ 💀 ʟᴀᴅᴀɴᴇ ᴄʜᴀʟᴀ ʜᴀɪ <@{author_id}>",
                                f"╮ ◈ ᴊᴀʜᴀɴ ꜱᴇ ᴛᴇʀɪ ꜱᴏᴄʜ ᴋʜᴀᴛᴀᴍ ʜᴏᴛɪ ʜᴀɪ ɴᴀ ◈\n╰ ▸ ᴡᴀʜᴀɴ ꜱᴇ 🌌 **FORBID** ᴋɪ ꜱᴜᴘʀᴇᴍᴇ ᴅᴜɴɪʏᴀ ꜱʜᴜʀᴜ ʜᴏᴛɪ ʜᴀɪ <@{author_id}>",
                                f"📜 ╮ ⟡ ʜᴀʀ ᴄʜᴀᴘᴛᴇʀ ᴋᴀ ᴀᴜᴛʜᴏʀ ʙʜɪ ᴡᴏʜɪ, ᴇɴᴅɪɴɢ ʙʜɪ ᴡᴏʜɪ ❖\n╰ » **FORBID** ᴇᴋ ɢᴏᴅ-ᴛɪᴇʀ ʟᴇɢᴇɴᴅ ʜᴀɪ, ᴛᴜ ꜱɪʀꜰ ꜰᴏᴏᴛɴᴏᴛᴇ ʜᴀɪ <@{author_id}> ⚔️",
                                f"╮ ⟠ ᴄʜᴀᴛ ᴍᴇɪɴ ᴀᴀᴛᴇ ʜɪ 🔥 ꜱᴀʙ ꜱɪʀ ᴊʜᴜᴋᴀ ʟᴇᴛᴇ ʜᴀɪɴ ✦\n╰ • ᴋʏᴜɴᴋɪ **FORBID** ᴋᴀ ᴀᴜʀᴀ ʜɪ ɪᴛɴᴀ ᴘᴏᴡᴇʀꜰᴜʟ ʜᴀɪ <@{author_id}>",

                                # ◈ ꜰᴏʀʙɪᴅ · ʜᴇᴀᴠʏ ꜱʏᴍʙᴏʟ ꜱᴛʀɪᴋᴇꜱ
                                f"◈ ••══ 👑 **FORBID** 👑 ══•• ◈\n» ▸ ᴍᴀʜᴀʀᴀᴊ ᴀᴀ ɢᴀʏᴇ ʜᴀɪɴ, ᴀʙ ᴛᴇʀɪ ʙᴀᴋᴡᴀᴀꜱ ʙᴀɴᴅ <@{author_id}>",
                                f"🔱 ✦ ──► ❖ **FORBID** ❖ ◄── ✦\n» ─ ᴊɪꜱᴋᴇ ɴᴀᴀᴍ ꜱᴇ ʜɪ ꜱᴇʀᴠᴇʀ ᴍᴇɪɴ ꜱᴀɴɴᴀᴛᴀ ᴄʜʜᴀ ᴊᴀᴀᴛᴀ ʜᴀɪ <@{author_id}> 🔇",
                                f"❖ ══【 ✦ **FORBID** ✦ 】══ ❖\n» ⟡ ᴇᴋ ɢᴏᴅ-ʟᴇᴠᴇʟ ⚡ ᴇɴᴛɪᴛʏ ᴋᴇ ꜱᴀᴀᴍɴᴇ ᴛᴜ ꜱɪʀꜰ ꜱᴘᴀʀᴋ ʜᴀɪ <@{author_id}>",
                                f"🚀 ◈ ─── ❖ **FORBID** ❖ ─── ◈\n» ⟠ ɴᴀ ᴛᴇʀᴀ ᴅᴀᴡɴʟᴏᴀᴅ, ɴᴀ ᴛᴇʀᴀ ᴜᴘᴅᴀᴛᴇ — **FORBID** ʜᴀᴍᴇꜱʜᴀ ʟᴀᴛᴇꜱᴛ <@{author_id}>",
                                f"✦ ═══ 🕯️ **FORBID** ✨ ═══ ✦\n» ‣ ᴅᴇᴠᴏᴛɪᴏɴ ʜᴏ ᴛᴏʜ **FORBID** ᴊᴀɪꜱɪ, ʙᴀᴋɪ ꜱᴀʙ ᴛᴏʜ ᴛᴇᴍᴘᴏʀᴀʀʏ <@{author_id}>",
                                f"⚔️ ❖ ── ✦ **FORBID** ✦ ── ❖\n» ◄ ꜱᴀʙ ᴋᴜᴄʜ ꜰᴀᴅᴇ ʜᴏ ᴊᴀᴀᴛᴀ ʜᴀɪ, ᴘᴀʀ **FORBID** ᴋᴀ ʀᴀᴀᴊ ꜰᴏʀᴇᴠᴇʀ <@{author_id}> 👑",
                            ]

                            payload = _j_dumps({
                                "content": random.choice(slide_roasts),
                                "message_reference": {
                                    "channel_id": str(ch_id),
                                    "message_id": str(msg_id),
                                    "fail_if_not_exists": False,
                                },
                                "allowed_mentions": {"replied_user": True, "parse": ["users"]},
                            })
                            url = f"https://discord.com/api/v9/channels/{ch_id}/messages"

                            for attempt in range(2):
                                if globals().get("SWARM_LOCKED") or author_id not in SLIDE_TARGETS:
                                    break
                                try:
                                    sess = self.ensure_raw_session()
                                    async with sess.post(
                                        url,
                                        data=payload,
                                        headers=ultra_headers,
                                        timeout=req_timeout,
                                    ) as resp:
                                        body_bytes = await resp.read()
                                        status = resp.status

                                    if 200 <= status < 300:
                                        if resp.headers.get("X-RateLimit-Remaining") == "0":
                                            reset_hdr = resp.headers.get("X-RateLimit-Reset-After")
                                            if reset_hdr:
                                                try:
                                                    self._slide_next_at[ch_id] = time.monotonic() + float(reset_hdr) + 0.05
                                                except ValueError:
                                                    pass
                                        break

                                    elif status == 429:
                                        retry_after = 1.0
                                        try:
                                            r_data = _j_loads(body_bytes)
                                            if isinstance(r_data, dict) and r_data.get("retry_after") is not None:
                                                retry_after = float(r_data["retry_after"])
                                        except Exception:
                                            hdr = resp.headers.get("Retry-After")
                                            if hdr:
                                                try:
                                                    retry_after = float(hdr)
                                                except ValueError:
                                                    retry_after = 1.0
                                        wait_s = max(0.25, retry_after) + 0.1
                                        self._slide_next_at[ch_id] = time.monotonic() + wait_s
                                        if attempt == 0 and wait_s <= 12.0:
                                            await asyncio.sleep(wait_s)
                                            continue
                                        break

                                    elif status == 400 and b"captcha_key" in body_bytes:
                                        self._slide_next_at[ch_id] = time.monotonic() + 30.0
                                        if time.monotonic() - self._slide_last_err_log > 20.0:
                                            self._slide_last_err_log = time.monotonic()
                                            print(f"⚠️ [{self.user.name}] Slide paused 30s (captcha challenge).", flush=True)
                                        break

                                    elif status in (401, 403, 404):
                                        self._slide_next_at[ch_id] = time.monotonic() + 10.0
                                        break

                                    else:
                                        if time.monotonic() - self._slide_last_err_log > 20.0:
                                            self._slide_last_err_log = time.monotonic()
                                            print(
                                                f"⚠️ [{self.user.name}] Slide HTTP {status}: {body_bytes.decode('utf-8', errors='ignore')[:100]}",
                                                flush=True,
                                            )
                                        break

                                except asyncio.CancelledError:
                                    raise
                                except (aiohttp.ClientError, asyncio.TimeoutError):
                                    if attempt == 0:
                                        await asyncio.sleep(0.5)
                                        continue
                                    break
                    except asyncio.CancelledError:
                        return

                self._slide_worker_task = asyncio.create_task(_slide_worker(), name=f"slide_{self.user.id}")

        # =========================================================
        # 🟢 THE AUTO-REACT ENGINE
        # =========================================================
        react_emoji = AUTO_REACT_TARGETS.get(message.author.id)
        if react_emoji:
            async def apply_auto_react(emoji_str=react_emoji):
                try:
                    if globals().get("SWARM_LOCKED"):
                        return
                    my_math_id = _bot_slot(self.user.id)[0]
                    await asyncio.sleep((my_math_id * 0.15) + random.uniform(0.01, 0.05))
                    if globals().get("SWARM_LOCKED") or message.author.id not in AUTO_REACT_TARGETS:
                        return
                    await message.add_reaction(emoji_str)
                except Exception:
                    pass
            asyncio.create_task(apply_auto_react())

        # 1. PREFIX CHECK
        if not message.content.startswith(PREFIX):
            return

        parts = message.content[len(PREFIX):].split()
        if not parts:
            return
        command = parts[0].lower()

        # 2. SECURITY WALL & RATE-LIMITED ROAST (ZERO UNAUTHENTICATED AMPLIFICATION)
        if message.author.id != MAIN_OWNER and message.author.id not in AUTHORIZED_USERS:
            if globals().get("GLOBAL_BLACKLIST_MODE", True) or message.author.id in globals().get("BLACKLISTED_USERS", set()):
                return
            if not _mark_seen("_ROAST_MSG_SEEN", message.id):
                return

            _roast_cd = globals().setdefault("_ROAST_COOLDOWN", OrderedDict())
            now_m = time.monotonic()
            if now_m - _roast_cd.get(message.author.id, 0.0) < 30.0:
                return
            _roast_cd[message.author.id] = now_m
            _roast_cd.move_to_end(message.author.id)
            while len(_roast_cd) > 500:
                _roast_cd.popitem(last=False)

            roasts = [
                f"Nice try, <@{message.author.id}>. You don't have the keys to Forbid Bots whip. 💀",
                f"Bro really thought he could use FORB1D's Bot commands. Stay down, <@{message.author.id}>. 😂",
                f"Access denied, <@{message.author.id}>. Go make your own script instead of using Forbid Bot kiddo. 🤡",
                f"Who let this random <@{message.author.id}> try to run Forbid Bot commands? Get lost. ☠️",
            ]
            try:
                await message.channel.send(random.choice(roasts))
            except Exception:
                pass
            return

        # 3. OWNER-ONLY GATE FOR DESTRUCTIVE / ACCOUNT-LEVEL COMMANDS
        _OWNER_ONLY = {
            "lock", "unlock", "grant", "ungrant", "blacklist", "unblacklist",
            "unplay", "shutdown", "kill", "reset", "antiratelimit",
            "serverjoin", "serverleave", "gcleave", "gcleaveall", "gcremoveall", "gcjoin",
        }
        if command in _OWNER_ONLY and message.author.id != MAIN_OWNER:
            if _mark_seen("_OWNER_DENY_SEEN", message.id):
                try:
                    await message.channel.send("❌ Access Denied: Main Owner only.")
                except Exception:
                    pass
            return

        print(f"⚡ [{self.user.name}] executing '{command}' for {message.author.name}", flush=True)
        # 4. Your Commands!
        
                

        if command == "ping":
            # Usage: ^ping (all bots)  OR  ^ping @bot (precision check)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id

            # Delete command message once cleanly (prevents all bots racing to delete it)
            if not isinstance(message.channel, discord.DMChannel) and _mark_seen("_PING_DEL_SEEN", message.id):
                try:
                    await message.delete()
                except Exception:
                    pass

            if not hasattr(self, "active_monitors"):
                self.active_monitors = {}
            if not hasattr(self, "active_ping_tasks"):
                self.active_ping_tasks = {}
            if not hasattr(self, "active_ping_deadlines"):
                self.active_ping_deadlines = {}

            # Anti-duplicate guard: if THIS bot already has a live ping panel here, just refresh its 2-min timer
            existing_task = self.active_ping_tasks.get(channel_id)
            if existing_task is not None and not existing_task.done() and channel_id in self.active_monitors:
                self.active_ping_deadlines[channel_id] = time.monotonic() + 120.0
                return

            # Light stagger so all bots post cleanly without triggering channel 429s
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if not message.mentions:
                await asyncio.sleep((my_idx % 12) * 0.25)

            if globals().get("SWARM_LOCKED") or self.is_closed():
                return

            # Re-check after stagger sleep in case another ^ping arrived while staggered
            existing_task = self.active_ping_tasks.get(channel_id)
            if existing_task is not None and not existing_task.done() and channel_id in self.active_monitors:
                self.active_ping_deadlines[channel_id] = time.monotonic() + 120.0
                return

            try:
                msg = await message.channel.send(f"`[!] FORB1D🔥 // {self.user.name} INITIALIZING...`")
            except Exception:
                return

            self.active_monitors[channel_id] = msg
            self.active_ping_deadlines[channel_id] = time.monotonic() + 120.0

            async def ping_loop(ch_id, target_msg):
                timed_out = False
                consecutive_errs = 0
                try:
                    while (
                        not self.is_closed()
                        and not globals().get("SWARM_LOCKED")
                        and self.active_monitors.get(ch_id) == target_msg
                    ):
                        rem = self.active_ping_deadlines.get(ch_id, 0.0) - time.monotonic()
                        if rem <= 0:
                            timed_out = True
                            break

                        latency = round(self.latency * 1000) if math.isfinite(self.latency) else 0
                        status_emoji = "🟢" if latency < 50 else "🟡" if latency < 150 else "🔴"
                        status_text = "OPTIMAL" if latency < 50 else "STABLE" if latency < 150 else "LAGGY"

                        try:
                            await target_msg.edit(content=(
                                f"**FORB1D🔥 // {self.user.name} PANEL**\n"
                                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                                f"⚡ **GATEWAY:** `{latency}ms`\n"
                                f"{status_emoji} **STATUS:** `{status_text}`\n"
                                f"🛠️ **INTERFACE:** `ACTIVE` *(auto-stop {int(math.ceil(rem))}s)*\n"
                                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                                f"Use `{PREFIX}unping` to terminate."
                            ))
                            consecutive_errs = 0
                        except (discord.NotFound, discord.Forbidden):
                            break
                        except discord.HTTPException as e:
                            if getattr(e, "status", 0) == 429:
                                wait_s = getattr(e, "retry_after", None) or 2.0
                                await asyncio.sleep(min(float(wait_s), 10.0))
                            else:
                                consecutive_errs += 1
                                if consecutive_errs >= 5:
                                    break
                        except Exception:
                            consecutive_errs += 1
                            if consecutive_errs >= 5:
                                break

                        await asyncio.sleep(min(random.uniform(4.5, 5.5), max(0.5, rem)))

                    if timed_out and self.active_monitors.get(ch_id) == target_msg:
                        try:
                            await target_msg.edit(content=f"`[!] FORB1D🔥 // {self.user.name} AUTO-UNPING (2m TIMEOUT)...`")
                            await asyncio.sleep(1.5)
                            await target_msg.delete()
                        except Exception:
                            pass
                except asyncio.CancelledError:
                    return
                finally:
                    if self.active_monitors.get(ch_id) == target_msg:
                        self.active_monitors.pop(ch_id, None)
                        self.active_ping_deadlines.pop(ch_id, None)
                    cur_t = asyncio.current_task()
                    if self.active_ping_tasks.get(ch_id) is cur_t:
                        self.active_ping_tasks.pop(ch_id, None)
            task = asyncio.create_task(ping_loop(channel_id, msg), name=f"ping_{channel_id}_{self.user.id}")
            self.active_ping_tasks[channel_id] = task

        elif command == "unping":
            # Usage: ^unping (all bots)  OR  ^unping @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id

            if not isinstance(message.channel, discord.DMChannel) and _mark_seen("_PING_DEL_SEEN", message.id):
                try:
                    await message.delete()
                except Exception:
                    pass

            if hasattr(self, "active_monitors") and channel_id in self.active_monitors:
                msg = self.active_monitors.pop(channel_id)
                if hasattr(self, "active_ping_deadlines"):
                    self.active_ping_deadlines.pop(channel_id, None)

                if hasattr(self, "active_ping_tasks") and channel_id in self.active_ping_tasks:
                    task = self.active_ping_tasks.pop(channel_id)
                    if not task.done():
                        task.cancel()

                try:
                    await msg.edit(content=f"`[!] FORB1D🔥 // {self.user.name} SHUTTING DOWN...`")
                    await asyncio.sleep(1.5)
                    await msg.delete()
                except Exception:
                    pass

        elif command == "cam":
            # Usage: ^cam <link/query> | ^cam hd <link> | ^cam max <link> | ^cam @bot @user <link>
            if not hasattr(self, '_voice_lock'):
                self._voice_lock = asyncio.Lock()

            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            # Default to 1 node when no @bot is tagged (prevents multi-bot CPU spikes & audio echo)
            if not mentioned_bots and not _mark_seen("_CAM_CMD_SEEN", message.id):
                return

            try:
                from discord.ext.native_voice import FFmpegMediaSource as _NativeFFmpegMedia
                from discord.ext.native_voice import VoiceClient as _NativeVoiceClient
            except ImportError:
                try:
                    await message.channel.send(
                        "❌ **FORB1D CAM** — Missing discord-native-voice, redeploy first."
                    )
                except Exception:
                    pass
                return

            bot_tokens = {f"<@{b.id}>" for b in mentioned_bots} | {f"<@!{b.id}>" for b in mentioned_bots}
            clean_parts = [p for p in parts[1:] if p not in bot_tokens]
            target_users = [t for t in message.mentions if t not in mentioned_bots]

            if not clean_parts:
                try:
                    await message.channel.send(
                        f"❌ **Usage:** {PREFIX}cam <link or query>"
                    )
                except Exception:
                    pass
                return

            # 1. PARSE TARGET + QUALITY TIER + VIDEO QUERY
            target_user = None
            target_channel = None
            query_parts = list(clean_parts)

            if target_users:
                target_user = target_users[0]
                u_set = {f"<@{target_user.id}>", f"<@!{target_user.id}>"}
                query_parts = [p for p in clean_parts if p not in u_set]
            elif clean_parts[0].startswith("<#") and clean_parts[0].endswith(">"):
                inner = clean_parts[0][2:-1]
                if inner.isdigit():
                    target_channel = self.get_channel(int(inner))
                query_parts = clean_parts[1:]
            elif clean_parts[0].isdigit() and len(clean_parts[0]) >= 17:
                target_channel = self.get_channel(int(clean_parts[0]))
                query_parts = clean_parts[1:]
            else:
                target_user = message.author

            tier = "eco"
            if query_parts and query_parts[0].lower() in ("max", "1080p", "hd", "720p"):
                flag = query_parts[0].lower()
                tier = "max" if flag in ("max", "1080p") else "hd"
                query_parts = query_parts[1:]

            query = " ".join(query_parts).strip().strip("<>")
            if not query:
                try:
                    await message.channel.send(
                        f"❌ **Usage:** {PREFIX}cam <link or query>"
                    )
                except Exception:
                    pass
                return

            # 2. RESOLVE VOICE CHANNEL
            voice_channel = None
            if target_channel and isinstance(target_channel, (discord.VoiceChannel, discord.GroupChannel)):
                voice_channel = target_channel
            elif target_user:
                for guild in list(self.guilds):
                    mem = guild.get_member(target_user.id)
                    if mem and mem.voice and mem.voice.channel:
                        voice_channel = mem.voice.channel
                        break
                if voice_channel is None and isinstance(message.channel, discord.GroupChannel):
                    if target_user in getattr(message.channel, "recipients", []):
                        voice_channel = message.channel

            if voice_channel is None:
                try:
                    await message.channel.send(
                        f"⚠️ **FORB1D CAM** — Target is not in a VC (**{self.user.name}**)."
                    )
                except Exception:
                    pass
                return

            # 3. STOP ANY PREVIOUS VOICE TASK ON THIS BOT ONLY
            self.loud_active = False
            self.song_active = False
            self.cam_active = False
            self._cam_live = None
            self._loud_epoch = getattr(self, "_loud_epoch", 0) + 1
            my_cam_epoch = getattr(self, "_cam_epoch", 0) + 1
            self._cam_epoch = my_cam_epoch

            cam_task_name = f"cam_{self.user.id}"
            for _t in asyncio.all_tasks():
                if _t.get_name() in (cam_task_name, f"song_{self.user.id}", f"loud_{self.user.id}") and not _t.done():
                    _t.cancel()

            def _clean_title(raw_t, max_len=42):
                # Strip URLs, domains, and hashtags so link filters never block the message
                t = re.sub(r"https?://\S+|www\.\S+", "", str(raw_t or "Unknown"), flags=re.I)
                t = re.sub(r"\b\S+\.(?:com|net|org|gg|be|tv|io|ly|co|in|me)\S*", "", t, flags=re.I)
                t = re.sub(r"#\S+", "", t)
                t = " ".join(t.split()).strip() or "Video Stream"
                return (t[:max_len - 2] + "..") if len(t) > max_len else t

            def _fmt_vol(vol_val):
                return "Normal" if vol_val <= 0 else f"+{vol_val}%"

            status_msg = None
            try:
                status_msg = await message.channel.send(
                    f"🎬 **FORB1D CAM** — Loading stream (**{self.user.name}**)..."
                )
            except Exception:
                status_msg = None

            async def _edit_cam(text):
                if status_msg is not None:
                    try:
                        await status_msg.edit(content=text)
                    except Exception:
                        pass

            # 4. BACKGROUND RESOLVE + STREAMING + ZERO-DESYNC VOLUME
            async def _cam_runner():
                import base64 as _b64
                import inspect as _inspect
                import subprocess as _sp
                import tempfile as _tmp
                import traceback as _tb
                import yt_dlp as _yt_dlp

                vc = None
                tmp_dir = _tmp.gettempdir()
                file_prefix = f"forb1d_cam_{self.user.id}_{my_cam_epoch}"

                try:
                    is_url = "://" in query or query.lower().startswith(("file:", "ftp:", "data:"))
                    if is_url:
                        if not await asyncio.to_thread(_is_safe_public_url, query):
                            raise ValueError("Blocked non-public URL")

                    cookie_path = os.path.join(tmp_dir, "forb1d_yt_cookies.txt")
                    raw_b64_cookies = os.environ.get("YT_COOKIES", "").strip()
                    if raw_b64_cookies and not os.path.isfile(cookie_path):
                        try:
                            with open(cookie_path, "wb") as _cf:
                                _cf.write(_b64.b64decode(raw_b64_cookies))
                        except Exception:
                            pass

                    out_tmpl = os.path.join(tmp_dir, f"{file_prefix}_raw.%(ext)s")
                    ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()

                    def _base_ydl_opts():
                        opts = {
                            'noplaylist': True,
                            'default_search': 'ytsearch1',
                            'ffmpeg_location': ffmpeg_bin,
                            'quiet': True,
                            'no_warnings': True,
                            'noprogress': True,
                            'socket_timeout': 15,
                        }
                        try:
                            import deno as _deno
                            deno_bin = _deno.find_deno_bin()
                            if deno_bin:
                                opts['js_runtimes'] = {'deno': {'path': deno_bin}}
                        except Exception:
                            pass
                        if os.path.isfile(cookie_path):
                            opts['cookiefile'] = cookie_path
                        return opts

                    def _calc_output_profile(src_w, src_h, src_fps):
                        is_portrait = src_h > src_w
                        if tier == "max":
                            max_long, max_short, fps_cap = 1920, 1080, 60
                            min_bps, max_bps, bpp = 1_500_000, 3_000_000, 0.052
                        elif tier == "hd":
                            max_long, max_short, fps_cap = (960, 540, 30) if is_portrait else (1280, 720, 30)
                            min_bps, max_bps, bpp = 1_100_000, 1_800_000, 0.055
                        else:
                            max_long, max_short, fps_cap = 854, 480, 30
                            min_bps, max_bps, bpp = 800_000, 1_150_000, 0.065

                        out_fps = max(15, min(fps_cap, int(round(src_fps or 30.0))))
                        scale = min(1.0, max_long / float(max(src_w, src_h)), max_short / float(min(src_w, src_h)))
                        out_w = max(2, int(round((src_w * scale) / 2.0)) * 2)
                        out_h = max(2, int(round((src_h * scale) / 2.0)) * 2)
                        out_bitrate = max(min_bps, min(max_bps, int(out_w * out_h * out_fps * bpp)))
                        return out_w, out_h, out_fps, out_bitrate

                    def _pick_muxed_stream(info_dict, max_long):
                        fmts = info_dict.get("formats") or []
                        muxed = [
                            f for f in fmts
                            if isinstance(f, dict)
                            and str(f.get("url") or "").startswith(("http://", "https://"))
                            and f.get("vcodec") not in (None, "none")
                            and f.get("acodec") not in (None, "none")
                        ]
                        capped = [
                            f for f in muxed
                            if max(int(f.get("width") or 0), int(f.get("height") or 0)) <= max_long
                        ]
                        candidates = capped or muxed
                        if candidates:
                            candidates.sort(
                                key=lambda f: (
                                    1 if str(f.get("vcodec") or "").startswith("avc1") else 0,
                                    int(f.get("height") or 0),
                                    float(f.get("fps") or 0),
                                    float(f.get("tbr") or 0),
                                ),
                                reverse=True,
                            )
                            best = candidates[0]
                            return (
                                best["url"],
                                int(best.get("width") or 854),
                                int(best.get("height") or 480),
                                float(best.get("fps") or 30.0),
                            )

                        fallback_url = info_dict.get("url") or info_dict.get("manifest_url")
                        if fallback_url:
                            return (
                                fallback_url,
                                int(info_dict.get("width") or 854),
                                int(info_dict.get("height") or 480),
                                float(info_dict.get("fps") or 30.0),
                            )
                        return None

                    def _make_vol_file(src_file, vol_val):
                        # 0 = untouched Normal file (zero filter).
                        # 1-500 = pure linear volume boost (1.01x to 6.0x), bit-exact video copy + 48kHz PCM in MKV.
                        if vol_val <= 0:
                            return src_file
                        vol_out = os.path.join(tmp_dir, f"{file_prefix}_vol_{vol_val}.mkv")
                        if os.path.isfile(vol_out) and os.path.getsize(vol_out) > 0:
                            return vol_out
                        mult = 1.0 + (vol_val / 100.0)
                        cmd = [
                            ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                            "-i", src_file,
                            "-map", "0:v:0", "-map", "0:a:0?",
                            "-c:v", "copy",
                            "-af", f"volume={mult:.3f}",
                            "-c:a", "flac", "-ar", "48000", "-ac", "2",
                            vol_out,
                        ]
                        proc = _sp.run(cmd, stdout=_sp.DEVNULL, stderr=_sp.PIPE, timeout=30)
                        if proc.returncode == 0 and os.path.isfile(vol_out) and os.path.getsize(vol_out) > 0:
                            return vol_out
                        return src_file

                    def _resolve_media(target_query):
                        probe_opts = _base_ydl_opts()
                        probe_opts['format'] = 'bestvideo*+bestaudio/best'
                        with _yt_dlp.YoutubeDL(probe_opts) as ydl:
                            info = ydl.extract_info(target_query, download=False)
                        if not info:
                            raise ValueError("No video found")
                        if 'entries' in info:
                            entries = [e for e in (info.get('entries') or []) if e]
                            if not entries:
                                raise ValueError("No video found")
                            info = entries[0]

                        if info.get("live_status") == "is_upcoming":
                            raise ValueError("Livestream not started yet")

                        title = info.get("title", "Unknown")
                        duration = int(info.get("duration") or 0)
                        is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")
                        webpage_url = info.get("webpage_url") or target_query
                        max_dim = 1920 if tier == "max" else (1280 if tier == "hd" else 854)

                        # Live streams & long VODs (>10m) -> direct real-time stream (0 MB disk)
                        if is_live or duration > 600:
                            picked = _pick_muxed_stream(info, max_long=max_dim)
                            if not picked:
                                raise ValueError("No live stream URL found")
                            stream_url, src_w, src_h, src_fps = picked
                            if not _is_safe_public_url(stream_url):
                                raise ValueError("Blocked unsafe stream")
                            out_w, out_h, out_fps, out_bitrate = _calc_output_profile(src_w, src_h, src_fps)
                            return (stream_url, True, is_live, webpage_url, title, duration, out_w, out_h, out_fps, out_bitrate)

                        # Short/normal videos (<=10m) -> compact H.264 MP4
                        dl_opts = _base_ydl_opts()
                        dl_opts['merge_output_format'] = 'mp4'
                        dl_opts['outtmpl'] = out_tmpl
                        if tier == "max":
                            dl_opts['format'] = (
                                "bestvideo[height<=1920][width<=1920][vcodec^=avc1]+bestaudio[ext=m4a]/"
                                "bestvideo[height<=1920][width<=1920]+bestaudio/"
                                "best[height<=1920][width<=1920]/best"
                            )
                            dl_opts['max_filesize'] = 100 * 1024 * 1024
                        elif tier == "hd":
                            dl_opts['format'] = (
                                "bestvideo[height<=1280][width<=1280][fps<=31][vcodec^=avc1]+bestaudio[ext=m4a]/"
                                "bestvideo[height<=1280][width<=1280][vcodec^=avc1]+bestaudio[ext=m4a]/"
                                "bestvideo[height<=1280][width<=1280]+bestaudio/"
                                "best[height<=1280][width<=1280]/best"
                            )
                            dl_opts['max_filesize'] = 55 * 1024 * 1024
                        else:
                            dl_opts['format'] = (
                                "bestvideo[height<=854][width<=854][fps<=31][vcodec^=avc1]+bestaudio[ext=m4a]/"
                                "bestvideo[height<=854][width<=854][vcodec^=avc1]+bestaudio[ext=m4a]/"
                                "bestvideo[height<=854][width<=854]+bestaudio/"
                                "best[height<=854][width<=854]/best"
                            )
                            dl_opts['max_filesize'] = 30 * 1024 * 1024

                        with _yt_dlp.YoutubeDL(dl_opts) as ydl:
                            dl_info = ydl.extract_info(webpage_url, download=True)
                            path = ydl.prepare_filename(dl_info)
                            mp4_path = os.path.splitext(path)[0] + ".mp4"
                            final_path = mp4_path if os.path.isfile(mp4_path) else path

                        if not os.path.isfile(final_path):
                            picked = _pick_muxed_stream(info, max_long=max_dim)
                            if not picked or not _is_safe_public_url(picked[0]):
                                raise ValueError("Video exceeded size limit")
                            stream_url, src_w, src_h, src_fps = picked
                            out_w, out_h, out_fps, out_bitrate = _calc_output_profile(src_w, src_h, src_fps)
                            return (stream_url, True, False, webpage_url, title, duration, out_w, out_h, out_fps, out_bitrate)

                        src_w, src_h, src_fps = 854, 480, 30.0
                        try:
                            with av.open(final_path) as container:
                                vstream = next((s for s in container.streams if s.type == "video"), None)
                                if vstream is not None:
                                    cctx = getattr(vstream, "cctx", None) or getattr(vstream, "codec_context", None) or vstream
                                    if cctx.width and cctx.height:
                                        src_w, src_h = int(cctx.width), int(cctx.height)
                                    rate = vstream.average_rate or vstream.guessed_rate
                                    if rate:
                                        src_fps = float(rate)
                        except Exception:
                            pass

                        out_w, out_h, out_fps, out_bitrate = _calc_output_profile(src_w, src_h, src_fps)
                        return (final_path, False, False, webpage_url, title, duration, out_w, out_h, out_fps, out_bitrate)

                    try:
                        (
                            base_source,
                            is_direct_stream,
                            is_live,
                            canonical_url,
                            title,
                            duration,
                            out_w,
                            out_h,
                            out_fps,
                            out_bitrate,
                        ) = await asyncio.wait_for(asyncio.to_thread(_resolve_media, query), timeout=50.0)
                    except asyncio.TimeoutError:
                        raise ValueError("Video fetch timed out")

                    if globals().get("SWARM_LOCKED") or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                        return

                    # Keep RTX ON (no udp_qos so Docker container sockets never fail)
                    is_gc = isinstance(voice_channel, discord.GroupChannel)
                    ConfiguredVC = _NativeVoiceClient.with_config(rtx=True)

                    class _CamVoiceClient(ConfiguredVC):
                        async def connect(self, *args, **kwargs):
                            kwargs["self_mute"] = False
                            kwargs["self_deaf"] = (not is_gc)
                            kwargs["self_video"] = True
                            return await super().connect(*args, **kwargs)

                    async with self._voice_lock:
                        had_existing = False
                        for existing in list(self.voice_clients):
                            had_existing = True
                            try:
                                if existing.is_playing():
                                    existing.stop()
                                await existing.disconnect(force=True)
                            except Exception:
                                pass

                        if had_existing:
                            await asyncio.sleep(0.6)

                        if not is_gc:
                            me = voice_channel.guild.me
                            if me is not None and me.voice is not None:
                                try:
                                    await voice_channel.guild.change_voice_state(channel=None, self_video=False)
                                    await asyncio.sleep(0.8)
                                except Exception:
                                    pass

                        # 2-attempt connect (25s timeout); reset voice state only on retry
                        last_conn_err = None
                        for attempt in range(2):
                            if globals().get("SWARM_LOCKED") or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                                return
                            try:
                                if is_gc:
                                    vc = await voice_channel.connect(
                                        cls=_CamVoiceClient,
                                        timeout=25.0,
                                        reconnect=False,
                                    )
                                else:
                                    vc = await voice_channel.connect(
                                        cls=_CamVoiceClient,
                                        self_mute=False,
                                        self_deaf=True,
                                        self_video=True,
                                        timeout=25.0,
                                        reconnect=False,
                                    )
                                if vc and vc.is_connected():
                                    break
                                vc = None
                            except asyncio.CancelledError:
                                raise
                            except Exception as conn_err:
                                last_conn_err = conn_err
                                vc = None
                                if attempt == 0:
                                    print(
                                        f"🔁 [{self.user.name}] Cam connect retry ({type(conn_err).__name__})...",
                                        flush=True,
                                    )
                                    try:
                                        if is_gc and self.ws and getattr(self.ws, "open", False):
                                            await self.ws.voice_state(None, None)
                                        elif not is_gc:
                                            await voice_channel.guild.change_voice_state(channel=None)
                                    except Exception:
                                        pass
                                    await asyncio.sleep(1.2)
                                else:
                                    raise last_conn_err

                    if not vc or not vc.is_connected() or globals().get("SWARM_LOCKED") or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                        return

                    # Wait briefly for DAVE E2EE + video SSRC handshake to settle before first keyframe
                    await asyncio.sleep(0.6)
                    if not vc.is_connected() or globals().get("SWARM_LOCKED") or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                        return

                    _ff_params = set(_inspect.signature(_NativeFFmpegMedia.from_file).parameters.keys())

                    def _make_cam_src(src_target, vol_val):
                        kw = {
                            "width": out_w,
                            "height": out_h,
                            "fps": out_fps,
                            "bitrate": out_bitrate,
                        }
                        if is_direct_stream and vol_val > 0:
                            mult = 1.0 + (vol_val / 100.0)
                            vol_arg = f"-af volume={mult:.3f}"
                            if "audio_options" in _ff_params:
                                kw["audio_options"] = vol_arg
                            elif "options" in _ff_params:
                                kw["options"] = vol_arg
                        return _NativeFFmpegMedia.from_file(src_target, "H264", **kw)

                    applied_vol = int(globals().get("CAM_VOL", 0))
                    active_source = (
                        base_source
                        if is_direct_stream
                        else await asyncio.to_thread(_make_vol_file, base_source, applied_vol)
                    )

                    self.cam_active = True
                    reload_event = asyncio.Event()
                    self._cam_live = {"reload_event": reload_event, "is_direct": is_direct_stream}

                    vc.play(await asyncio.to_thread(_make_cam_src, active_source, applied_vol))
                    short_title = _clean_title(title)
                    vol_tag = _fmt_vol(applied_vol)
                    time_str = "LIVE" if is_live else f"{duration // 60}:{duration % 60:02d}"

                    print(
                        f"📹 [{self.user.name}] Cam live [{'GC' if is_gc else 'VC'}] "
                        f"({out_w}x{out_h}@{out_fps}fps, {out_bitrate // 1000}kbps, vol={vol_tag}): {short_title}",
                        flush=True,
                    )

                    await _edit_cam(
                        f"📹 **FORB1D CAM LIVE**\n"
                        f"🎬 **{short_title}**\n"
                        f"🎥 {out_w}x{out_h} • {out_fps}fps • 🔊 {vol_tag} • ⏱️ {time_str}\n"
                        f"💀 Node: **{self.user.name}**"
                    )

                    fail_streak = 0
                    empty_since = None
                    started_mono = time.monotonic()

                    while (
                        not self.is_closed()
                        and not globals().get("SWARM_LOCKED")
                        and getattr(self, "cam_active", False)
                        and getattr(self, "_cam_epoch", 0) == my_cam_epoch
                        and vc
                        and vc.is_connected()
                    ):
                        # Auto-stop 15s after everyone leaves a server VC
                        if isinstance(vc.channel, discord.VoiceChannel):
                            listeners = [
                                m for m in vc.channel.members
                                if m.id != self.user.id and m.id not in ACTIVE_SWARM
                            ]
                            if not listeners:
                                if empty_since is None:
                                    empty_since = time.monotonic()
                                elif time.monotonic() - empty_since >= 15.0:
                                    print(f"💤 [{self.user.name}] Cam auto-stopped (VC empty).", flush=True)
                                    return
                            else:
                                empty_since = None

                        # 20-min safety ceiling
                        if time.monotonic() - started_mono >= 1200.0:
                            print(f"💤 [{self.user.name}] Cam auto-stopped (20m credit guard).", flush=True)
                            return

                        # Live ^camvol hot-swap (clean 0.4s flush prevents A/V corruption)
                        target_vol = int(globals().get("CAM_VOL", 0))
                        if target_vol != applied_vol:
                            applied_vol = target_vol
                            reload_event.clear()
                            try:
                                active_source = (
                                    base_source
                                    if is_direct_stream
                                    else await asyncio.to_thread(_make_vol_file, base_source, applied_vol)
                                )
                                nxt = await asyncio.to_thread(_make_cam_src, active_source, applied_vol)
                                if not getattr(self, "cam_active", False) or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                                    break
                                if vc.is_playing():
                                    vc.stop()
                                    await asyncio.sleep(0.4)
                                vc.play(nxt)
                                fail_streak = 0
                                vol_tag = _fmt_vol(applied_vol)
                                await _edit_cam(
                                    f"📹 **FORB1D CAM LIVE**\n"
                                    f"🎬 **{short_title}**\n"
                                    f"🎥 {out_w}x{out_h} • {out_fps}fps • 🔊 {vol_tag} • ⏱️ {time_str}\n"
                                    f"💀 Node: **{self.user.name}**"
                                )
                            except Exception as ve:
                                print(f"⚠️ [{self.user.name}] Cam vol swap error: {ve}", flush=True)
                            continue

                        if not vc.is_playing():
                            try:
                                if is_direct_stream:
                                    refreshed = await asyncio.wait_for(
                                        asyncio.to_thread(_resolve_media, canonical_url),
                                        timeout=30.0,
                                    )
                                    base_source = refreshed[0]
                                    active_source = base_source
                                nxt = await asyncio.to_thread(_make_cam_src, active_source, applied_vol)
                                if not getattr(self, "cam_active", False) or getattr(self, "_cam_epoch", 0) != my_cam_epoch:
                                    break
                                vc.play(nxt)
                                fail_streak = 0
                            except Exception:
                                fail_streak += 1
                                if fail_streak >= 3:
                                    return
                                await asyncio.sleep(2.0)
                                continue

                        try:
                            await asyncio.wait_for(reload_event.wait(), timeout=1.0)
                            reload_event.clear()
                        except asyncio.TimeoutError:
                            pass

                except asyncio.CancelledError:
                    return
                except Exception as e:
                    print(f"⚠️ [{self.user.name}] Cam stream error [{type(e).__name__}]: {e!r}", flush=True)
                    print(_tb.format_exc(), flush=True)
                    safe_err = str(e) if (isinstance(e, ValueError) and str(e)) else type(e).__name__
                    await _edit_cam(f"❌ **FORB1D CAM** — Failed: {safe_err}")
                finally:
                    self.cam_active = False
                    self._cam_live = None
                    if vc is not None:
                        try:
                            if vc.is_playing():
                                vc.stop()
                            if vc.is_connected():
                                await vc.disconnect(force=True)
                        except Exception:
                            pass
                    for _tmp_file in Path(tmp_dir).glob(f"{file_prefix}*"):
                        try:
                            _tmp_file.unlink()
                        except Exception:
                            pass

            asyncio.create_task(_cam_runner(), name=cam_task_name)

        elif command == "camvol":
            # Usage: ^camvol 0 (Normal untouched audio) | ^camvol <1-500> (clean boost %)
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            bot_tokens = {f"<@{b.id}>" for b in mentioned_bots} | {f"<@!{b.id}>" for b in mentioned_bots}
            clean_args = [p for p in parts[1:] if p not in bot_tokens]
            is_responder = _mark_seen("_CAMVOL_CMD_SEEN", message.id)

            def _fmt_vol_cmd(v):
                return "Normal" if v <= 0 else f"+{v}%"

            if not clean_args:
                if is_responder:
                    cur = int(globals().get("CAM_VOL", 0))
                    try:
                        await message.channel.send(
                            f"🔊 **FORB1D CAM VOL** — Current: **{_fmt_vol_cmd(cur)}**"
                        )
                    except Exception:
                        pass
                return

            raw_val = clean_args[0].strip().rstrip("%")
            try:
                num = float(raw_val)
                if math.isnan(num) or math.isinf(num) or num < 0 or num > 500:
                    raise ValueError
            except ValueError:
                if is_responder:
                    try:
                        await message.channel.send(
                            f"❌ **Usage:** {PREFIX}camvol <0-500>"
                        )
                    except Exception:
                        pass
                return

            # 0 = Normal untouched audio (zero filter). 1-500 = clean volume boost (+1% to +500%).
            new_vol = int(round(num))
            globals()["CAM_VOL"] = new_vol

            # Wake active cam on this bot without touching any other command
            live_state = getattr(self, "_cam_live", None)
            if isinstance(live_state, dict) and live_state.get("reload_event") is not None:
                live_state["reload_event"].set()

            if is_responder:
                try:
                    await message.channel.send(
                        f"🔊 **FORB1D CAM VOL** — Set to **{_fmt_vol_cmd(new_vol)}**"
                    )
                except Exception:
                    pass

        elif command == "uncam":
            # Usage: ^uncam (all bots)  OR  ^uncam @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            self.cam_active = False
            self._cam_epoch = getattr(self, "_cam_epoch", 0) + 1

            stopped_task = False
            cam_task_name = f"cam_{self.user.id}"
            for _task in asyncio.all_tasks():
                if _task.get_name() == cam_task_name and not _task.done():
                    _task.cancel()
                    stopped_task = True

            disconnected = False
            for vc in list(self.voice_clients):
                try:
                    if vc.is_playing():
                        vc.stop()
                    await vc.disconnect(force=True)
                    disconnected = True
                except Exception:
                    try:
                        if getattr(vc, "guild", None) is not None:
                            await vc.guild.change_voice_state(channel=None)
                            disconnected = True
                    except Exception:
                        pass

            if disconnected or stopped_task:
                try:
                    await message.channel.send(
                        f"🛑 **FORB1D // CAM STREAM TERMINATED**\n"
                        f"🎥 Camera & audio offline | 💀 Node: **{self.user.name}**"
                    )
                except Exception:
                    pass
            elif message.mentions or (not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]):
                try:
                    await message.channel.send(
                        f"⚠️ **FORB1D** // **{self.user.name}** has no active camera stream."
                    )
                except Exception:
                    pass

        elif command in ("sgcncall", "smartgcncall"):
            # Usage: ^sgcncall <text>  |  ^sgcncall @bot <text>  |  ^sgcncall stats  |  ^sgcncall @bot stats
            if message.mentions and self.user not in message.mentions:
                return

            async def safe_send_once(text_content):
                if not _mark_seen("_SGCNCALL_MSG_SEEN", message.id):
                    return
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 2:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}sgcncall <text>` | `{PREFIX}sgcncall @bot <text>` | `{PREFIX}sgcncall stats`"
                )

            content_after_cmd = message.content[len(PREFIX) + len(parts[0]):].strip()
            for _m in message.mentions:
                content_after_cmd = content_after_cmd.replace(f"<@{_m.id}>", "").replace(f"<@!{_m.id}>", "")
            custom_text = " ".join(content_after_cmd.split())

            if not custom_text:
                return await safe_send_once(
                    "❌ Error: You must include text for Smart Global GCNC!"
                )

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]

            # Live diagnostics without restarting the guard (staggered to avoid channel 429s)
            if custom_text.lower() == "stats":
                if not message.mentions:
                    await asyncio.sleep((my_idx % 12) * 0.35)
                st = getattr(self, "_sgcncall_state", None)
                if not st or not st["active"]:
                    if message.mentions or (not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]):
                        return await message.channel.send(
                            f"⚠️ **{self.user.name}** Smart Global GCNC is offline."
                        )
                    return
                up_sec = int(time.monotonic() - st["started_at"])
                hrs, rem_s = divmod(up_sec, 3600)
                mins, secs = divmod(rem_s, 60)
                total_gcs = sum(1 for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel))
                alive_w = sum(1 for t in st["tasks"] if not t.done())
                return await message.channel.send(
                    f"📊 **FORB1D🔥 GUARD TELEMETRY ({self.user.name})**\n"
                    f"> ⏱️ **Uptime:** `{hrs}h {mins}m {secs}s` | ⚡ **1-Way RTT:** `{st['one_way'] * 1000:.0f}ms`\n"
                    f"> 🎯 **Sniped:** `{st['sniped']}` | 🧹 **Swept:** `{st['swept']}` | 🔁 **429s (Shared/User):** `{st['shared_429']}/{st['user_429']}`\n"
                    f"> 🌐 **Guarded GCs:** `{total_gcs}` | 📦 **Queue:** `P0={len(st['p0_queue'])} P1={len(st['p1_queue'])} Timers={len(st['retry_heap'])}` | 🧠 **Tasks:** `{alive_w}`"
                )

            _armed_map = globals().setdefault("SGCNCALL_ARMED", {})

            def _j_dumps(obj):
                return orjson.dumps(obj) if orjson else json.dumps(obj, ensure_ascii=False).encode("utf-8")

            def _j_loads(raw_bytes):
                return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

            async def _teardown_state(target_st):
                if not target_st:
                    return
                target_st["active"] = False
                if _armed_map.get(self.user.id) == target_st.get("base_text"):
                    _armed_map.pop(self.user.id, None)
                for _ev_key in ("sched_wake", "work_ready", "sweep_wake"):
                    _ev = target_st.get(_ev_key)
                    if _ev is not None:
                        _ev.set()
                cur_t = asyncio.current_task()
                to_cancel = [t for t in target_st.get("tasks", []) if t is not cur_t and not t.done()]
                for _task in to_cancel:
                    _task.cancel()
                if to_cancel:
                    await asyncio.gather(*to_cancel, return_exceptions=True)
                target_st.get("tasks", []).clear()
                _sess = target_st.get("session")
                if _sess and not _sess.closed:
                    try:
                        await _sess.close()
                    except Exception:
                        pass

            # Cleanly shut down ANY previous sgcncall instance
            old_st = getattr(self, "_sgcncall_state", None)
            if old_st:
                await _teardown_state(old_st)
                self._sgcncall_state = None

            base_text = custom_text[:95].strip()
            emojis = ("💀", "👑", "⚡", "🔥", "☠️", "🔱", "💎", "💥", "🩸", "⚔️", "☢️", "☣️")
            payload_pool = []
            for _e in emojis:
                full_name = f"{base_text} {_e}"[:100]
                payload_pool.append((full_name, _j_dumps({"name": full_name})))
            valid_names = frozenset(name for name, _ in payload_pool)

            ultra_headers = dict(globals().get("BROWSER_HEADERS") or {})
            _http = getattr(self, "http", None)
            if "User-Agent" not in ultra_headers:
                ultra_headers["User-Agent"] = getattr(
                    _http,
                    "user_agent",
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                )
            _super_props = getattr(_http, "encoded_super_properties", None)
            if _super_props and "X-Super-Properties" not in ultra_headers:
                ultra_headers["X-Super-Properties"] = _super_props
            ultra_headers["Authorization"] = str(self.http.token)
            ultra_headers["Content-Type"] = "application/json"

            def _build_session():
                conn = aiohttp.TCPConnector(
                    limit=24,
                    limit_per_host=24,
                    ttl_dns_cache=300,
                    keepalive_timeout=55,
                    force_close=False,
                    enable_cleanup_closed=True,
                )
                return aiohttp.ClientSession(
                    connector=conn,
                    timeout=aiohttp.ClientTimeout(total=5, sock_connect=3, sock_read=4),
                )

            worker_count = 20
            RATE = 46.0

            state = {
                "active": True,
                "started_at": time.monotonic(),
                "base_text": base_text,
                "valid_names": valid_names,
                "payload_pool": payload_pool,
                "session": _build_session(),
                "p0_queue": deque(),
                "p1_queue": deque(),
                "p0_set": set(),
                "p1_set": set(),
                "in_flight": {},
                "dirty": set(),
                "last_seen": {},
                "gc_last_win": {},
                "gc_emoji_idx": {},
                "retry_heap": [],
                "gc_reset_at": {},
                "gc_shared_streak": {},
                "dead_gcs": {},
                "one_way": 0.028,
                "sched_wake": asyncio.Event(),
                "work_ready": asyncio.Event(),
                "sweep_wake": asyncio.Event(),
                "global_pause_until": 0.0,
                "sniped": 0,
                "swept": 0,
                "shared_429": 0,
                "user_429": 0,
                "tasks": [],
            }
            self._sgcncall_state = state
            _armed_map[self.user.id] = base_text

            # Synchronous atomic session getter: zero await inside so 20 workers can never leak duplicate sessions
            def _get_sg_session():
                if state["session"] is None or state["session"].closed:
                    state["session"] = _build_session()
                return state["session"]

            # Dual-layer 0ms gateway hook
            if not getattr(self, "_sgcncall_hooked", False):
                def _on_raw_gc(ev_name, data):
                    try:
                        st = getattr(self, "_sgcncall_state", None)
                        if not st or not st["active"] or not self.user or globals().get("SWARM_LOCKED"):
                            return

                        if ev_name == "READY":
                            st["gc_reset_at"].clear()
                            st["sweep_wake"].set()
                            return

                        if not isinstance(data, dict) or "id" not in data:
                            return

                        ch_type = data.get("type")
                        if ch_type is not None and ch_type != 3:
                            return

                        gc_id = int(data["id"])
                        if ch_type is None:
                            ch_obj = self.get_channel(gc_id)
                            if not isinstance(ch_obj, discord.GroupChannel):
                                return

                        if ev_name == "CHANNEL_DELETE":
                            if len(st["dead_gcs"]) < 4000:
                                st["dead_gcs"][gc_id] = time.monotonic() + 600.0
                            st["last_seen"].pop(gc_id, None)
                            st["dirty"].discard(gc_id)
                            return

                        if ev_name == "CHANNEL_CREATE":
                            st["dead_gcs"].pop(gc_id, None)

                        live_name = data.get("name") or ""
                        st["last_seen"][gc_id] = live_name

                        if live_name in st["valid_names"]:
                            st["dirty"].discard(gc_id)
                            return

                        now = time.monotonic()
                        if now < st["dead_gcs"].get(gc_id, 0.0):
                            return

                        if gc_id in st["in_flight"]:
                            st["dirty"].add(gc_id)
                            return

                        if gc_id in st["p0_set"]:
                            return

                        armed = globals().get("SGCNCALL_ARMED") or {}
                        same_armed = {bid for bid, txt in armed.items() if txt == st["base_text"]}
                        rank = 0
                        if len(same_armed) > 1:
                            recs = data.get("recipients")
                            if recs:
                                rec_ids = {int(r["id"]) for r in recs if isinstance(r, dict) and "id" in r}
                            else:
                                ch_obj = self.get_channel(gc_id)
                                rec_ids = {u.id for u in getattr(ch_obj, "recipients", [])} if ch_obj else set()
                            local_armed = sorted((rec_ids & same_armed) | {self.user.id})
                            rank = local_armed.index(self.user.id)

                        if rank == 0:
                            reset_at = st["gc_reset_at"].get(gc_id, 0.0)
                            fire_at = reset_at - st["one_way"]
                            if fire_at <= now:
                                st["p0_set"].add(gc_id)
                                st["p0_queue"].appendleft(gc_id)
                                st["work_ready"].set()
                            elif len(st["retry_heap"]) < 8000:
                                st["p0_set"].add(gc_id)
                                heapq.heappush(st["retry_heap"], (fire_at, 0, gc_id))
                                st["sched_wake"].set()
                        elif len(st["retry_heap"]) < 8000:
                            delay = 0.28 + (rank - 1) * 0.22
                            st["p0_set"].add(gc_id)
                            heapq.heappush(st["retry_heap"], (now + delay, 0, gc_id))
                            st["sched_wake"].set()
                    except Exception:
                        pass

                _conn = getattr(self, "_connection", None)
                _parsers = getattr(_conn, "parsers", None)
                if isinstance(_parsers, dict):
                    for _ev in ("CHANNEL_CREATE", "CHANNEL_UPDATE", "CHANNEL_DELETE", "READY"):
                        _orig_fn = _parsers.get(_ev)
                        if _orig_fn is not None:
                            def _make_p(_fn, _name):
                                def _wrapped(payload):
                                    _fn(payload)
                                    _on_raw_gc(_name, payload)
                                return _wrapped
                            _parsers[_ev] = _make_p(_orig_fn, _ev)

                _orig_dispatch = self.dispatch

                def _fallback_dispatch(event, *args, **kwargs):
                    _orig_dispatch(event, *args, **kwargs)
                    try:
                        st = getattr(self, "_sgcncall_state", None)
                        if not st or not st["active"]:
                            return
                        if event == "ready":
                            _on_raw_gc("READY", {})
                        elif event == "private_channel_create" and args and isinstance(args[0], discord.GroupChannel):
                            _on_raw_gc("CHANNEL_CREATE", {"type": 3, "id": args[0].id, "name": args[0].name})
                        elif event == "private_channel_update" and len(args) >= 2 and isinstance(args[1], discord.GroupChannel):
                            if getattr(args[0], "name", None) != getattr(args[1], "name", None):
                                _on_raw_gc("CHANNEL_UPDATE", {"type": 3, "id": args[1].id, "name": args[1].name})
                        elif event == "private_channel_delete" and args and isinstance(args[0], discord.GroupChannel):
                            _on_raw_gc("CHANNEL_DELETE", {"type": 3, "id": args[0].id})
                    except Exception:
                        pass

                self.dispatch = _fallback_dispatch
                self._sgcncall_hooked = True

            bucket = {"tokens": RATE, "last": time.monotonic()}

            async def acquire_token(prio):
                min_needed = 1.0 if prio == 0 else 11.0
                while state["active"] and not globals().get("SWARM_LOCKED"):
                    now = time.monotonic()
                    if now < state["global_pause_until"]:
                        await asyncio.sleep(state["global_pause_until"] - now)
                        continue
                    elapsed = now - bucket["last"]
                    bucket["tokens"] = min(RATE, bucket["tokens"] + elapsed * RATE)
                    bucket["last"] = now
                    if bucket["tokens"] >= min_needed:
                        bucket["tokens"] -= 1.0
                        return True
                    await asyncio.sleep((min_needed - bucket["tokens"]) / RATE)
                return False

            async def warm_sockets():
                async def _ping():
                    try:
                        if not state["active"]:
                            return
                        active_sess = _get_sg_session()
                        t0 = time.monotonic()
                        async with active_sess.get("https://discord.com/api/v9/gateway") as r:
                            await r.read()
                        rtt = time.monotonic() - t0
                        state["one_way"] = max(0.010, min(0.14, rtt * 0.45))
                    except Exception:
                        pass
                await asyncio.gather(*(_ping() for _ in range(6)), return_exceptions=True)

            async def retry_scheduler():
                while state["active"] and not globals().get("SWARM_LOCKED"):
                    try:
                        heap = state["retry_heap"]
                        if not heap:
                            state["sched_wake"].clear()
                            await state["sched_wake"].wait()
                            continue

                        now = time.monotonic()
                        due_ts = heap[0][0]
                        if due_ts <= now:
                            pushed = False
                            while heap and heap[0][0] <= now:
                                _, prio, gc_id = heapq.heappop(heap)
                                if prio == 0:
                                    state["p0_queue"].appendleft(gc_id)
                                else:
                                    state["p1_queue"].append(gc_id)
                                pushed = True
                            if pushed:
                                state["work_ready"].set()
                        else:
                            state["sched_wake"].clear()
                            try:
                                await asyncio.wait_for(
                                    state["sched_wake"].wait(),
                                    timeout=min(due_ts - now, 0.20),
                                )
                            except asyncio.TimeoutError:
                                pass
                    except asyncio.CancelledError:
                        return
                    except Exception:
                        await asyncio.sleep(0.1)

            async def sniper_worker():
                pool = state["payload_pool"]
                pool_len = len(pool)
                v_names = state["valid_names"]

                while state["active"] and not globals().get("SWARM_LOCKED"):
                    try:
                        if state["p0_queue"]:
                            gc_id = state["p0_queue"].popleft()
                            state["p0_set"].discard(gc_id)
                            prio = 0
                        elif state["p1_queue"]:
                            gc_id = state["p1_queue"].popleft()
                            state["p1_set"].discard(gc_id)
                            prio = 1
                        else:
                            state["work_ready"].clear()
                            await state["work_ready"].wait()
                            continue

                        if gc_id in state["in_flight"]:
                            continue

                        live_gc = self.get_channel(gc_id)
                        if live_gc is not None and (live_gc.name or "") in v_names:
                            continue
                        if live_gc is None and prio == 1:
                            continue

                        now = time.monotonic()
                        if now < state["dead_gcs"].get(gc_id, 0.0):
                            continue

                        reset_at = state["gc_reset_at"].get(gc_id, 0.0)
                        fire_at = reset_at - state["one_way"]
                        if fire_at > now:
                            target_set = state["p0_set"] if prio == 0 else state["p1_set"]
                            if gc_id not in target_set and len(state["retry_heap"]) < 8000:
                                target_set.add(gc_id)
                                heapq.heappush(state["retry_heap"], (fire_at, prio, gc_id))
                                state["sched_wake"].set()
                            continue

                        if not await acquire_token(prio):
                            return

                        if gc_id in state["in_flight"]:
                            continue
                        live_gc = self.get_channel(gc_id)
                        if live_gc is not None and (live_gc.name or "") in v_names:
                            continue
                        if time.monotonic() < state["dead_gcs"].get(gc_id, 0.0):
                            continue

                        state["in_flight"][gc_id] = time.monotonic()
                        url = f"https://discord.com/api/v9/channels/{gc_id}"

                        e_idx = state["gc_emoji_idx"].get(gc_id, gc_id % pool_len)
                        sent_name, payload_bytes = pool[e_idx % pool_len]
                        state["gc_emoji_idx"][gc_id] = (e_idx + 1) % pool_len

                        try:
                            for _net_try in range(2):
                                if not state["active"] or globals().get("SWARM_LOCKED"):
                                    return
                                active_sess = _get_sg_session()
                                req_t0 = time.monotonic()
                                try:
                                    async with active_sess.patch(
                                        url,
                                        data=payload_bytes,
                                        headers=ultra_headers,
                                    ) as resp:
                                        body_bytes = await resp.read()
                                        status = resp.status
                                        rtt = time.monotonic() - req_t0
                                        state["one_way"] = max(0.010, min(0.14, state["one_way"] * 0.7 + (rtt * 0.45) * 0.3))

                                        rem = resp.headers.get("X-RateLimit-Remaining")
                                        reset_hdr = resp.headers.get("X-RateLimit-Reset-After")
                                        if rem == "0" and reset_hdr:
                                            try:
                                                state["gc_reset_at"][gc_id] = time.monotonic() + float(reset_hdr)
                                            except ValueError:
                                                pass

                                        if 200 <= status < 300:
                                            state["gc_shared_streak"].pop(gc_id, None)
                                            state["gc_last_win"][gc_id] = time.monotonic()
                                            if gc_id not in state["dirty"]:
                                                state["last_seen"][gc_id] = sent_name
                                            if prio == 0:
                                                state["sniped"] += 1
                                            else:
                                                state["swept"] += 1
                                            break

                                        elif status == 429:
                                            retry_after = 1.0
                                            is_global = (resp.headers.get("X-RateLimit-Global") or "").lower() == "true"
                                            try:
                                                rate_data = _j_loads(body_bytes)
                                                if isinstance(rate_data, dict):
                                                    if rate_data.get("retry_after") is not None:
                                                        retry_after = float(rate_data["retry_after"])
                                                    is_global = is_global or bool(rate_data.get("global", False))
                                            except Exception:
                                                hdr = resp.headers.get("Retry-After")
                                                if hdr:
                                                    try:
                                                        retry_after = float(hdr)
                                                    except ValueError:
                                                        retry_after = 1.0

                                            retry_after = max(0.05, retry_after)
                                            scope = (resp.headers.get("X-RateLimit-Scope") or "").lower()
                                            now_resp = time.monotonic()

                                            if is_global or scope == "global":
                                                state["user_429"] += 1
                                                state["global_pause_until"] = max(
                                                    state["global_pause_until"], now_resp + retry_after + 0.05
                                                )
                                                resume_at = state["global_pause_until"]
                                            elif scope == "shared":
                                                state["shared_429"] += 1
                                                streak = state["gc_shared_streak"].get(gc_id, 0) + 1
                                                state["gc_shared_streak"][gc_id] = streak
                                                if retry_after <= 0.25:
                                                    resume_at = now_resp + retry_after + 0.005
                                                elif streak <= 2:
                                                    lead = min(state["one_way"] * 0.72, retry_after * 0.35)
                                                    resume_at = now_resp + max(0.01, retry_after - lead)
                                                else:
                                                    resume_at = now_resp + retry_after + 0.015
                                                state["gc_reset_at"][gc_id] = now_resp + retry_after
                                            else:
                                                state["user_429"] += 1
                                                resume_at = now_resp + retry_after + 0.02
                                                state["gc_reset_at"][gc_id] = resume_at

                                            target_set = state["p0_set"] if prio == 0 else state["p1_set"]
                                            if gc_id not in target_set and len(state["retry_heap"]) < 8000:
                                                target_set.add(gc_id)
                                                heapq.heappush(state["retry_heap"], (resume_at, prio, gc_id))
                                                state["sched_wake"].set()
                                            break

                                        elif status == 401:
                                            asyncio.create_task(_teardown_state(state))
                                            return

                                        elif status in (400, 403, 404):
                                            if len(state["dead_gcs"]) < 4000:
                                                state["dead_gcs"][gc_id] = time.monotonic() + 600.0
                                            break

                                        else:
                                            if gc_id not in state["p1_set"] and len(state["retry_heap"]) < 8000:
                                                state["p1_set"].add(gc_id)
                                                heapq.heappush(state["retry_heap"], (time.monotonic() + 2.0, 1, gc_id))
                                                state["sched_wake"].set()
                                            break

                                except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError):
                                    if _net_try == 0 and state["active"]:
                                        continue
                                    if gc_id not in state["p0_set"] and len(state["retry_heap"]) < 8000:
                                        state["p0_set"].add(gc_id)
                                        heapq.heappush(state["retry_heap"], (time.monotonic() + 0.4, 0, gc_id))
                                        state["sched_wake"].set()
                                    break
                        finally:
                            state["in_flight"].pop(gc_id, None)
                            if gc_id in state["dirty"]:
                                state["dirty"].discard(gc_id)
                                live_after = self.get_channel(gc_id)
                                still_enemy = (
                                    (live_after is not None and (live_after.name or "") not in v_names)
                                    or (state["last_seen"].get(gc_id) not in v_names)
                                )
                                if (
                                    state["active"]
                                    and not globals().get("SWARM_LOCKED")
                                    and still_enemy
                                    and gc_id not in state["p0_set"]
                                    and time.monotonic() >= state["dead_gcs"].get(gc_id, 0.0)
                                ):
                                    now_fin = time.monotonic()
                                    next_fire = state["gc_reset_at"].get(gc_id, 0.0) - state["one_way"]
                                    if next_fire <= now_fin:
                                        state["p0_set"].add(gc_id)
                                        state["p0_queue"].appendleft(gc_id)
                                        state["work_ready"].set()
                                    elif len(state["retry_heap"]) < 8000:
                                        state["p0_set"].add(gc_id)
                                        heapq.heappush(state["retry_heap"], (next_fire, 0, gc_id))
                                        state["sched_wake"].set()
                    except asyncio.CancelledError:
                        return
                    except Exception:
                        await asyncio.sleep(0.1)

            async def fast_sweeper():
                v_names = state["valid_names"]
                while state["active"] and not globals().get("SWARM_LOCKED"):
                    try:
                        now = time.monotonic()
                        armed = globals().get("SGCNCALL_ARMED") or {}
                        same_armed = {bid for bid, txt in armed.items() if txt == state["base_text"]}

                        queued_now = 0
                        for idx, ch in enumerate(list(self.private_channels)):
                            if idx and idx % 200 == 0:
                                await asyncio.sleep(0)
                            if not state["active"] or globals().get("SWARM_LOCKED"):
                                return
                            if len(state["p1_queue"]) >= 6000:
                                break
                            if not isinstance(ch, discord.GroupChannel):
                                continue

                            if (ch.name or "") in v_names:
                                continue

                            gc_id = ch.id
                            if now - state["gc_last_win"].get(gc_id, 0.0) < 0.8:
                                continue
                            if gc_id in state["p0_set"] or gc_id in state["p1_set"] or gc_id in state["in_flight"]:
                                continue
                            if now < state["dead_gcs"].get(gc_id, 0.0):
                                continue

                            if len(same_armed) > 1:
                                local_armed = sorted(
                                    {u.id for u in getattr(ch, "recipients", []) if u.id in same_armed}
                                    | {self.user.id}
                                )
                                if local_armed.index(self.user.id) != 0:
                                    continue

                            state["p1_set"].add(gc_id)
                            state["p1_queue"].append(gc_id)
                            queued_now += 1

                        if queued_now:
                            state["work_ready"].set()

                        state["sweep_wake"].clear()
                        try:
                            await asyncio.wait_for(state["sweep_wake"].wait(), timeout=2.0)
                        except asyncio.TimeoutError:
                            pass
                    except asyncio.CancelledError:
                        return
                    except Exception:
                        await asyncio.sleep(1.0)

            async def health_watchdog():
                while state["active"] and not globals().get("SWARM_LOCKED"):
                    try:
                        await asyncio.sleep(30.0)
                        if not state["active"] or globals().get("SWARM_LOCKED"):
                            return

                        now = time.monotonic()

                        if state["session"] is None or state["session"].closed:
                            _get_sg_session()
                            _wt = asyncio.create_task(warm_sockets(), name=f"sgcncall_{self.user.id}_rewarm")
                            state["tasks"].append(_wt)
                            state["tasks"] = [t for t in state["tasks"] if not t.done()]

                        stuck = [gid for gid, ts in list(state["in_flight"].items()) if now - ts > 12.0]
                        for gid in stuck:
                            state["in_flight"].pop(gid, None)

                        live_ids = {ch.id for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel)}
                        state["dead_gcs"] = {k: v for k, v in state["dead_gcs"].items() if v > now}
                        state["gc_reset_at"] = {k: v for k, v in state["gc_reset_at"].items() if v > now}
                        state["gc_last_win"] = {k: v for k, v in state["gc_last_win"].items() if now - v < 60.0}
                        state["last_seen"] = {k: v for k, v in state["last_seen"].items() if k in live_ids}
                        state["gc_emoji_idx"] = {k: v for k, v in state["gc_emoji_idx"].items() if k in live_ids}
                        if len(state["gc_shared_streak"]) > 1500:
                            state["gc_shared_streak"] = {k: v for k, v in state["gc_shared_streak"].items() if k in live_ids}
                    except asyncio.CancelledError:
                        return
                    except Exception:
                        await asyncio.sleep(5.0)

            state["tasks"].append(asyncio.create_task(warm_sockets(), name=f"sgcncall_{self.user.id}_warm"))
            state["tasks"].append(asyncio.create_task(retry_scheduler(), name=f"sgcncall_{self.user.id}_sched"))
            for i in range(worker_count):
                state["tasks"].append(asyncio.create_task(sniper_worker(), name=f"sgcncall_{self.user.id}_w{i}"))
            state["tasks"].append(asyncio.create_task(fast_sweeper(), name=f"sgcncall_{self.user.id}_sweep"))
            state["tasks"].append(asyncio.create_task(health_watchdog(), name=f"sgcncall_{self.user.id}_wd"))

            total_gcs = sum(1 for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel))
            if message.mentions:
                await message.channel.send(
                    f"⚡ FORB1D🔥 **{self.user.name}** armed IMMORTAL GC GUARD: `{base_text} [Emoji]` across `{total_gcs}` GCs (`20x` Keep-Alive workers + 2s Live Sweep + Self-Healing Watchdog)."
                )
            else:
                await safe_send_once(
                    f"⚡ FORB1D🔥 **IMMORTAL GC GUARD ARMED** (`{len(ACTIVE_SWARM) or 1}` nodes | `{base_text} [Emoji]` | `20x` Keep-Alive workers + 2s Live Sweep)."
                )
                
        elif command in ("unsgcncall", "unsmartgcncall"):
            # Usage: ^unsgcncall (all bots)  OR  ^unsgcncall @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _killed_msgs = globals().setdefault("_UNSGCNCALL_KILLED", set())

            killed = False
            sniped = 0
            swept = 0
            up_str = "0s"

            _armed_map = globals().get("SGCNCALL_ARMED")
            if isinstance(_armed_map, dict):
                _armed_map.pop(self.user.id, None)

            # 1. Cleanly tear down state (even if inactive/half-crashed so sessions & dicts never leak)
            st = getattr(self, "_sgcncall_state", None)
            self._sgcncall_state = None
            tasks_to_await = []

            if isinstance(st, dict):
                if st.get("active"):
                    killed = True
                    sniped = st.get("sniped", 0)
                    swept = st.get("swept", 0)
                    up_sec = max(0, int(time.monotonic() - st.get("started_at", time.monotonic())))
                    hrs, rem_s = divmod(up_sec, 3600)
                    mins, secs = divmod(rem_s, 60)
                    up_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"

                st["active"] = False

                # Wake parked tasks before cancelling so nothing hangs on Event.wait()
                for _ev_key in ("sched_wake", "work_ready", "sweep_wake"):
                    _ev = st.get(_ev_key)
                    if _ev is not None:
                        _ev.set()

                cur_t = asyncio.current_task()
                for _task in list(st.get("tasks", [])):
                    if _task is not cur_t and hasattr(_task, "done") and not _task.done():
                        _task.cancel()
                        tasks_to_await.append(_task)

                # Sweep any stray tasks belonging strictly to this bot (ignore already-finished warm tasks)
                my_prefix = f"sgcncall_{self.user.id}_"
                for _task in asyncio.all_tasks():
                    if (
                        _task is not cur_t
                        and _task.get_name().startswith(my_prefix)
                        and not _task.done()
                    ):
                        _task.cancel()
                        if _task not in tasks_to_await:
                            tasks_to_await.append(_task)
                        killed = True

                # Await task exit BEFORE closing aiohttp session (prevents "Session is closed" warnings)
                if tasks_to_await:
                    await asyncio.gather(*tasks_to_await, return_exceptions=True)

                for _key in (
                    "tasks", "p0_queue", "p1_queue", "p0_set", "p1_set",
                    "in_flight", "dirty", "last_seen", "gc_last_win",
                    "gc_emoji_idx", "retry_heap", "gc_reset_at",
                    "gc_shared_streak", "dead_gcs",
                ):
                    _container = st.get(_key)
                    if hasattr(_container, "clear"):
                        _container.clear()

                for _sess_key in ("session", "owned_session"):
                    _sess = st.get(_sess_key)
                    if _sess and not _sess.closed:
                        try:
                            await _sess.close()
                        except Exception:
                            pass
            else:
                # Fallback sweep if state was already cleared externally
                cur_t = asyncio.current_task()
                my_prefix = f"sgcncall_{self.user.id}_"
                for _task in asyncio.all_tasks():
                    if (
                        _task is not cur_t
                        and _task.get_name().startswith(my_prefix)
                        and not _task.done()
                    ):
                        _task.cancel()
                        tasks_to_await.append(_task)
                        killed = True
                if tasks_to_await:
                    await asyncio.gather(*tasks_to_await, return_exceptions=True)

            if killed:
                _killed_msgs.add(message.id)
                if len(_killed_msgs) > 300:
                    _killed_msgs.clear()

            # Safe stagger (prevents 19 bots from slamming the channel inside 200ms)
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 12) * 0.25)

            try:
                if killed:
                    await message.channel.send(
                        f"🛑 FORB1D🔥 **{self.user.name}** disarmed IMMORTAL GC GUARD (`{up_str}` uptime | `{sniped}` sniped | `{swept}` swept)."
                    )
                elif message.mentions:
                    await message.channel.send(
                        f"⚠️ **{self.user.name}** has no active Smart Global GCNC running."
                    )
                elif is_leader:
                    # Brief wait so any slower swarm node registers its kill before printing "none active"
                    await asyncio.sleep(0.5)
                    if message.id not in _killed_msgs:
                        await message.channel.send(
                            "⚠️ **FORB1D🔥** No active Smart Global GCNC guard running on any node."
                        )
            except Exception:
                pass
                
        elif command == "song":
            if not hasattr(self, '_voice_lock'):
                self._voice_lock = asyncio.Lock()

            if len(parts) < 2:
                if _mark_seen("_SONG_ERR_SEEN", message.id):
                    try:
                        await message.channel.send(
                            f"❌ Usage:\n"
                            f"> `{PREFIX}song <query or youtube link>`\n"
                            f"> `{PREFIX}song @user <query or youtube link>`\n"
                            f"> `{PREFIX}song <channel_id or #channel> <query or youtube link>`"
                        )
                    except Exception:
                        pass
                return

            # ============================================================
            # 1. PARSE TARGET + QUERY
            # ============================================================
            target_user = None
            target_channel = None
            query_parts = list(parts[1:])

            if message.mentions:
                target_user = message.mentions[0]
                m_set = {f"<@{target_user.id}>", f"<@!{target_user.id}>"}
                query_parts = [p for p in parts[1:] if p not in m_set]
            elif parts[1].startswith('<#') and parts[1].endswith('>'):
                inner = parts[1][2:-1]
                if inner.isdigit():
                    target_channel = self.get_channel(int(inner))
                query_parts = parts[2:]
            elif parts[1].isdigit() and len(parts[1]) >= 17:
                target_channel = self.get_channel(int(parts[1]))
                query_parts = parts[2:]
            else:
                target_user = message.author

            query = " ".join(query_parts).strip().strip("<>")
            if not query:
                if _mark_seen("_SONG_ERR_SEEN", message.id):
                    try:
                        await message.channel.send("❌ **FORB1D** // No song query provided.")
                    except Exception:
                        pass
                return

            # ============================================================
            # 2. RESOLVE TARGET CHANNEL ID (per-bot fallback supported)
            # ============================================================
            local_target_ch = None
            if target_channel:
                local_target_ch = target_channel.id
            elif target_user:
                for guild in self.guilds:
                    mem = guild.get_member(target_user.id)
                    if mem and mem.voice and mem.voice.channel:
                        local_target_ch = mem.voice.channel.id
                        break
                if local_target_ch is None and isinstance(message.channel, discord.GroupChannel):
                    if target_user in message.channel.recipients:
                        local_target_ch = message.channel.id

            # ============================================================
            # 3. SHARED STATE (atomic job snapshot + shared RAM Opus frames)
            # ============================================================
            _G = globals()
            if '_FORB1D_SYNC' not in _G:
                _G['_FORB1D_SYNC'] = {
                    'epoch': 0,
                    'claimed_msg_id': None,
                    'ready_msg_id': None,
                    'failed_msg_id': None,
                    'active': False,
                    'play_event': None,
                    'job': None,
                    'lock': asyncio.Lock(),
                }
            SYNC = _G['_FORB1D_SYNC']
            my_id = self.user.id
            cmd_msg_id = message.id

            # Stop any active ^loud or previous ^song loop on this bot
            self.loud_active = False
            self.song_active = False
            self.cam_active = False
            self._cam_epoch = getattr(self, "_cam_epoch", 0) + 1
            self._loud_epoch = getattr(self, "_loud_epoch", 0) + 1
            song_task_name = f"song_{my_id}"
            loud_task_name = f"loud_{my_id}"
            for _t in asyncio.all_tasks():
                if _t.get_name() in (song_task_name, loud_task_name, f"cam_{my_id}") and not _t.done():
                    _t.cancel()

            # ============================================================
            # 4. EXACT 1-BOT CONDUCTOR ELECTION PER COMMAND MESSAGE
            # ============================================================
            async with SYNC['lock']:
                if SYNC['claimed_msg_id'] != cmd_msg_id:
                    SYNC['claimed_msg_id'] = cmd_msg_id
                    SYNC['ready_msg_id'] = None
                    SYNC['failed_msg_id'] = None
                    is_conductor = True
                else:
                    is_conductor = False

            # ============================================================
            # 5. CONDUCTOR: EXTRACT + PRE-ENCODE ONCE TO RAM OPUS FRAMES
            # ============================================================
            if is_conductor:
                msg = None
                try:
                    msg = await message.channel.send(
                        f"⏳ **FORB1D CONDUCTOR** // Extracting & pre-encoding `{query[:80]}`..."
                    )
                except Exception:
                    msg = None

                async def _edit_status(text):
                    if msg is not None:
                        try:
                            await msg.edit(content=text)
                        except Exception:
                            pass

                try:
                    import base64 as _b64
                    import io as _io
                    import subprocess as _sp
                    import tempfile as _tmp
                    import urllib.parse as _uparse
                    import urllib.request as _ureq
                    import yt_dlp as _yt_dlp

                    # SSRF pre-check on direct URLs
                    is_url = "://" in query or query.lower().startswith(("file:", "ftp:", "data:"))
                    if is_url:
                        if not await asyncio.to_thread(_is_safe_public_url, query):
                            raise ValueError("Blocked non-public or unsupported URL")

                    is_youtube = bool(re.search(r"(?:youtube\.com|youtu\.be|music\.youtube\.com)", query, re.I))

                    # Optional YT_COOKIES env var (Base64-encoded Netscape cookies.txt for Railway YouTube bypass)
                    cookie_path = None
                    raw_b64_cookies = os.environ.get("YT_COOKIES", "").strip()
                    if raw_b64_cookies and is_youtube:
                        try:
                            cookie_path = os.path.join(_tmp.gettempdir(), "forb1d_yt_cookies.txt")
                            if not os.path.isfile(cookie_path):
                                with open(cookie_path, "wb") as _cf:
                                    _cf.write(_b64.b64decode(raw_b64_cookies))
                        except Exception:
                            cookie_path = None

                    def _extract_media(target_query):
                        opts = {
                            'format': 'bestaudio/best',
                            'noplaylist': True,
                            'default_search': 'scsearch',
                            'quiet': True,
                            'no_warnings': True,
                            'socket_timeout': 15,
                        }
                        # Wire up pip-installed Deno so yt-dlp solves YouTube's JS challenge with cookies
                        try:
                            import deno as _deno
                            deno_bin = _deno.find_deno_bin()
                            if deno_bin:
                                opts['js_runtimes'] = {'deno': {'path': deno_bin}}
                        except Exception:
                            pass

                        if cookie_path and os.path.isfile(cookie_path):
                            opts['cookiefile'] = cookie_path
                        with _yt_dlp.YoutubeDL(opts) as ydl:
                            return ydl.extract_info(target_query, download=False)

                    def _yt_oembed_title(yt_url):
                        oembed_url = f"https://www.youtube.com/oembed?url={_uparse.quote(yt_url, safe='')}&format=json"
                        req = _ureq.Request(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
                        with _ureq.urlopen(req, timeout=8) as r:
                            data = json.loads(r.read().decode("utf-8", errors="ignore"))
                            return (data.get("title") or "").strip()

                    def _clean_sc_query(raw_title):
                        # Strip (Official Video), [Lyrics], | Channel, etc. so SoundCloud actually matches
                        cleaned = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", raw_title)
                        cleaned = cleaned.split("|")[0].split("//")[0]
                        cleaned = re.sub(r"\b(official|video|audio|lyrics?|mv|hd|4k|full\s*song|ft\.?|feat\.?)\b", " ", cleaned, flags=re.I)
                        cleaned = re.sub(r"[^\w\s-]", " ", cleaned)
                        return " ".join(cleaned.split())

                    source_tag = "YOUTUBE" if is_youtube else "SOUNDCLOUD"
                    try:
                        info = await asyncio.to_thread(_extract_media, query)
                    except Exception as yt_err:
                        # Automatic fallback: grab YouTube title via oEmbed, clean it, and pull from SoundCloud
                        if is_youtube:
                            yt_title = await asyncio.to_thread(_yt_oembed_title, query)
                            if not yt_title:
                                raise yt_err
                            clean_q = _clean_sc_query(yt_title) or yt_title
                            source_tag = "YT ➔ SC FALLBACK"
                            info = await asyncio.to_thread(_extract_media, f"scsearch3:{clean_q}")
                            entries = [e for e in (info.get('entries') or []) if e] if isinstance(info, dict) else []
                            if not entries:
                                # Second try with just the first 4 words
                                short_q = " ".join(clean_q.split()[:4])
                                info = await asyncio.to_thread(_extract_media, f"scsearch3:{short_q}")
                        else:
                            raise yt_err

                    if not info:
                        raise ValueError("No results found")
                    if 'entries' in info:
                        entries = [e for e in (info.get('entries') or []) if e]
                        if not entries:
                            raise ValueError("No results found")
                        info = entries[0]

                    audio_url = info.get('url')
                    if not audio_url:
                        raise ValueError("Missing audio stream URL")

                    # SSRF post-check: verify extracted stream URL resolves ONLY to public IPs
                    if not await asyncio.to_thread(_is_safe_public_url, audio_url):
                        raise ValueError("Blocked unsafe stream destination")

                    title = info.get('title', 'Unknown')
                    duration = info.get('duration', 0) or 0
                    http_headers = info.get('http_headers') or {}

                    # Single-pass FFmpeg pre-encode -> Ogg Opus -> tuple of 20ms Opus frames in RAM
                    # Caps at 10 minutes (-t 600) so long videos never spike Railway RAM
                    LOUD_FILTER = (
                        "highpass=f=45,"
                        "equalizer=f=85:width_type=o:width=1.2:g=11,"
                        "equalizer=f=1800:width_type=o:width=1.8:g=7,"
                        "equalizer=f=3500:width_type=o:width=1.8:g=9,"
                        "acompressor=threshold=-30dB:ratio=20:attack=0.5:release=15:makeup=24,"
                        "volume=10dB,"
                        "alimiter=limit=0.99:attack=0.1:release=5:level=disabled,"
                        "aresample=48000"
                    )
                    ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()

                    def _build_opus_frames():
                        cmd = [
                            ffmpeg_bin,
                            "-hide_banner", "-loglevel", "error",
                            "-protocol_whitelist", "http,https,tcp,tls,crypto",
                            "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                        ]
                        hdr_lines = "".join(
                            f"{k}: {v}\r\n"
                            for k, v in http_headers.items()
                            if k.lower() in ("user-agent", "referer", "origin")
                        )
                        if hdr_lines:
                            cmd += ["-headers", hdr_lines]
                        cmd += [
                            "-i", audio_url,
                            "-t", "600",
                            "-vn",
                            "-af", LOUD_FILTER,
                            "-c:a", "libopus",
                            "-b:a", "192k",
                            "-vbr", "on",
                            "-frame_duration", "20",
                            "-ar", "48000",
                            "-ac", "2",
                            "-f", "ogg",
                            "pipe:1",
                        ]
                        proc = _sp.run(cmd, stdout=_sp.PIPE, stderr=_sp.PIPE, timeout=90)
                        if proc.returncode != 0 or not proc.stdout:
                            err_txt = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()[:120]
                            raise ValueError(f"FFmpeg encode failed: {err_txt or proc.returncode}")

                        packets = []
                        with av.open(_io.BytesIO(proc.stdout), mode="r") as container:
                            for pkt in container.demux(audio=0):
                                if pkt.size > 0:
                                    packets.append(bytes(pkt))
                        if not packets:
                            raise ValueError("No Opus frames produced")
                        return tuple(packets)

                    frames = await asyncio.to_thread(_build_opus_frames)
                    ram_mb = sum(len(f) for f in frames) / (1024 * 1024)

                    DROP_LEAD = 6.5
                    new_epoch = SYNC['epoch'] + 1
                    new_event = asyncio.Event()
                    drop_mono = time.monotonic() + DROP_LEAD

                    job_snapshot = {
                        'msg_id': cmd_msg_id,
                        'epoch': new_epoch,
                        'frames': frames,
                        'title': title,
                        'duration': duration,
                        'drop_mono': drop_mono,
                        'target_ch': local_target_ch,
                        'play_event': new_event,
                    }

                    async with SYNC['lock']:
                        SYNC['epoch'] = new_epoch
                        SYNC['active'] = True
                        SYNC['play_event'] = new_event
                        SYNC['job'] = job_snapshot
                        SYNC['ready_msg_id'] = cmd_msg_id

                    async def _dropsetter(ep, ev, dp):
                        rem = dp - time.monotonic()
                        if rem > 0:
                            await asyncio.sleep(rem)
                        if SYNC['epoch'] == ep and SYNC['active']:
                            ev.set()

                    asyncio.create_task(_dropsetter(new_epoch, new_event, drop_mono))

                    mins, secs = divmod(int(duration or (len(frames) // 50)), 60)
                    await _edit_status(
                        f"⚡ **FORB1D // ZERO-ECHO RAM SYNC ARMED**\n"
                        f"> 🎶 **Track:** `{title}` *({source_tag})*\n"
                        f"> ⏱️ `{mins}:{secs:02d}` | 🧠 `{len(frames)} frames ({ram_mb:.1f} MB shared)`\n"
                        f"> 🎯 **Drop in {DROP_LEAD:.1f}s** — 20ms frame-locked infinite loop\n"
                        f"> 🔊 `BRICKWALL LOUDNESS + PUNCH BASS`"
                    )
                except Exception as e:
                    print(f"⚠️ [{self.user.name}] Song extract/encode failed: {e}", flush=True)
                    async with SYNC['lock']:
                        SYNC['failed_msg_id'] = cmd_msg_id
                    safe_reason = str(e) if isinstance(e, ValueError) else type(e).__name__
                    await _edit_status(f"❌ **FORB1D** // Failed: `{safe_reason}`")
                    return

            # ============================================================
            # 6. NON-CONDUCTORS: WAIT FOR CONDUCTOR'S RAM OPUS PACKETS
            # ============================================================
            else:
                deadline = time.monotonic() + 100.0
                while time.monotonic() < deadline:
                    if globals().get("SWARM_LOCKED") or SYNC['failed_msg_id'] == cmd_msg_id:
                        return
                    if SYNC['ready_msg_id'] == cmd_msg_id and SYNC.get('job'):
                        break
                    await asyncio.sleep(0.05)
                else:
                    return

            # ============================================================
            # 7. ATOMIC JOB READ + PHASE-LOCKED ZERO-ECHO PLAYBACK
            # ============================================================
            job = SYNC.get('job')
            if not isinstance(job, dict) or job.get('msg_id') != cmd_msg_id:
                return

            frames = job['frames']
            drop_mono = job['drop_mono']
            my_epoch = job['epoch']
            tgt_ch = job['target_ch'] or local_target_ch

            OPUS_SILENCE = b'\xf8\xff\xfe'

            class _SyncedOpusLoopSource(discord.AudioSource):
                """Reads pre-encoded 20ms Opus packets locked to a shared monotonic clock (zero echo, infinite RAM loop)."""
                def __init__(self, pkt_tuple, start_mono, epoch, client_ref):
                    self._frames = pkt_tuple
                    self._total = len(pkt_tuple)
                    self._start = start_mono
                    self._epoch = epoch
                    self._client = client_ref
                    self._started = False
                    self._idx = 0
                    self._stopped = False

                def is_opus(self):
                    return True

                def read(self):
                    if (
                        self._stopped
                        or globals().get("SWARM_LOCKED")
                        or not getattr(self._client, 'song_active', False)
                        or SYNC['epoch'] != self._epoch
                    ):
                        return b''

                    now = time.monotonic()
                    if now < self._start:
                        # Keeps Discord UDP path & speaking state warm before exact drop tick
                        return OPUS_SILENCE

                    expected = int((now - self._start) * 50.0)
                    if not self._started:
                        self._started = True
                        self._idx = expected
                    else:
                        # Auto-correct if thread ever drifts >= 40ms from master clock
                        if abs(expected - self._idx) >= 2:
                            self._idx = expected

                    pkt = self._frames[self._idx % self._total]
                    self._idx += 1
                    return pkt

                def cleanup(self):
                    self._stopped = True

            async def _song_runner():
                # 1. Connect to VC safely under _voice_lock
                vc = None
                async with self._voice_lock:
                    if tgt_ch is not None:
                        ch = self.get_channel(int(tgt_ch))
                        if ch and isinstance(ch, (discord.VoiceChannel, discord.GroupChannel)):
                            for existing in list(self.voice_clients):
                                if existing.channel == ch and existing.is_connected():
                                    vc = existing
                                else:
                                    try:
                                        if existing.is_playing():
                                            existing.stop()
                                        await existing.disconnect(force=True)
                                    except Exception:
                                        pass

                            if not vc:
                                if not isinstance(ch, discord.GroupChannel):
                                    try:
                                        await ch.guild.change_voice_state(channel=None)
                                    except Exception:
                                        pass

                                # Stagger VC handshakes cleanly across 0–2.4s inside the 6.5s drop window
                                await asyncio.sleep((my_id % 20) * 0.12)

                                for attempt in range(2):
                                    if globals().get("SWARM_LOCKED") or SYNC['epoch'] != my_epoch:
                                        return
                                    try:
                                        if isinstance(ch, discord.GroupChannel):
                                            vc = await ch.connect(timeout=15.0, reconnect=False)
                                        else:
                                            vc = await ch.connect(
                                                self_mute=False,
                                                self_deaf=True,
                                                timeout=15.0,
                                                reconnect=False,
                                            )
                                        if vc and vc.is_connected():
                                            break
                                        vc = None
                                    except Exception:
                                        vc = None
                                        if not isinstance(ch, discord.GroupChannel):
                                            try:
                                                await ch.guild.change_voice_state(channel=None)
                                            except Exception:
                                                pass
                                        if attempt == 0:
                                            await asyncio.sleep(1.0)
                    else:
                        for existing in list(self.voice_clients):
                            if existing.is_connected():
                                vc = existing
                                break

                if not vc or not vc.is_connected() or SYNC['epoch'] != my_epoch or globals().get("SWARM_LOCKED"):
                    return

                # 2. Start AudioPlayer immediately (sends Opus silence until drop_mono, then frame-locks to all co-bots)
                self.song_active = True
                try:
                    if vc.is_playing():
                        vc.stop()
                    vc.play(_SyncedOpusLoopSource(frames, drop_mono, my_epoch, self))
                except Exception:
                    return

                # 3. Lightweight watchdog: if VC drops or player stops unexpectedly, re-attach at the exact live frame
                fail_streak = 0
                try:
                    while (
                        not self.is_closed()
                        and not globals().get("SWARM_LOCKED")
                        and getattr(self, 'song_active', False)
                        and SYNC['epoch'] == my_epoch
                    ):
                        if not vc or not vc.is_connected():
                            if tgt_ch is None:
                                return
                            ch = self.get_channel(int(tgt_ch))
                            if not ch:
                                return
                            try:
                                if not isinstance(ch, discord.GroupChannel):
                                    try:
                                        await ch.guild.change_voice_state(channel=None)
                                    except Exception:
                                        pass
                                if isinstance(ch, discord.GroupChannel):
                                    vc = await ch.connect(timeout=15.0, reconnect=False)
                                else:
                                    vc = await ch.connect(
                                        self_mute=False,
                                        self_deaf=True,
                                        timeout=15.0,
                                        reconnect=False,
                                    )
                                fail_streak = 0
                            except asyncio.CancelledError:
                                raise
                            except Exception:
                                fail_streak += 1
                                if fail_streak >= 5:
                                    return
                                await asyncio.sleep(3.0)
                                continue

                        if not vc.is_playing():
                            try:
                                vc.play(_SyncedOpusLoopSource(frames, drop_mono, my_epoch, self))
                                fail_streak = 0
                            except Exception:
                                fail_streak += 1
                                if fail_streak >= 4:
                                    return
                                await asyncio.sleep(2.0)
                                continue

                        await asyncio.sleep(1.5)
                except asyncio.CancelledError:
                    return

            asyncio.create_task(_song_runner(), name=song_task_name)

        
        elif command == "unsong":
            # Usage: ^unsong (all bots) OR ^unsong @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            self.song_active = False
            self.loud_active = False

            # If global ^unsong, immediately disarm the shared sync drop so waiting bots abort before firing
            if not message.mentions:
                _sync = globals().get("_FORB1D_SYNC")
                if isinstance(_sync, dict) and _sync.get("active"):
                    _sync["active"] = False
                    _sync["epoch"] = _sync.get("epoch", 0) + 1
                    _ev = _sync.get("play_event")
                    if _ev is not None:
                        _ev.set()

            # Cancel any active or pre-warming song task FIRST (prevents VC lock deadlocks & zombie FFmpeg)
            stopped_task = False
            song_task_name = f"song_{self.user.id}"
            for _task in asyncio.all_tasks():
                if _task.get_name() == song_task_name and not _task.done():
                    _task.cancel()
                    stopped_task = True

            # Force-disconnect all voice clients (including half-connected/zombie VCs) & stop FFmpeg
            disconnected = False
            for vc in list(self.voice_clients):
                try:
                    if vc.is_playing():
                        vc.stop()
                    await vc.disconnect(force=True)
                    disconnected = True
                except Exception:
                    try:
                        if getattr(vc, "guild", None) is not None:
                            await vc.guild.change_voice_state(channel=None)
                            disconnected = True
                    except Exception:
                        pass

            # Staggered confirmation to prevent 429 floods when multiple bots disconnect
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.25 + random.uniform(0.05, 0.15))

            try:
                if disconnected or stopped_task:
                    status_line = "VOICE SOCKET SEVERED" if disconnected else "SYNC DROP ABORTED"
                    await message.channel.send(
                        f"🛑 **FORB1D // PLAYBACK TERMINATED**\n"
                        f"💤 Status: `{status_line}`\n"
                        f"💀 Node: **{self.user.name}**"
                    )
                elif message.mentions or (not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]):
                    await message.channel.send(
                        f"⚠️ **FORB1D** // **{self.user.name}** is not connected to any VC."
                    )
            except Exception:
                pass
        

        elif command == "lock":
            # 🛑 GHOST PROTOCOL: Instantly kill ALL streams (cam + purple presence), voice, loops & trim RAM across every node
            if message.author.id != MAIN_OWNER:
                return

            if not _mark_seen("_LOCK_CMD_SEEN", message.id):
                return

            globals()["SWARM_LOCKED"] = True
            globals()["ARCADE_KILL_SWITCH"] = True
            get_swarm_unlock_event().clear()

            # Disarm shared ^song sync drop immediately
            _sync = globals().get("_FORB1D_SYNC")
            if isinstance(_sync, dict) and _sync.get("active"):
                _sync["active"] = False
                _sync["epoch"] = _sync.get("epoch", 0) + 1
                _sync["job"] = None
                _ev = _sync.get("play_event")
                if _ev is not None:
                    _ev.set()

            cur_task = asyncio.current_task()
            all_nodes = list(CLIENTS) if self in CLIENTS else [self] + list(CLIENTS)

            async def _lock_node(c):
                if c is None or c.user is None:
                    return

                uid = c.user.id
                uid_s = str(uid)

                # 1. Disarm ALL playback, cam & streaming flags immediately
                c.loud_active = False
                c._loud_epoch = getattr(c, "_loud_epoch", 0) + 1
                c.song_active = False
                c.cam_active = False
                c._cam_epoch = getattr(c, "_cam_epoch", 0) + 1
                c.custom_stream_active = False

                live_cam = getattr(c, "_cam_live", None)
                c._cam_live = None
                if isinstance(live_cam, dict) and live_cam.get("reload_event") is not None:
                    live_cam["reload_event"].set()

                # Stop active audio/video transmission on frame 0
                for _vc in list(c.voice_clients):
                    try:
                        if _vc.is_playing():
                            _vc.stop()
                    except Exception:
                        pass

                # 2. Cancel & await RGB stream task so it cannot overwrite cleared presence
                _rgb_t = getattr(c, "_rgb_task", None)
                c.stop_rgb_task()
                if _rgb_t is not None and _rgb_t is not cur_task and hasattr(_rgb_t, "done") and not _rgb_t.done():
                    try:
                        await asyncio.wait_for(asyncio.gather(_rgb_t, return_exceptions=True), timeout=2.0)
                    except Exception:
                        pass

                # 3. Kill ^ping monitors
                _ping_tasks = [
                    _pt for _pt in list(getattr(c, "active_ping_tasks", {}).values())
                    if _pt is not cur_task and hasattr(_pt, "done") and not _pt.done()
                ]
                for _pt in _ping_tasks:
                    _pt.cancel()
                if _ping_tasks:
                    try:
                        await asyncio.wait_for(asyncio.gather(*_ping_tasks, return_exceptions=True), timeout=2.0)
                    except Exception:
                        pass
                if hasattr(c, "active_ping_tasks"):
                    c.active_ping_tasks.clear()
                if hasattr(c, "active_monitors"):
                    c.active_monitors.clear()
                if hasattr(c, "active_ping_deadlines"):
                    c.active_ping_deadlines.clear()

                # 4. Tear down sgcncall cleanly
                _armed = globals().get("SGCNCALL_ARMED")
                if isinstance(_armed, dict):
                    _armed.pop(uid, None)

                _st = getattr(c, "_sgcncall_state", None)
                c._sgcncall_state = None
                if isinstance(_st, dict):
                    _st["active"] = False
                    for _ev_key in ("sched_wake", "work_ready", "sweep_wake"):
                        _ev_obj = _st.get(_ev_key)
                        if _ev_obj is not None:
                            _ev_obj.set()
                    _sg_tasks = [
                        t for t in list(_st.get("tasks", []))
                        if t is not cur_task and hasattr(t, "done") and not t.done()
                    ]
                    for _t in _sg_tasks:
                        _t.cancel()
                    if _sg_tasks:
                        try:
                            await asyncio.wait_for(asyncio.gather(*_sg_tasks, return_exceptions=True), timeout=3.0)
                        except Exception:
                            pass
                    for _k in (
                        "tasks", "p0_queue", "p1_queue", "p0_set", "p1_set",
                        "in_flight", "dirty", "last_seen", "gc_last_win",
                        "gc_emoji_idx", "retry_heap", "gc_reset_at",
                        "gc_shared_streak", "dead_gcs",
                    ):
                        _container = _st.get(_k)
                        if hasattr(_container, "clear"):
                            _container.clear()
                    for _sk in ("session", "owned_session"):
                        _sess = _st.get(_sk)
                        if _sess and not _sess.closed:
                            try:
                                await _sess.close()
                            except Exception:
                                pass

                # 5. Cancel ALL background tasks owned by this node
                _exact_names = {
                    f"quest_{uid_s}",
                    f"song_{uid_s}",
                    f"cam_{uid_s}",
                    f"loud_{uid_s}",
                    f"slide_{uid_s}",
                    f"rgbstream_{uid_s}",
                    f"gcncall_{uid_s}",
                    f"gcspamall_{uid_s}",
                    f"gcleave_{uid_s}",
                    f"gcleaveall_{uid_s}",
                    f"gcremoveall_{uid_s}",
                }
                _owned_cancelled = []
                for _task in asyncio.all_tasks():
                    if _task is cur_task or _task.done():
                        continue
                    _tname = _task.get_name()
                    if (
                        _tname in _exact_names
                        or _tname.startswith((
                            f"sgcncall_{uid_s}",
                            f"quest_{uid_s}_",
                            f"serverjoin_{uid_s}_",
                            f"serverleave_{uid_s}_",
                            f"purge_{uid_s}_",
                            f"gcjoin_{uid_s}_",
                        ))
                        or (
                            _tname.startswith(("cgcnc_", "gccreate_", "gccall_", "cms_", "spam_", "gcnc_", "arcade_"))
                            and (f"_{uid_s}_" in _tname or _tname.endswith(f"_{uid_s}"))
                        )
                    ):
                        _task.cancel()
                        _owned_cancelled.append(_task)

                if _owned_cancelled:
                    try:
                        await asyncio.wait_for(asyncio.gather(*_owned_cancelled, return_exceptions=True), timeout=3.0)
                    except Exception:
                        pass

                # 6. Force-disconnect ALL voice/camera sockets (Server VC + Group Chat Op 4 fallback)
                for _vc in list(c.voice_clients):
                    try:
                        if _vc.is_playing():
                            _vc.stop()
                        await asyncio.wait_for(_vc.disconnect(force=True), timeout=4.0)
                    except Exception:
                        try:
                            if getattr(_vc, "guild", None) is not None:
                                await asyncio.wait_for(
                                    _vc.guild.change_voice_state(channel=None, self_video=False),
                                    timeout=3.0,
                                )
                        except Exception:
                            pass

                # Clear any ghost guild voice state left behind after a gateway drop/resume
                for _g in list(c.guilds):
                    _me = getattr(_g, "me", None)
                    if _me is not None and getattr(_me, "voice", None) is not None:
                        try:
                            await asyncio.wait_for(
                                _g.change_voice_state(channel=None, self_video=False),
                                timeout=2.0,
                            )
                        except Exception:
                            pass

                if c.ws and getattr(c.ws, "open", False):
                    # Clear any Group Chat call/camera state directly
                    try:
                        await asyncio.wait_for(
                            c.ws.send_as_json({
                                "op": 4,
                                "d": {
                                    "guild_id": None,
                                    "channel_id": None,
                                    "self_mute": True,
                                    "self_deaf": True,
                                    "self_video": False,
                                },
                            }),
                            timeout=2.0,
                        )
                    except Exception:
                        pass

                # Wipes cached IDENTIFY/RESUME presence + live Gateway presence
                await c.clear_presence_hard()

                # 7. Reset governor, close raw_session & purge caches
                c._gov_patched = False
                c._gov_active = False
                c._gov_session = None
                if hasattr(c, "_original_request"):
                    delattr(c, "_original_request")

                if c.raw_session and not c.raw_session.closed:
                    try:
                        await c.raw_session.close()
                    except Exception:
                        pass
                    c.raw_session = None

                c.processed_sspam_ids.clear()
                _conn = getattr(c, "_connection", None)
                if _conn is not None and getattr(_conn, "_messages", None) is not None:
                    _conn._messages.clear()

            await asyncio.gather(*(_lock_node(c) for c in all_nodes), return_exceptions=True)

            for _reg in (gcnc_tasks, spam_tasks, globals().get("quest_tasks")):
                if isinstance(_reg, dict):
                    for _tlist in list(_reg.values()):
                        if isinstance(_tlist, list):
                            for _t in _tlist:
                                if hasattr(_t, "cancel") and not _t.done():
                                    _t.cancel()
                        elif hasattr(_tlist, "cancel") and not _tlist.done():
                            _tlist.cancel()
                    _reg.clear()

            try:
                await message.delete()
            except Exception:
                pass
            try:
                await message.channel.send(
                    "> 🔒 **[SWARM LOCKED]** Ghost Protocol active. All streams, loops & voice killed.",
                    delete_after=4.0,
                )
            except Exception:
                pass

            _g_gc = globals().get("gc")
            if _g_gc is not None:
                _g_gc.collect()
            try:
                _libc = ctypes.CDLL("libc.so.6")
                _libc.malloc_trim.argtypes = [ctypes.c_size_t]
                _libc.malloc_trim.restype = ctypes.c_int
                _libc.malloc_trim(0)
            except Exception:
                pass
            return

        elif command == "unlock":
            # 🔓 WAKE UP PROTOCOL: Rebuild socket pool & wake background presence/cleaner loops across all nodes
            if message.author.id != MAIN_OWNER:
                return

            if not _mark_seen("_LOCK_CMD_SEEN", message.id):
                return

            globals()["SWARM_LOCKED"] = False
            globals()["ARCADE_KILL_SWITCH"] = False
            all_nodes = list(CLIENTS) if self in CLIENTS else [self] + list(CLIENTS)
            for c in all_nodes:
                c._last_presence_type = None
                if not c.is_closed():
                    c.ensure_raw_session()
            get_swarm_unlock_event().set()

            await asyncio.sleep(0.4)
            try:
                await message.delete()
            except Exception:
                pass
            try:
                await message.channel.send(
                    "> 🔓 **[SWARM UNLOCKED]** Network restored. All nodes active.",
                    delete_after=4.0,
                )
            except Exception:
                pass
            return
            
        elif command == "unplay":
            if message.author.id != MAIN_OWNER:
                return
            _unplay_seen = globals().setdefault("_UNPLAY_CMD_SEEN", set())
            if message.id in _unplay_seen:
                return
            _unplay_seen.add(message.id)
            if len(_unplay_seen) > 200:
                _unplay_seen.clear()

            globals()["ARCADE_KILL_SWITCH"] = True
            for _t in asyncio.all_tasks():
                if _t.get_name().startswith("arcade_") and not _t.done():
                    _t.cancel()

            try:
                await message.delete()
            except Exception:
                pass
            try:
                override_msg = await message.channel.send(
                    "> 🛑 **[SWARM OVERRIDE]** Transmitting EMP kill signal to all Arcade nodes..."
                )
                await asyncio.sleep(1.5)
                await override_msg.delete()
            except Exception:
                pass
            if not globals().get("SWARM_LOCKED"):
                globals()["ARCADE_KILL_SWITCH"] = False
            return
        
        elif command == "play":
            # Usage: ^play  OR  ^play @bot
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            # Atomic 1-bot election per message (works in ANY DM/GC even if ACTIVE_SWARM[0] isn't present)
            _play_seen = globals().setdefault("_PLAY_CMD_SEEN", set())
            if message.id in _play_seen:
                return
            _play_seen.add(message.id)
            if len(_play_seen) > 300:
                _play_seen.clear()

            channel_id = message.channel.id

            # Prevent stacking overlapping arcade panels in the same channel
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name().startswith(f"arcade_{channel_id}_") and not existing_task.done():
                    try:
                        await message.channel.send(
                            f"⚠️ An Arcade session is already active here. Tap ❌ or use `{PREFIX}unplay` first."
                        )
                    except Exception:
                        pass
                    return

            # Reset the kill switch on fresh boot
            globals()["ARCADE_KILL_SWITCH"] = False

            menu_panel = (
                "> 👑 **FORB1D🔥 // SUPREME ARCADE ENGINE**\n"
                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                "> 🐍 **[1]** `NEURAL WORM` (Snake)\n"
                "> 🏍️ **[2]** `TRON CYCLE` (Survival)\n"
                "> ☄️ **[3]** `METEOR DODGE` (Reaction)\n"
                "> 🧮 **[4]** `MATH BLASTER` (IQ Test)\n"
                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                "> 💡 *Tip: Anyone can tap to boot! (5m idle timeout)*"
            )

            try:
                panel = await message.channel.send(menu_panel)
            except Exception:
                return

            async def _arcade_runner():
                menu_controls = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "❌")
                last_controls = menu_controls

                def _is_killed():
                    return bool(
                        globals().get("ARCADE_KILL_SWITCH")
                        or globals().get("SWARM_LOCKED")
                        or self.is_closed()
                    )

                async def safe_edit(msg, content):
                    try:
                        await msg.edit(content=content)
                        return True
                    except discord.NotFound:
                        return False
                    except discord.HTTPException as err:
                        if getattr(err, "status", 0) == 429:
                            wait_s = getattr(err, "retry_after", None) or 1.2
                            await asyncio.sleep(min(float(wait_s), 5.0))
                            try:
                                await msg.edit(content=content)
                                return True
                            except Exception:
                                return False
                        return False
                    except Exception:
                        return False

                async def wait_reaction(check_fn, timeout_sec, include_remove=True):
                    """Zero-leak interruptible reaction waiter (polls kill switch every 0.5s without recreating listeners)."""
                    deadline = time.monotonic() + max(0.05, float(timeout_sec))
                    t_add = asyncio.create_task(self.wait_for("raw_reaction_add", check=check_fn))
                    tasks = [t_add]
                    t_rem = None
                    if include_remove:
                        t_rem = asyncio.create_task(self.wait_for("raw_reaction_remove", check=check_fn))
                        tasks.append(t_rem)

                    try:
                        while not _is_killed():
                            rem = deadline - time.monotonic()
                            if rem <= 0:
                                return None, False
                            done, _ = await asyncio.wait(
                                tasks,
                                timeout=min(0.5, rem),
                                return_when=asyncio.FIRST_COMPLETED,
                            )
                            if done:
                                finished = done.pop()
                                return finished.result(), (finished is t_rem)
                        return None, False
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        return None, False
                    finally:
                        for t in tasks:
                            if not t.done():
                                t.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)

                async def enforce_reaction_layout(msg, expected_emojis):
                    """Synchronously reconciles reactions (eliminates concurrent add/remove races & self-bot Forbidden loops)."""
                    if _is_killed():
                        return False

                    try:
                        fresh_msg = await msg.channel.fetch_message(msg.id)
                    except discord.NotFound:
                        return False
                    except Exception:
                        fresh_msg = msg

                    can_clear = False
                    if fresh_msg.guild is not None:
                        me = fresh_msg.guild.me
                        if me is not None:
                            try:
                                can_clear = bool(fresh_msg.channel.permissions_for(me).manage_messages)
                            except Exception:
                                can_clear = False

                    expected_set = set(expected_emojis)
                    my_existing = [str(r.emoji) for r in fresh_msg.reactions if r.me]
                    all_existing = [str(r.emoji) for r in fresh_msg.reactions]

                    # 1. Remove emojis not needed for the current screen
                    to_remove = all_existing if can_clear else my_existing
                    for old_e in to_remove:
                        if _is_killed():
                            return False
                        if old_e not in expected_set:
                            try:
                                if can_clear:
                                    await fresh_msg.clear_reaction(old_e)
                                else:
                                    await fresh_msg.remove_reaction(old_e, self.user)
                                await asyncio.sleep(0.3)
                            except discord.NotFound:
                                return False
                            except Exception:
                                pass

                    # 2. Add missing emojis in order (reuses shared emojis cleanly without flickering)
                    my_existing_set = set(my_existing)
                    for e in expected_emojis:
                        if _is_killed():
                            return False
                        if e in my_existing_set:
                            continue
                        for retry in range(4):
                            if _is_killed():
                                return False
                            try:
                                await fresh_msg.add_reaction(e)
                                await asyncio.sleep(0.35)
                                break
                            except discord.NotFound:
                                return False
                            except discord.HTTPException as err:
                                if getattr(err, "status", 0) == 429:
                                    wait_s = getattr(err, "retry_after", None)
                                    if wait_s is None and getattr(err, "response", None) is not None:
                                        try:
                                            wait_s = float(err.response.headers.get("Retry-After", 1.5))
                                        except (TypeError, ValueError):
                                            wait_s = 1.5
                                    await asyncio.sleep(min(float(wait_s or 1.5), 5.0) + 0.2)
                                else:
                                    break
                            except Exception:
                                break
                    return True

                async def clear_bot_reactions(msg, emojis):
                    for e in emojis:
                        try:
                            await msg.remove_reaction(e, self.user)
                            await asyncio.sleep(0.25)
                        except discord.NotFound:
                            return
                        except Exception:
                            pass

                try:
                    arcade_active = True

                    # ♾️ CONTINUOUS DASHBOARD LOOP (5-minute idle timeout prevents forever-zombie tasks)
                    while arcade_active and not _is_killed():
                        last_controls = menu_controls
                        if not await safe_edit(panel, menu_panel):
                            break
                        if not await enforce_reaction_layout(panel, menu_controls):
                            break
                        if _is_killed():
                            break

                        def check_menu(payload):
                            return (
                                payload.message_id == panel.id
                                and payload.user_id != self.user.id
                                and payload.emoji is not None
                                and bool(payload.emoji.name)
                                and str(payload.emoji.name) in menu_controls
                            )

                        payload, _ = await wait_reaction(check_menu, 300.0, include_remove=True)
                        if _is_killed():
                            break

                        if payload is None:
                            await safe_edit(panel, "> 💤 **Arcade Timeout (5m idle). System sleeping.**")
                            await clear_bot_reactions(panel, menu_controls)
                            return

                        choice = str(payload.emoji.name)

                        # 🛡️ SHUTDOWN SECURITY WALL
                        if choice == "❌":
                            if payload.user_id != MAIN_OWNER:
                                warning = (
                                    "> 🛑 **ACCESS DENIED**\n"
                                    "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                    "> ⚠️ Only the Supreme Owner (`FORB1D🔥`) can shut down the engine.\n"
                                    "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                    "> *Redirecting to dashboard in 3 seconds...*"
                                )
                                await safe_edit(panel, warning)
                                await asyncio.sleep(3.0)
                                try:
                                    await panel.remove_reaction("❌", discord.Object(id=payload.user_id))
                                except Exception:
                                    pass
                                continue
                            else:
                                await safe_edit(panel, "> 🛑 **Supreme Engine Terminated.**")
                                await clear_bot_reactions(panel, menu_controls)
                                return

                        board_size = 7

                        # =========================================================
                        # GAME 4: MATH BLASTER
                        # =========================================================
                        if choice == "4️⃣":
                            diff_menu = (
                                "> 🧮 **MATH BLASTER // DIFFICULTY**\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                "> 🟢 **[1]** `EASY` (+ / - | 15s Timer)\n"
                                "> 🟡 **[2]** `MEDIUM` ( * | 10s Timer)\n"
                                "> 🔴 **[3]** `HARD` (3 Terms | 6s Timer)\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                "> 💡 *Tap ⬅️ to return to dashboard.*"
                            )
                            diff_emojis = ("1️⃣", "2️⃣", "3️⃣", "⬅️")
                            last_controls = diff_emojis
                            if not await safe_edit(panel, diff_menu):
                                break
                            if not await enforce_reaction_layout(panel, diff_emojis):
                                break

                            def check_diff(p):
                                return (
                                    p.message_id == panel.id
                                    and p.user_id != self.user.id
                                    and p.emoji is not None
                                    and bool(p.emoji.name)
                                    and str(p.emoji.name) in diff_emojis
                                )

                            d_payload, _ = await wait_reaction(check_diff, 60.0, include_remove=False)
                            if _is_killed():
                                break
                            if d_payload is None or str(d_payload.emoji.name) == "⬅️":
                                continue

                            diff_choice = str(d_payload.emoji.name)
                            diff_mode, time_limit = (
                                ("EASY", 15.0) if diff_choice == "1️⃣"
                                else ("MEDIUM", 10.0) if diff_choice == "2️⃣"
                                else ("HARD", 6.0)
                            )

                            math_emojis = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")
                            last_controls = math_emojis
                            if not await enforce_reaction_layout(panel, math_emojis):
                                break

                            game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}

                            def check_math(p):
                                return (
                                    p.message_id == panel.id
                                    and p.user_id != self.user.id
                                    and p.emoji is not None
                                    and bool(p.emoji.name)
                                    and str(p.emoji.name) in math_emojis
                                )

                            while game_state["alive"] and not _is_killed():
                                if diff_mode == "EASY":
                                    a, b = random.randint(1, 20), random.randint(1, 20)
                                    op = random.choice(("+", "-"))
                                    correct = a + b if op == "+" else a - b
                                    eq_str = f"{a} {op} {b}"
                                elif diff_mode == "MEDIUM":
                                    a, b = random.randint(3, 12), random.randint(3, 12)
                                    correct, eq_str = a * b, f"{a} * {b}"
                                else:
                                    a, b, c = random.randint(10, 50), random.randint(5, 20), random.randint(2, 10)
                                    correct, eq_str = a + b - c, f"{a} + {b} - {c}"

                                options = [correct]
                                while len(options) < 4:
                                    fake = correct + random.randint(-10, 10)
                                    if fake not in options:
                                        options.append(fake)
                                random.shuffle(options)
                                correct_emoji = math_emojis[options.index(correct)]

                                # Monotonic deadline (cannot be frozen by spamming reaction removals)
                                q_deadline = time.monotonic() + time_limit
                                last_shown_sec = None
                                answered = False

                                while game_state["alive"] and not _is_killed():
                                    rem = q_deadline - time.monotonic()
                                    if rem <= 0:
                                        game_state["alive"] = False
                                        game_state["reason"] = "TIME OUT"
                                        break

                                    shown_sec = int(math.ceil(rem))
                                    if shown_sec != last_shown_sec:
                                        last_shown_sec = shown_sec
                                        filled = max(0, min(10, int((rem / time_limit) * 10)))
                                        bar = "█" * filled + "░" * (10 - filled)
                                        math_display = (
                                            f"> 🧮 **MATH BLASTER // {diff_mode}**\n"
                                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                            f"> 🏆 Score: `{game_state['score']}`\n"
                                            f"> ❓ Solve: **{eq_str} = ?**\n"
                                            f"> 1️⃣ `{options[0]}`  |  2️⃣ `{options[1]}`\n"
                                            f"> 3️⃣ `{options[2]}`  |  4️⃣ `{options[3]}`\n"
                                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                            f"> ⏳ `[{bar}] {shown_sec}s`"
                                        )
                                        if not await safe_edit(panel, math_display):
                                            game_state["alive"] = False
                                            game_state["reason"] = "MESSAGE DELETED / API ERROR"
                                            break

                                    m_payload, is_rem = await wait_reaction(
                                        check_math,
                                        min(1.0, max(0.05, q_deadline - time.monotonic())),
                                        include_remove=True,
                                    )
                                    if _is_killed():
                                        game_state["alive"] = False
                                        game_state["reason"] = "SWARM OVERRIDE"
                                        break

                                    if m_payload is not None:
                                        ans_emoji = str(m_payload.emoji.name)
                                        if ans_emoji == correct_emoji:
                                            game_state["score"] += 1
                                            game_state["last_player"] = f"<@{m_payload.user_id}>"
                                            answered = True
                                            break
                                        elif not is_rem:
                                            game_state["alive"] = False
                                            game_state["reason"] = f"INCORRECT (ANS: {correct})"
                                            break

                                if not answered and not game_state["alive"]:
                                    break

                            if _is_killed():
                                break

                            math_over = (
                                "> 👑 **FORB1D🔥 // MATH TERMINATED**\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                f"> 🏆 Score : `{game_state['score']}`\n"
                                f"> 👤 Player: {game_state['last_player']}\n"
                                f"> 🩸 Cause : `{game_state['reason']}`\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                "> *Rebooting dashboard...*"
                            )
                            await safe_edit(panel, math_over)
                            await asyncio.sleep(3.5)

                        # =========================================================
                        # GAMES 1, 2, 3: GRID GAMES (NEURAL WORM / TRON / METEOR)
                        # =========================================================
                        elif choice in ("1️⃣", "2️⃣", "3️⃣"):
                            controls = ("⬅️", "⬆️", "⬇️", "➡️")
                            last_controls = controls
                            if not await enforce_reaction_layout(panel, controls):
                                break

                            game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}
                            last_dir = (0, -1)
                            queued_dir = (0, -1)
                            px = 3
                            py = board_size - 1

                            if choice == "1️⃣":
                                snake = [(3, 3)]

                                def spawn_food():
                                    body = set(snake)
                                    free = [(x, y) for x in range(board_size) for y in range(board_size) if (x, y) not in body]
                                    return random.choice(free) if free else None

                                food = spawn_food()

                                def render_snake():
                                    body = set(snake)
                                    head = snake[0]
                                    grid = "\n".join(
                                        "".join(
                                            "🟩" if (x, y) == head else "🔲" if (x, y) in body else "🍎" if (x, y) == food else "⬛"
                                            for x in range(board_size)
                                        )
                                        for y in range(board_size)
                                    )
                                    return f"> 🐍 **NEURAL WORM** | Score: `{game_state['score']}`\n{grid}"

                                async def run_grid_game():
                                    nonlocal food, last_dir
                                    while game_state["alive"] and not _is_killed():
                                        last_dir = queued_dir
                                        hx, hy = snake[0]
                                        new_head = (hx + last_dir[0], hy + last_dir[1])
                                        if not (0 <= new_head[0] < board_size and 0 <= new_head[1] < board_size):
                                            game_state["alive"], game_state["reason"] = False, "CRASHED INTO WALL"
                                            break
                                        will_eat = new_head == food
                                        collision_body = snake if will_eat else snake[:-1]
                                        if new_head in collision_body:
                                            game_state["alive"], game_state["reason"] = False, "ATE OWN TAIL"
                                            break

                                        snake.insert(0, new_head)
                                        if will_eat:
                                            game_state["score"] += 1
                                            food = spawn_food()
                                            if food is None:
                                                game_state["alive"], game_state["reason"] = False, "BOARD CLEARED (WIN)"
                                                break
                                        else:
                                            snake.pop()

                                        if not await safe_edit(panel, render_snake()):
                                            game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED / API ERROR"
                                            break
                                        await asyncio.sleep(1.2)

                            elif choice == "2️⃣":
                                bike = (3, 3)
                                trail = set()

                                def render_tron():
                                    grid = "\n".join(
                                        "".join(
                                            "🟦" if (x, y) == bike else "💠" if (x, y) in trail else "⬛"
                                            for x in range(board_size)
                                        )
                                        for y in range(board_size)
                                    )
                                    return f"> 🏍️ **TRON SURVIVAL** | Score: `{game_state['score']}`\n{grid}"

                                async def run_grid_game():
                                    nonlocal bike, last_dir
                                    while game_state["alive"] and not _is_killed():
                                        last_dir = queued_dir
                                        trail.add(bike)
                                        bike = (bike[0] + last_dir[0], bike[1] + last_dir[1])
                                        if not (0 <= bike[0] < board_size and 0 <= bike[1] < board_size):
                                            game_state["alive"], game_state["reason"] = False, "CRASHED INTO WALL"
                                            break
                                        if bike in trail:
                                            game_state["alive"], game_state["reason"] = False, "HIT A TRAIL"
                                            break

                                        game_state["score"] += 1
                                        if not await safe_edit(panel, render_tron()):
                                            game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED / API ERROR"
                                            break
                                        await asyncio.sleep(1.0)

                            else:
                                meteors = []

                                def render_dodge():
                                    m_set = set(meteors)
                                    grid = "\n".join(
                                        "".join(
                                            "🚀" if (x == px and y == py) else "☄️" if (x, y) in m_set else "⬛"
                                            for x in range(board_size)
                                        )
                                        for y in range(board_size)
                                    )
                                    return f"> ☄️ **METEOR DODGE** | Score: `{game_state['score']}`\n{grid}"

                                async def run_grid_game():
                                    nonlocal meteors
                                    while game_state["alive"] and not _is_killed():
                                        meteors = [(mx, my + 1) for mx, my in meteors if my + 1 < board_size]
                                        if (px, py) in meteors:
                                            game_state["alive"], game_state["reason"] = False, "HIT BY METEOR"
                                            break
                                        if random.random() > 0.4:
                                            meteors.append((random.randint(0, board_size - 1), 0))

                                        game_state["score"] += 1
                                        if not await safe_edit(panel, render_dodge()):
                                            game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED / API ERROR"
                                            break
                                        await asyncio.sleep(1.0)

                            def check_ctrl(p):
                                return (
                                    p.message_id == panel.id
                                    and p.user_id != self.user.id
                                    and p.emoji is not None
                                    and bool(p.emoji.name)
                                    and str(p.emoji.name) in controls
                                )

                            game_task = asyncio.create_task(run_grid_game())
                            try:
                                while game_state["alive"] and not game_task.done() and not _is_killed():
                                    c_payload, _ = await wait_reaction(check_ctrl, 0.5, include_remove=True)
                                    if c_payload is None:
                                        continue
                                    emoji = str(c_payload.emoji.name)
                                    game_state["last_player"] = f"<@{c_payload.user_id}>"
                                    if choice in ("1️⃣", "2️⃣"):
                                        # Compare against last_dir (not queued_dir) so rapid double-taps can't reverse into neck
                                        if emoji == "⬅️" and last_dir != (1, 0):
                                            queued_dir = (-1, 0)
                                        elif emoji == "➡️" and last_dir != (-1, 0):
                                            queued_dir = (1, 0)
                                        elif emoji == "⬆️" and last_dir != (0, 1):
                                            queued_dir = (0, -1)
                                        elif emoji == "⬇️" and last_dir != (0, -1):
                                            queued_dir = (0, 1)
                                    else:
                                        if emoji == "⬅️" and px > 0:
                                            px -= 1
                                        elif emoji == "➡️" and px < board_size - 1:
                                            px += 1
                            finally:
                                if not game_task.done():
                                    game_task.cancel()
                                await asyncio.gather(game_task, return_exceptions=True)

                            if _is_killed():
                                break

                            game_over_panel = (
                                "> 👑 **FORB1D🔥 // SIMULATION TERMINATED**\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                f"> 🏆 Score : `{game_state['score']}`\n"
                                f"> 👤 Player: {game_state['last_player']}\n"
                                f"> 🩸 Cause : `{game_state['reason']}`\n"
                                "> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                "> *Rebooting dashboard...*"
                            )
                            await safe_edit(panel, game_over_panel)
                            await asyncio.sleep(3.5)

                    if _is_killed():
                        await safe_edit(panel, "> 🛑 **[SWARM OVERRIDE] Supreme Engine Terminated.**")
                        await clear_bot_reactions(panel, last_controls)

                except asyncio.CancelledError:
                    await safe_edit(panel, "> 🛑 **[SWARM OVERRIDE] Supreme Engine Terminated.**")
                    return
                except Exception as e:
                    print(f"⚠️ [{self.user.name}] Arcade Engine Error: {e}", flush=True)
                    await safe_edit(panel, "> 🛑 **Arcade Engine Halted (Internal Error).**")

            asyncio.create_task(_arcade_runner(), name=f"arcade_{channel_id}_{self.user.id}")

     
        
                    
    

        
                        
            
        elif command in ("cms", "custommsgspam"):
            # Usage: ^cms <exact text> <delay>  OR  ^cms @bot <exact text> <delay>
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            _cms_seen = globals().setdefault("_CMS_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _cms_seen:
                    return
                _cms_seen.add(message.id)
                if len(_cms_seen) > 300:
                    _cms_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 3:
                return await safe_send_once(f"❌ Usage: `{PREFIX}cms <exact text> <delay>`")

            try:
                # Strip ONLY mentioned swarm bots so victim pings (<@victim>) stay intact inside user_text
                raw_mid = " ".join(parts[1:-1])
                for _b in mentioned_bots:
                    raw_mid = raw_mid.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
                user_text = " ".join(raw_mid.split())

                if not user_text:
                    return await safe_send_once("❌ `text` cannot be empty.")

                if len(user_text) > 1990:
                    return await safe_send_once("❌ Text is too long for Discord's 2000-character limit.")

                try:
                    delay = float(parts[-1])
                    if math.isnan(delay) or math.isinf(delay) or delay < 0 or delay > 300:
                        raise ValueError
                except ValueError:
                    return await safe_send_once("❌ Error: Delay must be a valid number between `0` and `300`.")

                # Safe JSON helpers (zero local imports)
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                # 1. Pre-bake 50 full UTF-8 JSON packets ONCE (0 string/JSON work inside hot loop)
                invisible_chars = ("\u200B", "\u200C", "\u200D")
                pre_baked_packets = []
                for _ in range(50):
                    suffix = "".join(random.choices(invisible_chars, k=random.randint(3, 8)))
                    pre_baked_packets.append(_j_dumps({"content": f"{user_text}{suffix}"}))

                # 2. Per-bot dedup: replace only THIS bot's previous CMS loop in this channel
                # Naming with "spam_{channel_id}_cms_{user_id}" ensures ^unspam, ^uncms, ^lock & ^reset all kill it
                task_name = f"spam_{channel_id}_cms_{self.user.id}"
                for existing_task in asyncio.all_tasks():
                    if existing_task.get_name() == task_name and not existing_task.done():
                        existing_task.cancel()

                _spam_reg = globals().setdefault("spam_tasks", {})
                if channel_id not in _spam_reg or not isinstance(_spam_reg[channel_id], list):
                    _spam_reg[channel_id] = []

                # Authentic client headers built once outside the loop
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                # Ensure session is warm right away (auto-heals after ^lock -> ^unlock)
                self.ensure_raw_session()

                async def cms_loop():
                    target_url = f"https://discord.com/api/v9/channels/{channel_id}/messages"
                    req_timeout = aiohttp.ClientTimeout(total=10.0)
                    pool_len = len(pre_baked_packets)
                    backoff = 0.5

                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    try:
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = self.user.id % current_swarm_size

                    base_pace = delay if delay > 0 else 0.25
                    micro_stagger = min(my_math_id * (base_pace / float(current_swarm_size)), 15.0)
                    idx = my_math_id % pool_len

                    try:
                        if micro_stagger > 0:
                            await asyncio.sleep(micro_stagger)

                        while True:
                            if globals().get("SWARM_LOCKED"):
                                return

                            raw_packet = pre_baked_packets[idx]
                            idx = (idx + 1) % pool_len

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.post(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as response:
                                    # CRITICAL: Always drain body so aiohttp keeps TLS keep-alive sockets hot
                                    body_bytes = await response.read()
                                    status = response.status

                                if 200 <= status < 300:
                                    backoff = 0.5
                                    # Proactive bucket pause if remaining hits 0 (reduces avoidable 429s)
                                    bucket_wait = 0.0
                                    if response.headers.get("X-RateLimit-Remaining") == "0":
                                        reset_hdr = response.headers.get("X-RateLimit-Reset-After")
                                        if reset_hdr:
                                            try:
                                                bucket_wait = max(0.0, float(reset_hdr))
                                            except ValueError:
                                                bucket_wait = 0.0
                                    await asyncio.sleep(max(delay, bucket_wait))

                                elif status == 429:
                                    backoff = 0.5
                                    retry_after = 1.0
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                            retry_after = float(rate_data["retry_after"])
                                    except Exception:
                                        hdr = response.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 1.0
                                    await asyncio.sleep(max(0.2, retry_after) + 0.05)

                                elif status in (400, 401, 403, 404):
                                    # Token safety: halt immediately on kicked/deleted/invalid channel
                                    return

                                elif status >= 500:
                                    await asyncio.sleep(backoff)
                                    backoff = min(backoff * 2.0, 10.0)

                                else:
                                    await asyncio.sleep(max(0.2, delay))

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError):
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                            except Exception:
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)

                    except asyncio.CancelledError:
                        return
                    finally:
                        cur_task = asyncio.current_task()
                        ch_list = _spam_reg.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _spam_reg.pop(channel_id, None)

                task = asyncio.create_task(cms_loop(), name=task_name)
                _spam_reg[channel_id].append(task)

                if mentioned_bots:
                    await message.channel.send(
                        f"✅ FORB1D🔥 **{self.user.name}** CMS Engaged (`{delay}s`) | Text: `{user_text[:80]}`"
                    )
                else:
                    await safe_send_once(
                        f"✅ FORB1D🔥 **CMS Engaged** (`{len(ACTIVE_SWARM) or 1}` nodes | `{delay}s`) | Text: `{user_text[:80]}`"
                    )

            except Exception as e:
                await safe_send_once(f"❌ **{self.user.name}** Command Error: `{e}`")

        elif command in ("uncms", "uncustommsgspam"):
            # Usage: ^uncms (all bots here)  OR  ^uncms @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            my_task_name = f"spam_{channel_id}_cms_{self.user.id}"

            # Each bot cancels ONLY its own CMS task (prevents Bot #1 from stealing kills from Bots #2–#19)
            killed = False
            for task in asyncio.all_tasks():
                t_name = task.get_name()
                if t_name == my_task_name or (is_leader and t_name == f"cms_{channel_id}"):
                    if not task.done():
                        task.cancel()
                        killed = True

            # Clean only finished/cancelled references (never touches active ^rs/^cs/^fs tasks)
            _spam_reg = globals().get("spam_tasks", {})
            if channel_id in _spam_reg and isinstance(_spam_reg[channel_id], list):
                _spam_reg[channel_id] = [
                    t for t in _spam_reg[channel_id]
                    if hasattr(t, "done") and not t.done()
                ]
                if not _spam_reg[channel_id]:
                    _spam_reg.pop(channel_id, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.2)

            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated Custom Msg Spam here."
                )
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active CMS loops running here."
                )

        elif command in ("customgcnc", "cgcnc"):
            # Usage: ^cgcnc <text> <delay>  OR  ^cgcnc @bot <text> <delay>
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            _cgcnc_seen = globals().setdefault("_CGCNC_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _cgcnc_seen:
                    return
                _cgcnc_seen.add(message.id)
                if len(_cgcnc_seen) > 300:
                    _cgcnc_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 3:
                return await safe_send_once(f"❌ Usage: `{PREFIX}cgcnc <text> <delay>` or `{PREFIX}cgcnc @bot <text> <delay>`")

            if not isinstance(message.channel, discord.GroupChannel):
                return await safe_send_once("❌ FORB1D🔥 Error: This command only works in Group Chats.")

            try:
                # Strip ONLY mentioned swarm bots from the text
                raw_mid = " ".join(parts[1:-1])
                for _b in mentioned_bots:
                    raw_mid = raw_mid.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
                base_name = " ".join(raw_mid.split())

                if not base_name:
                    return await safe_send_once("❌ Error: GC name text cannot be empty.")

                try:
                    raw_delay = float(parts[-1])
                    if math.isnan(raw_delay) or math.isinf(raw_delay) or raw_delay < 0 or raw_delay > 300:
                        raise ValueError
                    delay = max(raw_delay, 0.05)
                except ValueError:
                    return await safe_send_once("❌ Error: Delay must be a valid number between `0` and `300` (e.g. `0.1`).")

                if len(base_name) > 85:
                    base_name = base_name[:85].strip()

                # Safe JSON helpers (zero local imports)
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                emojis = (
                    "☣️", "☢️", "⚠️", "🛑", "⛔", "🚫", "💢", "🩸",
                    "🪓", "🔪", "🗡️", "⚔️", "💣", "🧨", "🔫", "🏴‍☠️",
                    "👻", "👽", "👾", "🤖", "👺", "👹", "👁️", "🧠",
                    "🕸️", "🕷️", "🦂", "🐍", "🌑", "🌪️", "☄️", "💥",
                    "🧿", "🔮", "🎭", "🃏", "🎲", "🎯", "🔌", "⚙️", "⛓️",
                )

                # 1. Pre-bake all 41 UTF-8 JSON payloads ONCE (strictly <= 100 chars, zero hot-loop string/JSON math)
                pre_baked_payloads = [
                    _j_dumps({"name": f"{base_name} - {e}"[:100]})
                    for e in emojis
                ]

                # 2. Per-bot task dedup (fixes multi-bot swarms cancelling each other; matches ^lock & ^reset)
                task_name = f"cgcnc_{channel_id}_{self.user.id}"
                for existing_task in asyncio.all_tasks():
                    if existing_task.get_name() == task_name and not existing_task.done():
                        existing_task.cancel()

                _gcnc_reg = globals().setdefault("gcnc_tasks", {})
                if channel_id not in _gcnc_reg or not isinstance(_gcnc_reg[channel_id], list):
                    _gcnc_reg[channel_id] = []

                # Authentic client headers built once outside the loop
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                # Ensure session is warm immediately (auto-heals after ^lock -> ^unlock)
                self.ensure_raw_session()

                async def cgcnc_loop():
                    target_url = f"https://discord.com/api/v9/channels/{channel_id}"
                    req_timeout = aiohttp.ClientTimeout(total=8.0)
                    pool_len = len(pre_baked_payloads)

                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    try:
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = self.user.id % current_swarm_size

                    # Stagger swarm bots evenly across the requested delay
                    micro_stagger = min(my_math_id * (delay / float(current_swarm_size)), 10.0)
                    last_idx = -1
                    consecutive_429s = 0
                    net_backoff = 0.5

                    try:
                        await asyncio.sleep(micro_stagger + random.uniform(0.02, 0.12))

                        while True:
                            if globals().get("SWARM_LOCKED"):
                                return

                            # Pick a random index guaranteed different from the last rename
                            pick = random.randrange(pool_len - 1)
                            if pick >= last_idx and last_idx != -1:
                                pick += 1
                            last_idx = pick
                            raw_packet = pre_baked_payloads[pick]

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.patch(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as resp:
                                    # CRITICAL: Always drain body so aiohttp reuses the hot keep-alive TLS socket
                                    body_bytes = await resp.read()
                                    status = resp.status

                                if 200 <= status < 300:
                                    consecutive_429s = 0
                                    net_backoff = 0.5

                                    # Proactively honor bucket reset if remaining hits 0
                                    bucket_wait = 0.0
                                    if resp.headers.get("X-RateLimit-Remaining") == "0":
                                        reset_hdr = resp.headers.get("X-RateLimit-Reset-After")
                                        if reset_hdr:
                                            try:
                                                bucket_wait = max(0.0, float(reset_hdr))
                                            except ValueError:
                                                bucket_wait = 0.0

                                    jitter = random.uniform(delay * 0.1, delay * 0.35)
                                    await asyncio.sleep(max(delay + jitter, bucket_wait))

                                elif status == 429:
                                    consecutive_429s += 1
                                    net_backoff = 0.5
                                    retry_after = 1.0
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                            retry_after = float(rate_data["retry_after"])
                                    except Exception:
                                        hdr = resp.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 1.0

                                    scope = (resp.headers.get("X-RateLimit-Scope") or "").lower()
                                    if scope == "shared":
                                        # Shared bucket lock -> light pad keeps speed crisp
                                        pad = random.uniform(0.05, 0.2)
                                    else:
                                        # User/global 429 -> capped adaptive padding protects tokens
                                        pad = min(random.uniform(0.3, 0.8) * consecutive_429s, 4.0)

                                    await asyncio.sleep(max(0.1, retry_after) + pad)

                                elif status in (400, 401, 403, 404):
                                    # Kicked from GC, deleted GC, or dead token -> stop immediately
                                    return

                                elif status >= 500:
                                    await asyncio.sleep(net_backoff)
                                    net_backoff = min(net_backoff * 2.0, 10.0)

                                else:
                                    await asyncio.sleep(random.uniform(1.0, 2.0))

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError):
                                await asyncio.sleep(net_backoff)
                                net_backoff = min(net_backoff * 2.0, 10.0)
                            except Exception:
                                await asyncio.sleep(net_backoff)
                                net_backoff = min(net_backoff * 2.0, 10.0)

                    except asyncio.CancelledError:
                        return
                    finally:
                        # Prune ONLY this finished task from gcnc_tasks (never wipes ^gcnc/^gccall)
                        cur_task = asyncio.current_task()
                        ch_list = _gcnc_reg.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _gcnc_reg.pop(channel_id, None)

                task = asyncio.create_task(cgcnc_loop(), name=task_name)
                _gcnc_reg[channel_id].append(task)

                if mentioned_bots:
                    await message.channel.send(
                        f"✅ FORB1D🔥 **{self.user.name}** CUSTOM GCNC ENGAGED (`{delay}s`) | Text: `{base_name} - [Glitch]`"
                    )
                else:
                    await safe_send_once(
                        f"✅ FORB1D🔥 **CUSTOM GCNC ENGAGED** (`{len(ACTIVE_SWARM) or 1}` nodes | `{delay}s`) | Text: `{base_name} - [Glitch]`"
                    )

            except Exception as e:
                await safe_send_once(f"❌ **{self.user.name}** Command Error: `{e}`")

        elif command in ("uncustomgcnc", "uncgcnc"):
            # Usage: ^uncgcnc (all bots here)  OR  ^uncgcnc @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            my_task_name = f"cgcnc_{channel_id}_{self.user.id}"

            # Each bot cancels ONLY its own cgcnc task (fixes Bot #1 stealing kills from Bots #2–#19)
            killed = False
            for task in asyncio.all_tasks():
                t_name = task.get_name()
                if t_name == my_task_name or (is_leader and t_name == f"cgcnc_{channel_id}"):
                    if not task.done():
                        task.cancel()
                        killed = True

            # Surgically prune only finished tasks (preserves any active ^gcnc or ^gccall tasks)
            _gcnc_reg = globals().get("gcnc_tasks", {})
            if channel_id in _gcnc_reg and isinstance(_gcnc_reg[channel_id], list):
                _gcnc_reg[channel_id] = [
                    t for t in _gcnc_reg[channel_id]
                    if hasattr(t, "done") and not t.done()
                ]
                if not _gcnc_reg[channel_id]:
                    _gcnc_reg.pop(channel_id, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.2)

            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated Custom GC Flasher here."
                )
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active Custom GC Flasher running here."
                )

        elif command == "blacklist":
            # Usage: ^blacklist (global ON)  |  ^blacklist @user1 @user2  |  ^blacklist list
            _seen = globals().setdefault("_BLACKLIST_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # SECURITY: Restrict to main owner (sent once cleanly)
            if message.author.id != MAIN_OWNER:
                try:
                    await message.channel.send("❌ Access Denied: Only the Main Owner can use blacklist.")
                except Exception:
                    pass
                return

            _bl_set = globals().setdefault("BLACKLISTED_USERS", set())

            # Quick viewer: ^blacklist list
            if not message.mentions and len(parts) == 2 and parts[1].lower() == "list":
                mode_str = "ON 🔴" if globals().get("GLOBAL_BLACKLIST_MODE", False) else "OFF 🟢"
                if not _bl_set:
                    return await message.channel.send(
                        f"🛡️ **FORB1D🔥 Blacklist Status** — Global Mode: `{mode_str}` | Targeted Users: `0`"
                    )
                lines = [f"> 🚫 <@{uid}>" for uid in list(_bl_set)[:25]]
                return await message.channel.send(
                    f"🛡️ **FORB1D🔥 BLACKLISTED USERS ({len(_bl_set)})** | Global: `{mode_str}`\n" + "\n".join(lines)
                )

            if not message.mentions:
                globals()["GLOBAL_BLACKLIST_MODE"] = True
                try:
                    await message.channel.send("🛡️ FORB1D🔥 Global Blacklist Mode: `ON 🔴 (Randos silently ignored)`")
                except Exception:
                    pass
                return

            # Block blacklisting MAIN_OWNER, AUTHORIZED_USERS, or your own swarm bots
            protected_ids = {MAIN_OWNER} | set(AUTHORIZED_USERS) | set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added = []
            already_bl = []
            skipped_prot = []

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                if target.id in protected_ids:
                    skipped_prot.append(target.name)
                    continue
                if target.id not in _bl_set:
                    _bl_set.add(target.id)
                    added.append(target.name)
                else:
                    already_bl.append(target.name)

            try:
                if added:
                    notes = []
                    if already_bl:
                        notes.append(f"already blacklisted: {', '.join(already_bl)}")
                    if skipped_prot:
                        notes.append(f"protected/ignored: {', '.join(skipped_prot)}")
                    extra = f" *({' | '.join(notes)})*" if notes else ""
                    await message.channel.send(
                        f"🚫 FORB1D🔥 **Blacklisted**: `{', '.join(added)}` — silently ignored.{extra}"
                    )
                elif already_bl:
                    await message.channel.send(
                        f"⚠️ Already blacklisted: `{', '.join(already_bl)}`."
                    )
                else:
                    await message.channel.send(
                        f"⚠️ Cannot blacklist protected/swarm accounts: `{', '.join(skipped_prot)}`."
                    )
            except Exception:
                pass

        elif command == "unblacklist":
            # Usage: ^unblacklist (global OFF + clear list)  |  ^unblacklist @user1 @user2
            _seen = globals().setdefault("_BLACKLIST_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # SECURITY: Restrict to main owner
            if message.author.id != MAIN_OWNER:
                return

            _bl_set = globals().setdefault("BLACKLISTED_USERS", set())

            if not message.mentions:
                globals()["GLOBAL_BLACKLIST_MODE"] = False
                count = len(_bl_set)
                _bl_set.clear()
                try:
                    await message.channel.send(
                        f"✅ FORB1D🔥 Global Blacklist Mode: `OFF 🟢` | Cleared `{count}` targeted user(s)."
                    )
                except Exception:
                    pass
                return

            seen_targets = set()
            removed = []
            not_found = []

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                was_present = target.id in _bl_set or str(target.id) in _bl_set
                _bl_set.discard(target.id)
                _bl_set.discard(str(target.id))
                if was_present:
                    removed.append(target.name)
                else:
                    not_found.append(target.name)

            try:
                if removed:
                    await message.channel.send(
                        f"✅ FORB1D🔥 **Removed from blacklist**: `{', '.join(removed)}` (`{len(_bl_set)}` remaining)."
                    )
                else:
                    await message.channel.send(
                        f"⚠️ Not currently blacklisted: `{', '.join(not_found)}`."
                    )
            except Exception:
                pass

        elif command == "antiratelimit":
            sess = self.ensure_raw_session()
            # Re-bind original _request if raw_session was rebuilt after ^lock -> ^unlock
            if getattr(self, "_gov_session", None) is not sess:
                self._gov_session = sess
                self._original_request = sess._request
                self._gov_patched = False

            if len(parts) < 2:
                state_txt = "ACTIVE 🟢 (TCP Bottleneck Engaged)" if getattr(self, "_gov_active", False) else "DISABLED 🔴 (Raw Speed)"
                return await message.channel.send(f"🛡️ **{self.user.name}** Rate-Limit Governor is currently: `{state_txt}`")

            mode = parts[1].lower()
            if mode == "on":
                self._gov_active = True
                if not getattr(self, "_gov_patched", False):
                    gov_sem = globals().setdefault("SWARM_GOV_SEM", asyncio.Semaphore(4))

                    async def throttled_request(*args, _sem=gov_sem, **kwargs):
                        async with _sem:
                            await asyncio.sleep(0.12)
                            return await self._original_request(*args, **kwargs)

                    sess._request = throttled_request
                    self._gov_patched = True
                await message.channel.send(f"🛡️ FORB1D🔥 **{self.user.name}** engaged **TCP Governor**.")
            elif mode == "off":
                self._gov_active = False
                if getattr(self, "_gov_patched", False):
                    sess._request = self._original_request
                    self._gov_patched = False
                await message.channel.send(f"⚠️ FORB1D🔥 **{self.user.name}** disengaged Governor. Max socket speed restored.")

        elif command in ("shutdown", "kill"):
            if message.author.id != MAIN_OWNER or not _mark_seen("_SHUTDOWN_CMD_SEEN", message.id, 100):
                return

            globals()["SWARM_LOCKED"] = True
            globals()["ARCADE_KILL_SWITCH"] = True

            try:
                await message.channel.send(
                    f"💀 **FORB1D🔥** Gracefully shutting down `{len(CLIENTS) or 1}` node(s)..."
                )
            except Exception:
                pass

            # Stop all voice clients, cam streams & FFmpeg subprocesses across every node first
            for c in list(CLIENTS):
                c.loud_active = False
                c.song_active = False
                c.cam_active = False
                c._loud_epoch = getattr(c, "_loud_epoch", 0) + 1
                c._cam_epoch = getattr(c, "_cam_epoch", 0) + 1
                c.stop_rgb_task()
                for vc in list(c.voice_clients):
                    try:
                        if vc.is_playing():
                            vc.stop()
                        await asyncio.wait_for(vc.disconnect(force=True), timeout=2.0)
                    except Exception:
                        pass

            # Close every client's WebSocket & aiohttp sessions cleanly
            try:
                await asyncio.wait_for(
                    asyncio.gather(
                        *(c.close() for c in list(CLIENTS) if not c.is_closed()),
                        return_exceptions=True,
                    ),
                    timeout=8.0,
                )
            except Exception:
                pass

            os._exit(0)
            

        elif command == "quest" or command == "runquest":
            # Usage: ^quest @bot1 @bot2  OR  ^quest all
            args_lower = [p.lower() for p in parts]
            is_all = "all" in args_lower
            mentioned_bots = [m for m in message.mentions if m.id in ACTIVE_SWARM or m == self.user]

            if not is_all and not mentioned_bots:
                if not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]:
                    return await message.channel.send(
                        f"❌ **{self.user.name}** Usage: `{PREFIX}quest @bot1 @bot2` or `{PREFIX}quest all`"
                    )
                return
            if not is_all and self.user not in mentioned_bots:
                return

            # Prevent duplicate concurrent quest runners on the same bot
            quest_task_name = f"quest_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == quest_task_name and not existing_task.done():
                    return await message.channel.send(
                        f"⚠️ **{self.user.name}** Quest Injector is already running!"
                    )

            # Stagger startup on ^quest all so bots don't slam Discord's panel/API at the exact same ms
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if is_all:
                await asyncio.sleep((my_idx % 12) * 0.45 + random.uniform(0.05, 0.2))

            try:
                panel_msg = await message.channel.send(
                    f"`[!] FORB1D🔥 // NODE {self.user.name} BOOTING NEURAL INJECTOR...`"
                )
            except Exception:
                return

            async def execute_quest_routine():
                import base64 as _b64
                from datetime import datetime as _dt

                active_game_hb_url = None
                active_game_app_id = None
                desktop_headers = None
                req_timeout = aiohttp.ClientTimeout(total=12.0)

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                async def _safe_edit(text):
                    try:
                        await panel_msg.edit(content=text)
                    except Exception:
                        pass

                def build_hyper_panel(sys_status, q_name="AWAITING...", q_type="SCAN", curr_val=0, target_val=1, done=0, total=0):
                    safe_target = max(1, int(target_val))
                    pct = min(100, int((curr_val / safe_target) * 100))
                    filled = int(pct / 10)
                    bar = "█" * filled + "▒" * (10 - filled)
                    t_str = f"{safe_target}s" if safe_target < 60 else f"{safe_target // 60}m {safe_target % 60}s"
                    c_int = max(0, int(curr_val))
                    c_str = f"{c_int}s" if c_int < 60 else f"{c_int // 60}m {c_int % 60}s"
                    return (
                        f"```yaml\n"
                        f"⚡ FORB1D // ZERO-ERROR QUEST INJECTOR ⚡\n"
                        f"=======================================\n"
                        f"[+] Node      : {self.user.name}\n"
                        f"[+] Queue     : {done} / {total} Neutralized\n\n"
                        f"> TARGET LOCK : {str(q_name)[:42]}\n"
                        f"> VECTOR      : {q_type} TELEMETRY\n"
                        f"> UPLINK      : {c_str} / {t_str}\n"
                        f"> PAYLOAD     : [{bar}] {pct}%\n\n"
                        f"[!] SYSTEM    : {sys_status}\n"
                        f"=======================================\n"
                        f"```"
                    )

                def is_quest_active(q_config):
                    try:
                        now_ts = time.time()
                        expires = q_config.get("expires_at")
                        if expires:
                            if now_ts > _dt.fromisoformat(expires.replace("Z", "+00:00")).timestamp():
                                return False
                        starts = q_config.get("starts_at")
                        if starts:
                            if now_ts < _dt.fromisoformat(starts.replace("Z", "+00:00")).timestamp():
                                return False
                    except Exception:
                        pass
                    return True

                def extract_retry_after(resp, raw_bytes, default_s=5.0):
                    try:
                        parsed = _j_loads(raw_bytes)
                        if isinstance(parsed, dict) and parsed.get("retry_after") is not None:
                            return max(1.0, float(parsed["retry_after"]))
                    except Exception:
                        pass
                    hdr = resp.headers.get("Retry-After")
                    if hdr:
                        try:
                            return max(1.0, float(hdr))
                        except ValueError:
                            pass
                    return default_s

                async def absorb_penalty(wait_seconds, phase_name, q_name, q_type, c_prog, t_prog, q_done, t_quests):
                    unlock_at = time.monotonic() + max(0.5, float(wait_seconds))
                    while True:
                        if globals().get("SWARM_LOCKED"):
                            return False
                        rem = unlock_at - time.monotonic()
                        if rem <= 0:
                            break
                        sys_msg = f"🛑 COOLDOWN ACTIVE. AUTO-RESUMING IN {int(math.ceil(rem))}s..."
                        await _safe_edit(build_hyper_panel(sys_msg, q_name, q_type, c_prog, t_prog, q_done, t_quests))
                        await asyncio.sleep(min(10.0, rem))
                    await _safe_edit(build_hyper_panel(f"♻️ COOLDOWN CLEARED. RESUMING {phase_name}...", q_name, q_type, c_prog, t_prog, q_done, t_quests))
                    return True

                try:
                    # 1. FORGE DESKTOP CLIENT HEADERS (matches native client fingerprint)
                    client_uuid = str(uuid.uuid4())
                    super_props = {
                        "os": "Windows", "browser": "Discord Client", "release_channel": "stable",
                        "client_version": "1.0.9215", "os_version": "10.0.19045", "os_arch": "x64",
                        "app_arch": "x64", "system_locale": "en-US", "has_client_mods": False,
                        "client_launch_id": client_uuid,
                        "browser_user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) discord/1.0.9215 Chrome/138.0.7204.251 Electron/37.6.0 Safari/537.36",
                        "browser_version": "37.6.0", "os_sdk_version": "19045",
                        "client_build_number": 471091, "native_build_number": 72186, "client_event_source": None,
                    }
                    desktop_headers = {
                        "Authorization": str(self.http.token),
                        "Content-Type": "application/json",
                        "User-Agent": super_props["browser_user_agent"],
                        "X-Super-Properties": _b64.b64encode(json.dumps(super_props).encode("utf-8")).decode("utf-8"),
                        "X-Discord-Locale": "en-US",
                        "Origin": "https://discord.com",
                        "Referer": "https://discord.com/channels/@me",
                    }

                    # 2. FETCH ACTIVE QUESTS (always drains response body)
                    sess = self.ensure_raw_session()
                    async with sess.get("https://discord.com/api/v10/quests/@me", headers=desktop_headers, timeout=req_timeout) as resp:
                        raw_body = await resp.read()
                        if resp.status != 200:
                            return await _safe_edit(build_hyper_panel(f"API REJECTED STATUS {resp.status}"))
                        data = _j_loads(raw_body)
                        quests = data.get("quests", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])

                    # 3. FILTER ONLY SUPPORTED QUESTS & SORT FASTEST FIRST
                    valid_quests = []
                    for q in quests:
                        if not isinstance(q, dict):
                            continue
                        u_stat = q.get("user_status") or {}
                        if u_stat.get("completed_at"):
                            continue

                        cfg = q.get("config") or {}
                        if not is_quest_active(cfg):
                            continue

                        tcfg = cfg.get("task_config_v2") or cfg.get("task_config") or {}
                        tasks = tcfg.get("tasks") or {}

                        task_key = None
                        target_time = None
                        q_type = None
                        if "WATCH_VIDEO" in tasks:
                            task_key = "WATCH_VIDEO"
                            target_time = tasks["WATCH_VIDEO"].get("target", 60)
                            q_type = "VIDEO"
                        elif "WATCH_VIDEO_ON_MOBILE" in tasks:
                            task_key = "WATCH_VIDEO_ON_MOBILE"
                            target_time = tasks["WATCH_VIDEO_ON_MOBILE"].get("target", 60)
                            q_type = "VIDEO"
                        elif "PLAY_ON_DESKTOP" in tasks and (cfg.get("application") or {}).get("id"):
                            task_key = "PLAY_ON_DESKTOP"
                            target_time = tasks["PLAY_ON_DESKTOP"].get("target", 900)
                            q_type = "GAME"
                        else:
                            # Skip unsupported types (e.g., STREAM_ON_DESKTOP) instead of faking completion
                            continue

                        # Resume from existing server progress if partially done
                        existing_prog = float(((u_stat.get("progress") or {}).get(task_key) or {}).get("value") or 0.0)
                        q["_parsed_target"] = max(1.0, float(target_time))
                        q["_parsed_type"] = q_type
                        q["_parsed_key"] = task_key
                        q["_existing_prog"] = existing_prog
                        valid_quests.append(q)

                    valid_quests.sort(key=lambda x: x["_parsed_target"] - x["_existing_prog"])
                    total_quests = len(valid_quests)
                    quests_done = 0
                    quests_skipped = 0

                    if total_quests == 0:
                        return await _safe_edit(build_hyper_panel("NO SUPPORTED ACTIVE QUESTS FOUND.", target_val=1))

                    # 4. EXECUTE QUEUE
                    for quest in valid_quests:
                        if globals().get("SWARM_LOCKED"):
                            return await _safe_edit(build_hyper_panel("HALTED // SWARM LOCKED.", done=quests_done, total=total_quests))

                        quest_id = quest.get("id")
                        q_type = quest["_parsed_type"]
                        task_key = quest["_parsed_key"]
                        target_time = quest["_parsed_target"]
                        current_progress = quest["_existing_prog"]

                        config = quest.get("config") or {}
                        messages_cfg = config.get("messages") or {}
                        quest_name = messages_cfg.get("quest_name") or messages_cfg.get("game_title") or str(quest_id)
                        app_id = (config.get("application") or {}).get("id")

                        await _safe_edit(build_hyper_panel("CHECKING ENROLLMENT...", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                        # Auto-enroll if not already enrolled
                        user_status = quest.get("user_status") or {}
                        if not user_status.get("enrolled_at"):
                            enroll_url = f"https://discord.com/api/v10/quests/{quest_id}/enroll"
                            enroll_body = {"location": 11, "is_targeted": False, "metadata_raw": quest.get("metadata_raw")}
                            for key in ("traffic_metadata_raw", "traffic_metadata_sealed", "location_metadata"):
                                if quest.get(key) is not None:
                                    enroll_body[key] = quest[key]

                            enrolled = False
                            for _ in range(5):
                                if globals().get("SWARM_LOCKED"):
                                    return await _safe_edit(build_hyper_panel("HALTED // SWARM LOCKED.", done=quests_done, total=total_quests))
                                sess = self.ensure_raw_session()
                                async with sess.post(enroll_url, json=enroll_body, headers=desktop_headers, timeout=req_timeout) as e_resp:
                                    e_raw = await e_resp.read()
                                    if e_resp.status in (200, 204):
                                        enrolled = True
                                        break
                                    elif e_resp.status == 429:
                                        wait_s = extract_retry_after(e_resp, e_raw, 5.0)
                                        if not await absorb_penalty(wait_s, "ENROLLMENT", quest_name, q_type, 0, target_time, quests_done, total_quests):
                                            return
                                    elif e_resp.status == 401:
                                        return await _safe_edit(build_hyper_panel("HALTED // TOKEN UNAUTHORIZED (401)", quest_name, q_type, 0, target_time, quests_done, total_quests))
                                    else:
                                        break

                            if not enrolled:
                                quests_skipped += 1
                                await _safe_edit(build_hyper_panel("ENROLLMENT REJECTED. SKIPPING.", quest_name, q_type, 0, target_time, quests_done, total_quests))
                                await asyncio.sleep(2.0)
                                continue

                        quest_completed = False

                        # --- VECTOR A: VIDEO QUEST (1:1 Monotonic Time Sync) ---
                        if q_type == "VIDEO":
                            video_url = f"https://discord.com/api/v10/quests/{quest_id}/video-progress"
                            session_start = time.monotonic() - current_progress
                            err_streak = 0

                            while current_progress < target_time:
                                if globals().get("SWARM_LOCKED"):
                                    return await _safe_edit(build_hyper_panel("HALTED // SWARM LOCKED.", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                                current_progress = min(target_time, time.monotonic() - session_start)
                                sess = self.ensure_raw_session()
                                try:
                                    async with sess.post(
                                        video_url,
                                        json={"timestamp": round(current_progress, 2)},
                                        headers=desktop_headers,
                                        timeout=req_timeout,
                                    ) as v_resp:
                                        v_raw = await v_resp.read()
                                        if v_resp.status == 200:
                                            err_streak = 0
                                            v_data = _j_loads(v_raw)
                                            if isinstance(v_data, dict) and v_data.get("completed_at"):
                                                quest_completed = True
                                                break
                                        elif v_resp.status == 429:
                                            wait_s = extract_retry_after(v_resp, v_raw, 5.0)
                                            pause_t0 = time.monotonic()
                                            if not await absorb_penalty(wait_s, "VIDEO SYNC", quest_name, q_type, current_progress, target_time, quests_done, total_quests):
                                                return
                                            # Shift start clock so anti-cheat doesn't see a time jump
                                            session_start += (time.monotonic() - pause_t0)
                                            continue
                                        elif v_resp.status == 401:
                                            return await _safe_edit(build_hyper_panel("HALTED // TOKEN UNAUTHORIZED (401)", quest_name, q_type, current_progress, target_time, quests_done, total_quests))
                                        elif v_resp.status in (400, 403, 404):
                                            break
                                        else:
                                            err_streak += 1
                                            if err_streak >= 5:
                                                break
                                except (aiohttp.ClientError, asyncio.TimeoutError):
                                    err_streak += 1
                                    if err_streak >= 5:
                                        break

                                await _safe_edit(build_hyper_panel("STREAMING VIDEO (1:1 TIME SYNC)...", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                                if current_progress >= target_time:
                                    # Final completion ping at exact target timestamp
                                    quest_completed = True
                                    break

                                await asyncio.sleep(min(10.0, max(1.0, target_time - current_progress)))

                        # --- VECTOR B: DESKTOP GAME QUEST (Native 60s Heartbeat) ---
                        elif q_type == "GAME" and app_id:
                            heartbeat_url = f"https://discord.com/api/v10/quests/{quest_id}/heartbeat"
                            active_game_hb_url = heartbeat_url
                            active_game_app_id = app_id

                            self.stop_rgb_task()
                            self.custom_stream_active = True
                            game_activity = discord.Activity(
                                type=discord.ActivityType.playing,
                                name=quest_name,
                                application_id=int(app_id),
                            )
                            try:
                                await self.change_presence(activity=game_activity, status=discord.Status.online)
                            except Exception:
                                pass

                            await asyncio.sleep(5.0)
                            stall_streak = 0
                            err_streak = 0

                            while current_progress < target_time:
                                if globals().get("SWARM_LOCKED"):
                                    return await _safe_edit(build_hyper_panel("HALTED // SWARM LOCKED.", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                                sess = self.ensure_raw_session()
                                try:
                                    async with sess.post(
                                        heartbeat_url,
                                        json={"application_id": app_id, "terminal": False},
                                        headers=desktop_headers,
                                        timeout=req_timeout,
                                    ) as h_resp:
                                        h_raw = await h_resp.read()
                                        if h_resp.status == 200:
                                            err_streak = 0
                                            h_data = _j_loads(h_raw)
                                            if isinstance(h_data, dict):
                                                if h_data.get("completed_at"):
                                                    quest_completed = True
                                                    break
                                                prog_map = h_data.get("progress") or {}
                                                reported_prog = float(((prog_map.get(task_key) or {}).get("value")) or current_progress)
                                                if reported_prog > current_progress:
                                                    current_progress = reported_prog
                                                    stall_streak = 0
                                                else:
                                                    stall_streak += 1
                                                    # Abort cleanly if Discord stops crediting progress for 5 straight minutes
                                                    if stall_streak >= 5:
                                                        break
                                        elif h_resp.status == 429:
                                            wait_s = extract_retry_after(h_resp, h_raw, 10.0)
                                            if not await absorb_penalty(wait_s, "GAME HEARTBEAT", quest_name, q_type, current_progress, target_time, quests_done, total_quests):
                                                return
                                            continue
                                        elif h_resp.status == 401:
                                            return await _safe_edit(build_hyper_panel("HALTED // TOKEN UNAUTHORIZED (401)", quest_name, q_type, current_progress, target_time, quests_done, total_quests))
                                        elif h_resp.status in (400, 403, 404):
                                            break
                                        else:
                                            err_streak += 1
                                            if err_streak >= 5:
                                                break
                                except (aiohttp.ClientError, asyncio.TimeoutError):
                                    err_streak += 1
                                    if err_streak >= 5:
                                        break

                                await _safe_edit(build_hyper_panel("SYNCING GATEWAY HEARTBEATS...", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                                if current_progress >= target_time:
                                    quest_completed = True
                                    break

                                await asyncio.sleep(60.0)

                            # Cleanly close game session & drain terminal heartbeat
                            try:
                                sess = self.ensure_raw_session()
                                async with sess.post(
                                    heartbeat_url,
                                    json={"application_id": app_id, "terminal": True},
                                    headers=desktop_headers,
                                    timeout=aiohttp.ClientTimeout(total=5.0),
                                ) as _term_resp:
                                    await _term_resp.read()
                            except Exception:
                                pass
                            active_game_hb_url = None
                            active_game_app_id = None
                            self.custom_stream_active = False
                            try:
                                await self.change_presence(activity=None, status=discord.Status.online)
                                self._last_presence_type = None
                            except Exception:
                                pass

                        if quest_completed:
                            quests_done += 1
                            await _safe_edit(build_hyper_panel("QUEST NEUTRALIZED. REWARD UNLOCKED.", quest_name, q_type, target_time, target_time, quests_done, total_quests))
                        else:
                            quests_skipped += 1
                            await _safe_edit(build_hyper_panel("QUEST STALLED/REJECTED. SKIPPING.", quest_name, q_type, current_progress, target_time, quests_done, total_quests))

                        if quests_done + quests_skipped < total_quests:
                            if not await absorb_penalty(random.uniform(15.0, 25.0), "NEXT QUEST", "STANDBY", "NONE", target_time, target_time, quests_done, total_quests):
                                return
                        else:
                            await asyncio.sleep(2.0)

                    final_msg = (
                        f"ALL QUESTS DONE ({quests_done} WON, {quests_skipped} SKIPPED)."
                        if quests_skipped
                        else "ALL AVAILABLE QUESTS COMPLETED."
                    )
                    await _safe_edit(build_hyper_panel(final_msg, "STANDBY", "NONE", 1, 1, quests_done, total_quests))

                except asyncio.CancelledError:
                    await _safe_edit(build_hyper_panel("TERMINATED BY USER.", "OFFLINE", "NONE", 0, 1))
                    return
                except Exception as e:
                    await _safe_edit(build_hyper_panel(f"CRITICAL ERROR: {str(e)[:40]}", target_val=1))
                    print(f"⚠️ [{self.user.name}] Quest Engine Crash: {e}", flush=True)
                finally:
                    # Guaranteed cleanup on cancel/crash: sends terminal heartbeat & unlocks presence
                    if active_game_hb_url and active_game_app_id and desktop_headers:
                        try:
                            sess = self.ensure_raw_session()
                            async with sess.post(
                                active_game_hb_url,
                                json={"application_id": active_game_app_id, "terminal": True},
                                headers=desktop_headers,
                                timeout=aiohttp.ClientTimeout(total=3.0),
                            ) as _cleanup_r:
                                await _cleanup_r.read()
                        except Exception:
                            pass
                    if getattr(self, "custom_stream_active", False):
                        self.custom_stream_active = False
                        try:
                            await self.change_presence(activity=None, status=discord.Status.online)
                            self._last_presence_type = None
                        except Exception:
                            pass

                    # Prune finished task from global registry
                    _q_reg = globals().get("quest_tasks")
                    cur_t = asyncio.current_task()
                    if isinstance(_q_reg, dict) and message.channel.id in _q_reg:
                        if isinstance(_q_reg[message.channel.id], list) and cur_t in _q_reg[message.channel.id]:
                            _q_reg[message.channel.id].remove(cur_t)
                        if not _q_reg[message.channel.id]:
                            _q_reg.pop(message.channel.id, None)

            _q_tasks = globals().setdefault("quest_tasks", {})
            task = asyncio.create_task(execute_quest_routine(), name=quest_task_name)
            _q_tasks.setdefault(message.channel.id, []).append(task)

        elif command == "unquest" or command == "stopquest":
            # Usage: ^unquest (stops all bots) OR ^unquest @bot (stops only mentioned bot)
            if message.mentions and self.user not in message.mentions:
                return

            killed_count = 0
            my_quest_name = f"quest_{self.user.id}"

            # Each bot cleanly cancels ONLY its own quest task (prevents ^unquest @bot from killing other bots)
            for task in asyncio.all_tasks():
                t_name = str(task.get_name())
                if t_name == my_quest_name or t_name.startswith(f"{my_quest_name}_"):
                    if not task.done():
                        task.cancel()
                        killed_count += 1

            # Release presence lock if this bot was stuck mid-game
            if getattr(self, "custom_stream_active", False):
                self.custom_stream_active = False
                try:
                    await self.change_presence(activity=None, status=discord.Status.online)
                    self._last_presence_type = None
                except Exception:
                    pass

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.25)

            if killed_count > 0:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated Quest Engine ({killed_count} active runner stopped)."
                )
            elif message.mentions or (not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]):
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active Quest loops to terminate."
                )

        elif command == "purge":
            # Usage: ^purge @bot <amount>
            if not message.mentions or self.user not in message.mentions:
                return

            if len(parts) < 3:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `{PREFIX}purge @bot <amount>`")

            try:
                amount = max(1, min(int(parts[-1]), 200))
            except ValueError:
                return

            try:
                await message.delete()
            except Exception:
                pass

            async def _purge_runner():
                deleted = 0
                try:
                    async for msg in message.channel.history(limit=200):
                        if globals().get("SWARM_LOCKED") or self.is_closed() or deleted >= amount:
                            break
                        if msg.author.id == self.user.id:
                            try:
                                await msg.delete()
                                deleted += 1
                                await asyncio.sleep(0.4)
                            except Exception:
                                pass
                except asyncio.CancelledError:
                    return
                except Exception:
                    pass

            asyncio.create_task(_purge_runner(), name=f"purge_{self.user.id}_{message.id}")

        elif command == "say":
            # Usage: ^say @bot <text>
            if not message.mentions or self.user not in message.mentions:
                return

            raw_text = message.content[len(PREFIX) + len(parts[0]):].strip()
            for _m in message.mentions:
                raw_text = raw_text.replace(f"<@{_m.id}>", "").replace(f"<@!{_m.id}>", "")
            text_to_say = raw_text.strip()

            if not text_to_say:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `{PREFIX}say @bot <text>`")

            try:
                await message.delete()
            except Exception:
                pass

            try:
                await message.channel.send(
                    text_to_say[:2000],
                    allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
                )
            except Exception:
                pass

        elif command == "recon":
            # Usage: ^recon @user  OR  ^recon <user_id>
            # Atomic 1-bot execution per message (stops 19 bots from dropping 19 identical trace panels)
            _recon_seen = globals().setdefault("_RECON_MSG_SEEN", set())
            if message.id in _recon_seen:
                return
            _recon_seen.add(message.id)
            if len(_recon_seen) > 300:
                _recon_seen.clear()

            target = None
            if message.mentions:
                target = message.mentions[0]
            elif len(parts) >= 2 and parts[1].isdigit():
                uid = int(parts[1])
                target = self.get_user(uid)
                if target is None:
                    try:
                        target = await self.fetch_user(uid)
                    except Exception:
                        target = None

            if target is None:
                try:
                    await message.channel.send(f"❌ Usage: `{PREFIX}recon @user` or `{PREFIX}recon <user_id>`")
                except Exception:
                    pass
                return

            try:
                panel_msg = await message.channel.send("`[!] FORB1D🔥 // INITIATING TRACE ROUTE...`")
            except Exception:
                return

            # Extract account creation date
            creation_date = target.created_at.strftime("%Y-%m-%d")

            # Cross-guild Member resolution (works even when ^recon is run inside a Group Chat or DM!)
            member_obj = target if isinstance(target, discord.Member) else None
            if member_obj is None:
                for g in list(self.guilds):
                    m = g.get_member(target.id)
                    if m is not None:
                        member_obj = m
                        if str(m.status) != "offline":
                            break

            if member_obj is not None:
                devices = []
                if str(member_obj.mobile_status) != "offline":
                    devices.append("📱 MOBILE")
                if str(member_obj.desktop_status) != "offline":
                    devices.append("💻 DESKTOP")
                if str(member_obj.web_status) != "offline":
                    devices.append("🌐 BROWSER")
                client_type = " + ".join(devices) if devices else "⚫ OFFLINE/GHOST"
                status_str = str(member_obj.status).upper()
            else:
                client_type = "⚠️ OUT OF NETWORK"
                status_str = "UNKNOWN"

            recon_lines = [
                "```yaml",
                "👁️ FORB1D // TARGET RECON 👁️",
                "=============================",
                f"TgT    : {target.name}",
                f"ID     : {target.id}",
                f"Born   : {creation_date}",
                f"Status : {status_str}",
                f"Node   : {client_type}",
                "=============================",
                "[!] TRACE ROUTE COMPLETED",
                "```",
            ]
            final_panel = "\n".join(recon_lines)

            await asyncio.sleep(1.5)
            try:
                await panel_msg.edit(content=final_panel)
            except Exception:
                pass

        elif command == "rgbstream":
            # Usage: ^rgbstream [text] [delay]  OR  ^rgbstream @bot [text] [delay]
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            _rgb_seen = globals().setdefault("_RGB_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _rgb_seen:
                    return
                _rgb_seen.add(message.id)
                if len(_rgb_seen) > 300:
                    _rgb_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip ONLY mentioned swarm bots so clean positional args remain (handles multiple spaces cleanly)
            bot_mention_tokens = {f"<@{b.id}>" for b in mentioned_bots} | {f"<@!{b.id}>" for b in mentioned_bots}
            clean_tokens = [tok for tok in parts[1:] if tok not in bot_mention_tokens]

            base_text = "FORB1D🔥 OPS"
            delay = 6.0

            if clean_tokens:
                try:
                    parsed_delay = float(clean_tokens[-1])
                    if math.isnan(parsed_delay) or math.isinf(parsed_delay):
                        raise ValueError
                    # Hard-clamped to [5.0s, 300.0s] so Discord never gateway-kicks or stalls the node
                    delay = min(max(parsed_delay, 5.0), 300.0)
                    if len(clean_tokens) > 1:
                        base_text = " ".join(clean_tokens[:-1]).strip() or "FORB1D🔥 OPS"
                except ValueError:
                    base_text = " ".join(clean_tokens).strip() or "FORB1D🔥 OPS"

            # Enforce Discord's 128-character Activity.name ceiling (leaving room for framing emojis)
            base_text = base_text[:120].strip()

            # 1. Kill any existing RGB task first so loops NEVER stack
            self.stop_rgb_task()

            # 2. Lock out default immortal presence loop & mark presence state accurately
            self.custom_stream_active = True
            self.rgb_stream_active = True
            self._last_presence_type = "custom"

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]

            async def rgb_stream_loop():
                frames = ("❤️", "🧡", "💛", "💚", "💙", "💜", "🖤")
                index = my_idx % len(frames)
                # Stagger initial gateway Op 3 send so all 19 bots don't update presence on the same ms
                init_stagger = (my_idx % 12) * 0.35 + random.uniform(0.05, 0.2)
                try:
                    if not mentioned_bots and init_stagger > 0:
                        await asyncio.sleep(init_stagger)

                    while (
                        not self.is_closed()
                        and getattr(self, "rgb_stream_active", False)
                        and not globals().get("SWARM_LOCKED")
                    ):
                        try:
                            current_frame = f"{frames[index]} {base_text} {frames[index]}"[:128]
                            stream_activity = discord.Activity(
                                type=discord.ActivityType.streaming,
                                name=current_frame,
                                url="https://www.twitch.tv/forb1d",
                            )
                            await self.change_presence(
                                status=discord.Status.online,
                                activity=stream_activity,
                            )
                            index = (index + 1) % len(frames)
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            pass
                        await asyncio.sleep(delay)
                except asyncio.CancelledError:
                    return

            self._rgb_task = asyncio.create_task(rgb_stream_loop(), name=f"rgbstream_{self.user.id}")

            node_label = self.user.name if mentioned_bots else f"ALL ({len(ACTIVE_SWARM) or 1} NODES)"
            panel = (
                f"```yaml\n"
                f"🌈 FORB1D // RGB STREAM PROTOCOL 🌈\n"
                f"=================================\n"
                f"[+] Node     : {node_label}\n"
                f"[+] Payload  : {base_text}\n"
                f"[+] Delay    : {delay}s\n"
                f"[+] Mode     : CYCLING RGB FRAMES\n"
                f"[!] Status   : STREAM INJECTED\n"
                f"=================================\n"
                f"```"
            )
            if mentioned_bots:
                try:
                    await message.channel.send(panel)
                except Exception:
                    pass
            else:
                await safe_send_once(panel)

        elif command in ("unrgbstream", "stoprgb"):
            # Usage: ^unrgbstream (all bots)  OR  ^unrgbstream @bot (precision stop)
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            _rgb_seen = globals().setdefault("_RGB_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _rgb_seen:
                    return
                _rgb_seen.add(message.id)
                if len(_rgb_seen) > 300:
                    _rgb_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Cleanly kill RGB task & release BOTH presence locks so immortal_presence_loop resumes
            self.stop_rgb_task()
            self.custom_stream_active = False
            self._last_presence_type = None

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if not mentioned_bots:
                await asyncio.sleep((my_idx % 12) * 0.35 + random.uniform(0.05, 0.2))

            if globals().get("SWARM_LOCKED"):
                return

            try:
                await self.change_presence(status=discord.Status.online, activity=None)
            except Exception:
                pass

            node_label = self.user.name if mentioned_bots else f"ALL ({len(ACTIVE_SWARM) or 1} NODES)"
            panel = (
                f"```yaml\n"
                f"🛑 FORB1D // RGB STREAM TERMINATED 🛑\n"
                f"=================================\n"
                f"[+] Node     : {node_label}\n"
                f"[+] Action   : KILLED RGB TASK\n"
                f"[!] Status   : DEFAULT LOOP RESUMED\n"
                f"=================================\n"
                f"```"
            )
            if mentioned_bots:
                try:
                    await message.channel.send(panel)
                except Exception:
                    pass
            else:
                await safe_send_once(panel)

        elif command == "loud":
            # Usage: ^loud @user  |  ^loud <channel_id or #channel>  |  ^loud @bot @user
            if not hasattr(self, "_voice_lock"):
                self._voice_lock = asyncio.Lock()

            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _loud_seen = globals().setdefault("_LOUD_MSG_SEEN", set())
            _loud_found = globals().setdefault("_LOUD_FOUND_MSGS", set())
            _loud_drops = globals().setdefault("_LOUD_DROP_CLOCKS", {})

            async def safe_send_once(text_content):
                if message.id in _loud_seen:
                    return
                _loud_seen.add(message.id)
                if len(_loud_seen) > 300:
                    _loud_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip ONLY mentioned swarm bots so target @user / channel_id stays intact
            bot_tokens = {f"<@{b.id}>" for b in mentioned_bots} | {f"<@!{b.id}>" for b in mentioned_bots}
            clean_args = [tok for tok in parts[1:] if tok not in bot_tokens]
            target_users = [t for t in message.mentions if t not in mentioned_bots]

            if not clean_args and not target_users:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}loud @user` | `{PREFIX}loud <channel_id>` | `{PREFIX}loud @bot @user`"
                )

            if not os.path.isfile("loud.mp3"):
                return await safe_send_once(
                    "❌ **FORB1D // MISSING ASSET** — `loud.mp3` was not found in the bot directory."
                )

            # 1. RESOLVE TARGET VOICE CHANNEL (supports @user, raw ID, <#channel>, or Group Chat)
            voice_channel = None
            target_display = "UNKNOWN"
            first_arg = clean_args[0] if clean_args else ""

            chan_id_str = None
            if first_arg.startswith("<#") and first_arg.endswith(">") and first_arg[2:-1].isdigit():
                chan_id_str = first_arg[2:-1]
            elif first_arg.isdigit() and len(first_arg) >= 17:
                chan_id_str = first_arg

            if chan_id_str:
                ch_obj = self.get_channel(int(chan_id_str))
                if isinstance(ch_obj, (discord.VoiceChannel, discord.StageChannel, discord.GroupChannel)):
                    voice_channel = ch_obj
                    target_display = f"<#{chan_id_str}> (Direct Lock)"
            elif target_users:
                target_user = target_users[0]
                target_display = f"<@{target_user.id}>"
                for guild in list(self.guilds):
                    member = guild.get_member(target_user.id)
                    if member and member.voice and member.voice.channel:
                        voice_channel = member.voice.channel
                        break
                if not voice_channel and isinstance(message.channel, discord.GroupChannel):
                    if target_user in getattr(message.channel, "recipients", []):
                        voice_channel = message.channel

            if not voice_channel:
                if mentioned_bots:
                    return await message.channel.send(
                        f"⚠️ **FORB1D // TARGET LOCK FAILED** (**{self.user.name}**)\n"
                        f"💀 Cannot locate valid Voice Channel."
                    )
                if is_leader:
                    await asyncio.sleep(0.5)
                    if message.id not in _loud_found:
                        await safe_send_once(
                            "⚠️ **FORB1D // TARGET LOCK FAILED**\n"
                            "💀 No swarm node could locate a valid Voice Channel."
                        )
                return

            _loud_found.add(message.id)
            if len(_loud_found) > 300:
                _loud_found.clear()

            # 2. SHARED MONOTONIC DROP CLOCK (exact process-wide sync, immune to container clock skew)
            if message.id not in _loud_drops:
                if len(_loud_drops) > 100:
                    _loud_drops.clear()
                _loud_drops[message.id] = time.monotonic() + 8.0
            drop_mono = _loud_drops[message.id]

            # 3. CANCEL ANY PREVIOUS ^loud OR ^song LOOP ON THIS BOT (prevents overlapping FFmpeg/VC races)
            self.song_active = False
            self.loud_active = False
            self.cam_active = False
            self._cam_epoch = getattr(self, "_cam_epoch", 0) + 1
            my_epoch = getattr(self, "_loud_epoch", 0) + 1
            self._loud_epoch = my_epoch

            loud_task_name = f"loud_{self.user.id}"
            song_task_name = f"song_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() in (loud_task_name, song_task_name, f"cam_{self.user.id}") and not existing_task.done():
                    existing_task.cancel()

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = self.user.id % 20

            LOUD_FILTER = (
                "-vn -af "
                "equalizer=f=80:width_type=o:width=2:g=6,"
                "equalizer=f=3000:width_type=o:width=2:g=8,"
                "acompressor=threshold=-24dB:ratio=8:attack=2:release=30:makeup=16,"
                "alimiter=limit=0.98:attack=2:release=20:level=disabled,"
                "aresample=48000"
            )
            ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()

            def _make_loud_src():
                return discord.FFmpegOpusAudio(
                    "loud.mp3",
                    executable=ffmpeg_bin,
                    bitrate=320,
                    before_options="-hide_banner -loglevel error -stream_loop -1",
                    options=LOUD_FILTER,
                )

            # 4. NON-BLOCKING, CANCELLABLE BACKGROUND VOICE RUNNER
            async def _loud_runner():
                vc = None
                preloaded_source = None

                try:
                    async with self._voice_lock:
                        if globals().get("SWARM_LOCKED") or getattr(self, "_loud_epoch", 0) != my_epoch:
                            return

                        # Reuse existing VC if already connected to target; force-disconnect all others
                        for existing_vc in list(self.voice_clients):
                            if existing_vc.channel == voice_channel and existing_vc.is_connected():
                                vc = existing_vc
                                if vc.is_playing():
                                    vc.stop()
                            else:
                                try:
                                    if existing_vc.is_playing():
                                        existing_vc.stop()
                                    await existing_vc.disconnect(force=True)
                                except Exception:
                                    pass

                        if not vc:
                            # Clear ghost server-side voice state so VOICE_SERVER_UPDATE always fires
                            if not isinstance(voice_channel, discord.GroupChannel):
                                try:
                                    await voice_channel.guild.change_voice_state(channel=None)
                                except Exception:
                                    pass

                            # Deterministic stagger across 0.15s–3.0s so handshakes never collide
                            if not mentioned_bots:
                                await asyncio.sleep((my_idx % 20) * 0.15 + random.uniform(0.02, 0.12))

                            for attempt in range(2):
                                if globals().get("SWARM_LOCKED") or getattr(self, "_loud_epoch", 0) != my_epoch:
                                    return
                                try:
                                    if isinstance(voice_channel, discord.GroupChannel):
                                        vc = await voice_channel.connect(timeout=15.0, reconnect=False)
                                    else:
                                        vc = await voice_channel.connect(
                                            self_mute=False,
                                            self_deaf=True,
                                            timeout=15.0,
                                            reconnect=False,
                                        )
                                    if vc and vc.is_connected():
                                        break
                                    vc = None
                                except asyncio.CancelledError:
                                    raise
                                except Exception:
                                    vc = None
                                    if not isinstance(voice_channel, discord.GroupChannel):
                                        try:
                                            await voice_channel.guild.change_voice_state(channel=None)
                                        except Exception:
                                            pass
                                    if attempt == 0:
                                        await asyncio.sleep(random.uniform(1.2, 2.2))

                    if not vc or not vc.is_connected() or globals().get("SWARM_LOCKED") or getattr(self, "_loud_epoch", 0) != my_epoch:
                        return

                    self.loud_active = True

                    # Single clean confirmation for swarm-wide assault; per-node when @bot targeted
                    if mentioned_bots:
                        try:
                            await message.channel.send(
                                f"⚡ **FORB1D // ASSAULT ENGAGED**\n"
                                f"🔊 Target: {target_display}\n"
                                f"🩸 `MAX-GAIN OVERDRIVE`\n"
                                f"💀 Node: **{self.user.name}**"
                            )
                        except Exception:
                            pass
                    else:
                        await safe_send_once(
                            f"⚡ **FORB1D // ASSAULT ENGAGED**\n"
                            f"🔊 Target: {target_display}\n"
                            f"🩸 `MAX-GAIN OVERDRIVE` (Synced Drop)\n"
                            f"💀 Nodes: `ALL ACTIVE ({len(ACTIVE_SWARM) or 1})`"
                        )

                    # Pre-warm FFmpeg in worker thread ~1.0s before exact drop (zero event-loop blocking)
                    prewarm_wait = (drop_mono - 1.0) - time.monotonic()
                    if prewarm_wait > 0:
                        await asyncio.sleep(prewarm_wait)

                    if (
                        globals().get("SWARM_LOCKED")
                        or not getattr(self, "loud_active", False)
                        or getattr(self, "_loud_epoch", 0) != my_epoch
                    ):
                        return

                    preloaded_source = await asyncio.to_thread(_make_loud_src)

                    # Exact single-sleep sync drop (zero CPU spin)
                    rem_drop = drop_mono - time.monotonic()
                    if rem_drop > 0:
                        await asyncio.sleep(rem_drop)

                    if (
                        globals().get("SWARM_LOCKED")
                        or not getattr(self, "loud_active", False)
                        or getattr(self, "_loud_epoch", 0) != my_epoch
                        or not vc
                        or not vc.is_connected()
                    ):
                        return

                    if vc.is_playing():
                        vc.stop()
                    vc.play(preloaded_source)
                    preloaded_source = None  # Ownership transferred to VoiceClient

                    # Resilient playback & reconnect watchdog with safe failure ceiling
                    fail_streak = 0
                    while (
                        not self.is_closed()
                        and not globals().get("SWARM_LOCKED")
                        and getattr(self, "loud_active", False)
                        and getattr(self, "_loud_epoch", 0) == my_epoch
                    ):
                        if not vc or not vc.is_connected():
                            try:
                                if not isinstance(voice_channel, discord.GroupChannel):
                                    try:
                                        await voice_channel.guild.change_voice_state(channel=None)
                                    except Exception:
                                        pass
                                if isinstance(voice_channel, discord.GroupChannel):
                                    vc = await voice_channel.connect(timeout=15.0, reconnect=False)
                                else:
                                    vc = await voice_channel.connect(
                                        self_mute=False,
                                        self_deaf=True,
                                        timeout=15.0,
                                        reconnect=False,
                                    )
                                fail_streak = 0
                                await asyncio.sleep(1.0)
                            except asyncio.CancelledError:
                                raise
                            except Exception:
                                fail_streak += 1
                                if fail_streak >= 6:
                                    return
                                await asyncio.sleep(min(3.0 * fail_streak, 15.0))
                                continue

                        if not vc.is_playing():
                            try:
                                nxt = await asyncio.to_thread(_make_loud_src)
                                if (
                                    globals().get("SWARM_LOCKED")
                                    or not getattr(self, "loud_active", False)
                                    or getattr(self, "_loud_epoch", 0) != my_epoch
                                    or not vc.is_connected()
                                ):
                                    nxt.cleanup()
                                    return
                                vc.play(nxt)
                                fail_streak = 0
                            except asyncio.CancelledError:
                                raise
                            except Exception:
                                fail_streak += 1
                                if fail_streak >= 5:
                                    return
                                await asyncio.sleep(2.0)
                                continue

                        await asyncio.sleep(1.0)

                except asyncio.CancelledError:
                    return
                except Exception as e:
                    print(f"⚠️ [{self.user.name}] Loud Runner Error: {e}", flush=True)
                finally:
                    # Guaranteed FFmpeg subprocess cleanup if aborted before vc.play()
                    if preloaded_source is not None:
                        try:
                            preloaded_source.cleanup()
                        except Exception:
                            pass

            asyncio.create_task(_loud_runner(), name=loud_task_name)

        elif command == "unloud":
            # Usage: ^unloud (all bots)  OR  ^unloud @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            self.loud_active = False
            self.song_active = False
            self._loud_epoch = getattr(self, "_loud_epoch", 0) + 1

            # If global ^unloud, also disarm any pending ^song sync drop
            if not message.mentions:
                _sync = globals().get("_FORB1D_SYNC")
                if isinstance(_sync, dict) and _sync.get("active"):
                    _sync["active"] = False
                    _sync["epoch"] = _sync.get("epoch", 0) + 1
                    _ev = _sync.get("play_event")
                    if _ev is not None:
                        _ev.set()

            # Cancel active/pre-warming loud or song tasks FIRST (prevents reconnect & zombie FFmpeg)
            stopped_task = False
            my_voice_tasks = {f"loud_{self.user.id}", f"song_{self.user.id}"}
            for _task in asyncio.all_tasks():
                if _task.get_name() in my_voice_tasks and not _task.done():
                    _task.cancel()
                    stopped_task = True

            # Force-disconnect ALL voice clients (including half-connected/zombie VCs)
            disconnected = False
            for vc in list(self.voice_clients):
                try:
                    if vc.is_playing():
                        vc.stop()
                    await vc.disconnect(force=True)
                    disconnected = True
                except Exception:
                    try:
                        if getattr(vc, "guild", None) is not None:
                            await vc.guild.change_voice_state(channel=None)
                            disconnected = True
                    except Exception:
                        pass

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.25 + random.uniform(0.05, 0.15))

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            try:
                if disconnected or stopped_task:
                    status_line = "VOICE SOCKET SEVERED" if disconnected else "ASSAULT ABORTED"
                    await message.channel.send(
                        f"🛑 **FORB1D // ASSAULT TERMINATED**\n"
                        f"💤 `{status_line}`\n"
                        f"💀 Node: **{self.user.name}**"
                    )
                elif message.mentions or is_leader:
                    await message.channel.send(
                        f"⚠️ **{self.user.name}** is not currently connected to any Voice Channels."
                    )
            except Exception:
                pass
        

        elif command == "gccreate":
            # Usage: ^gccreate @bot @user1 @user2 <amount>  OR  ^gccreate @user1 @user2 <amount>
            channel_id = message.channel.id
            _gcc_seen = globals().setdefault("_GCCREATE_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _gcc_seen:
                    return
                _gcc_seen.add(message.id)
                if len(_gcc_seen) > 300:
                    _gcc_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 3 or not message.mentions:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}gccreate @bot @user1 @user2 <amount>` or `{PREFIX}gccreate @user1 @user2 <amount>`"
                )

            try:
                mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]

                # Deduplicate victim targets while preserving mention order
                seen_ids = set()
                target_users = []
                for t in message.mentions:
                    if t not in mentioned_bots and t.id not in seen_ids:
                        seen_ids.add(t.id)
                        target_users.append(t)

                if mentioned_bots:
                    if self.user not in mentioned_bots:
                        return
                else:
                    # Atomic 1-bot ownership when no @bot is specified (works even if Bot #0 isn't in this channel)
                    if message.id in _gcc_seen:
                        return
                    _gcc_seen.add(message.id)
                    if len(_gcc_seen) > 300:
                        _gcc_seen.clear()

                try:
                    amount = int(parts[-1])
                    if amount <= 0 or amount > 500:
                        raise ValueError
                except ValueError:
                    return await safe_send_once(
                        "❌ Error: The last argument must be a whole number between `1` and `500`!"
                    )

                recipient_ids = [str(u.id) for u in target_users]
                target_names = ", ".join(u.name for u in target_users)

                if len(recipient_ids) < 2:
                    return await safe_send_once(
                        "❌ API Error: You MUST mention at least **two** unique target users to forge a GC."
                    )

                # Discord caps Group DMs at 10 total members (bot + max 9 recipients)
                if len(recipient_ids) > 9:
                    return await safe_send_once(
                        "❌ API Error: Discord allows a maximum of **9** target recipients per Group Chat."
                    )

                # Account-wide dedup: Discord's GC-creation bucket is per-token, so block 2 concurrent loops on the same bot
                uid_suffix = f"_{self.user.id}"
                for existing_task in asyncio.all_tasks():
                    t_name = existing_task.get_name()
                    if t_name.startswith("gccreate_") and t_name.endswith(uid_suffix) and not existing_task.done():
                        return await message.channel.send(
                            f"⚠️ **{self.user.name}** GC Forge is already running!"
                        )

                # Light stagger if multiple @bots were targeted in one command
                if len(mentioned_bots) > 1:
                    try:
                        b_idx = mentioned_bots.index(self.user)
                    except ValueError:
                        b_idx = _bot_slot(self.user.id)[0]
                    await asyncio.sleep(b_idx * 0.35)

                if globals().get("SWARM_LOCKED"):
                    return

                # Safe JSON helpers using global orjson with stdlib json fallback
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                # Authentic client headers built once outside the loop
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                try:
                    panel_msg = await message.channel.send(
                        f"`[!] FORB1D🔥 // NODE {self.user.name} VERIFYING TARGETS...`"
                    )
                except Exception:
                    return

                async def _safe_edit(text):
                    try:
                        await panel_msg.edit(content=text)
                    except Exception:
                        pass

                req_timeout = aiohttp.ClientTimeout(total=12.0)

                # 1. Verify every target is on this bot's friends list (with timeout + 429 retry + full drain)
                friends_url = "https://discord.com/api/v9/users/@me/relationships"
                verified = False
                for _attempt in range(2):
                    if globals().get("SWARM_LOCKED"):
                        return await _safe_edit("`[!] FORB1D🔥 // HALTED (SWARM LOCKED).`")
                    try:
                        sess = self.ensure_raw_session()
                        async with sess.get(friends_url, headers=ultra_headers, timeout=req_timeout) as friends_resp:
                            friends_raw = await friends_resp.read()
                            f_status = friends_resp.status

                        if f_status == 200:
                            friends_data = _j_loads(friends_raw)
                            if not isinstance(friends_data, list):
                                return await _safe_edit(
                                    f"⚠️ **{self.user.name}** Unexpected friends payload. Aborted."
                                )
                            friend_ids = {
                                str(f.get("id"))
                                for f in friends_data
                                if isinstance(f, dict) and f.get("type") == 1
                            }
                            missing = [f"<@{t.id}>" for t in target_users if str(t.id) not in friend_ids]
                            if missing:
                                return await _safe_edit(
                                    f"❌ **{self.user.name}** Error: {', '.join(missing)} not on this bot's friends list!"
                                )
                            verified = True
                            break
                        elif f_status == 429 and _attempt == 0:
                            wait_f = 2.0
                            try:
                                r_data = _j_loads(friends_raw)
                                if isinstance(r_data, dict) and r_data.get("retry_after") is not None:
                                    wait_f = max(0.5, min(float(r_data["retry_after"]), 15.0))
                            except Exception:
                                pass
                            await asyncio.sleep(wait_f + 0.2)
                            continue
                        elif f_status == 401:
                            return await _safe_edit(f"❌ **{self.user.name}** Halted: Token unauthorized (401).")
                        else:
                            return await _safe_edit(
                                f"⚠️ **{self.user.name}** Friend verification failed (HTTP `{f_status}`). Aborted for safety."
                            )
                    except (aiohttp.ClientError, asyncio.TimeoutError) as net_e:
                        if _attempt == 0:
                            await asyncio.sleep(1.5)
                            continue
                        return await _safe_edit(
                            f"⚠️ **{self.user.name}** Friend check timed out: `{str(net_e)[:45]}`"
                        )

                if not verified:
                    return

                _gcnc_reg = globals().setdefault("gcnc_tasks", {})
                if channel_id not in _gcnc_reg or not isinstance(_gcnc_reg[channel_id], list):
                    _gcnc_reg[channel_id] = []

                task_name = f"gccreate_{channel_id}_{self.user.id}"

                # 2. Hardened GC creation loop (timeouts, exact 429 countdown, socket drain, instant 4xx/captcha halt, clean pruning)
                async def create_gc_loop():
                    target_url = "https://discord.com/api/v9/users/@me/channels"
                    payload = _j_dumps({"recipients": recipient_ids})
                    ping_payload = _j_dumps({"content": "⚡ **FORB1D // GC FORGED**"})
                    ping_timeout = aiohttp.ClientTimeout(total=8.0)

                    created_count = 0
                    rate_hits = 0
                    consecutive_errors = 0
                    unexpected_200s = 0
                    last_panel_edit = 0.0

                    def build_panel(status_text, eta_display="N/A"):
                        return (
                            f"```yaml\n"
                            f"⚡ FORB1D // MAX YIELD ENGINE ⚡\n"
                            f"=================================\n"
                            f"[+] Node     : {self.user.name}\n"
                            f"[+] Targets  : {target_names[:42]}\n"
                            f"[+] Progress : {created_count} / {amount}\n"
                            f"[x] 429 Hits : {rate_hits}\n"
                            f"[~] Cooldown : {eta_display}\n"
                            f"[!] Status   : {status_text}\n"
                            f"=================================\n"
                            f"```"
                        )

                    try:
                        await _safe_edit(build_panel("ENGAGING MAX YIELD ACCELERATION...", "0s"))
                        last_panel_edit = time.monotonic()

                        while created_count < amount:
                            if globals().get("SWARM_LOCKED") or self.is_closed():
                                await _safe_edit(build_panel("HALTED // SWARM LOCKED."))
                                return

                            try:
                                active_sess = self.ensure_raw_session()
                                async with active_sess.post(
                                    target_url,
                                    data=payload,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as resp:
                                    resp_bytes = await resp.read()
                                    status = resp.status

                                if status in (200, 201):
                                    consecutive_errors = 0
                                    try:
                                        data = _j_loads(resp_bytes)
                                    except Exception:
                                        data = None

                                    if isinstance(data, dict) and data.get("type") == 3 and data.get("id"):
                                        unexpected_200s = 0
                                        gc_id = data["id"]
                                        created_count += 1

                                        # Force UI popup ping & strictly drain body so keep-alive socket stays reusable
                                        try:
                                            msg_url = f"https://discord.com/api/v9/channels/{gc_id}/messages"
                                            async with active_sess.post(
                                                msg_url,
                                                data=ping_payload,
                                                headers=ultra_headers,
                                                timeout=ping_timeout,
                                            ) as mp:
                                                await mp.read()
                                        except Exception:
                                            pass

                                        now_m = time.monotonic()
                                        if now_m - last_panel_edit >= 2.5 or created_count == amount:
                                            await _safe_edit(build_panel("FORGING AT BURST SPEED...", "0s (BURST ACTIVE)"))
                                            last_panel_edit = now_m

                                        if created_count < amount:
                                            await asyncio.sleep(random.uniform(1.3, 1.8))
                                    else:
                                        unexpected_200s += 1
                                        if unexpected_200s >= 4:
                                            await _safe_edit(build_panel("ABORTED // NON-GC API RESPONSE"))
                                            return
                                        await asyncio.sleep(1.5)

                                elif status == 429:
                                    consecutive_errors = 0
                                    rate_hits += 1
                                    retry_after = 600.0
                                    try:
                                        rate_data = _j_loads(resp_bytes)
                                        if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                            retry_after = float(rate_data["retry_after"])
                                    except Exception:
                                        hdr = resp.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 600.0

                                    retry_after = max(0.5, retry_after)

                                    # Exact monotonic countdown (never oversleeps or skips sub-10s lockouts)
                                    unlock_at = time.monotonic() + retry_after + random.uniform(0.5, 1.2)
                                    while True:
                                        if globals().get("SWARM_LOCKED") or self.is_closed():
                                            await _safe_edit(build_panel("HALTED // SWARM LOCKED."))
                                            return
                                        rem = unlock_at - time.monotonic()
                                        if rem <= 0:
                                            break
                                        mins, secs = divmod(int(math.ceil(rem)), 60)
                                        await _safe_edit(build_panel("EVADING 429 LOCKOUT", f"{mins}m {secs:02d}s"))
                                        await asyncio.sleep(min(10.0, rem))
                                    last_panel_edit = time.monotonic()

                                elif status in (400, 401, 403, 404):
                                    # Critical token protection: NEVER loop on 4xx/captcha (prevents 10k invalid-req bans)
                                    err_label = f"HTTP {status}"
                                    try:
                                        err_data = _j_loads(resp_bytes)
                                        if isinstance(err_data, dict):
                                            if "captcha_key" in err_data:
                                                err_label = "CAPTCHA TRIGGERED (STOPPED FOR SAFETY)"
                                            elif err_data.get("message"):
                                                err_label = f"HTTP {status}: {str(err_data['message'])[:45]}"
                                    except Exception:
                                        pass
                                    await _safe_edit(build_panel(f"HALTED // {err_label}"))
                                    return

                                else:
                                    # 5xx / transient server error: exponential backoff with safety cap
                                    consecutive_errors += 1
                                    if consecutive_errors >= 6:
                                        await _safe_edit(build_panel(f"ABORTED // REPEATED SERVER ERRORS ({status})"))
                                        return
                                    wait_s = min(2.0 * (2 ** (consecutive_errors - 1)), 15.0)
                                    await _safe_edit(build_panel(f"DISCORD {status} // RETRYING", f"{int(wait_s)}s"))
                                    await asyncio.sleep(wait_s)

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                                consecutive_errors += 1
                                print(f"⚠️ [{self.user.name}] gccreate network error: {e}", flush=True)
                                if consecutive_errors >= 6:
                                    await _safe_edit(build_panel("ABORTED // CONNECTION LOST."))
                                    return
                                await asyncio.sleep(min(2.0 * consecutive_errors, 10.0))
                            except Exception as e:
                                consecutive_errors += 1
                                print(f"⚠️ [{self.user.name}] gccreate exception: {e}", flush=True)
                                if consecutive_errors >= 5:
                                    await _safe_edit(build_panel(f"ABORTED // {str(e)[:35]}"))
                                    return
                                await asyncio.sleep(2.0)

                        await _safe_edit(build_panel("TASK COMPLETE // ALL GCS CREATED.", "DONE"))

                    except asyncio.CancelledError:
                        await _safe_edit(build_panel("TERMINATED BY USER."))
                        return
                    finally:
                        # Prune ONLY this finished task from gcnc_tasks (zero registry memory leaks)
                        cur_task = asyncio.current_task()
                        ch_list = _gcnc_reg.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _gcnc_reg.pop(channel_id, None)

                task = asyncio.create_task(create_gc_loop(), name=task_name)
                _gcnc_reg[channel_id].append(task)

            except Exception as e:
                await safe_send_once(f"❌ **{self.user.name}** Command Error: `{e}`")
                
                
        elif command == "gcremoveall":
            # Usage: ^gcremoveall @target1 @target2  OR  ^gcremoveall @bot @target1 @target2
            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _gcrem_seen = globals().setdefault("_GCREMOVE_MSG_SEEN", set())
            _gcrem_matched = globals().setdefault("_GCREMOVE_MATCHED", set())

            async def safe_send_once(text_content):
                if message.id in _gcrem_seen:
                    return
                _gcrem_seen.add(message.id)
                if len(_gcrem_seen) > 300:
                    _gcrem_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if not message.mentions:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}gcremoveall @target1 @target2` or `{PREFIX}gcremoveall @bot @target1 @target2`"
                )

            # 1. SMART SEPARATION: Filter Swarm Bots from deduplicated Victim Targets
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            seen_uids = set()
            target_users = []
            for t in message.mentions:
                if t not in mentioned_bots and t.id not in seen_uids:
                    seen_uids.add(t.id)
                    target_users.append(t)

            if not target_users:
                return await safe_send_once("❌ Error: No valid targets identified to remove.")

            target_ids = [u.id for u in target_users]
            target_id_set = set(target_ids)
            target_names = ", ".join(u.name for u in target_users)

            # Prevent duplicate concurrent purge scans on the same bot
            task_name = f"gcremoveall_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == task_name and not existing_task.done():
                    return await message.channel.send(
                        f"⚠️ **{self.user.name}** GC Purge Protocol is already running!"
                    )

            # 2. PRE-SCAN SNAPSHOT: Only launch panels on bots that actually own matching GCs
            all_gcs = [ch for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel)]
            owned_matching_gcs = [
                ch for ch in all_gcs
                if getattr(ch, "owner_id", None) == self.user.id
                and any(r.id in target_id_set for r in getattr(ch, "recipients", []))
            ]

            if not owned_matching_gcs:
                if mentioned_bots:
                    return await message.channel.send(
                        f"⚠️ **{self.user.name}** owns `0` GCs containing `{target_names}` (scanned `{len(all_gcs)}` GCs)."
                    )
                if is_leader:
                    await asyncio.sleep(0.6)
                    if message.id not in _gcrem_matched:
                        await safe_send_once(
                            f"⚠️ **FORB1D🔥** No active swarm node owns any GC containing `{target_names}`."
                        )
                return

            _gcrem_matched.add(message.id)
            if len(_gcrem_matched) > 300:
                _gcrem_matched.clear()

            # Light stagger when multiple owning bots boot panels simultaneously
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if not mentioned_bots:
                await asyncio.sleep((my_idx % 8) * 0.25)

            try:
                panel_msg = await message.channel.send(
                    f"`[!] FORB1D🔥 // NODE {self.user.name} INITIALIZING PURGE ({len(owned_matching_gcs)} OWNED GCs)...`"
                )
            except Exception:
                return

            def _j_loads(raw_bytes):
                return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

            async def _safe_edit(text):
                try:
                    await panel_msg.edit(content=text)
                except Exception:
                    pass

            # Authentic client headers built once outside the loop
            ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
            ultra_headers["Authorization"] = str(self.http.token)
            _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
            if _super_props and "X-Super-Properties" not in ultra_headers:
                ultra_headers["X-Super-Properties"] = _super_props

            _gcnc_reg = globals().setdefault("gcnc_tasks", {})
            if channel_id not in _gcnc_reg or not isinstance(_gcnc_reg[channel_id], list):
                _gcnc_reg[channel_id] = []

            async def purge_users_loop():
                req_timeout = aiohttp.ClientTimeout(total=10.0)
                total_owned = len(owned_matching_gcs)
                removed_total = 0
                skipped_total = 0
                scanned_total = 0
                last_edit_time = time.monotonic()

                def build_purge_panel(status_text):
                    lines = [
                        "```yaml",
                        "🛑 FORB1D // GC PURGE PROTOCOL 🛑",
                        "=================================",
                        f"[+] Node     : {self.user.name}",
                        f"[+] Targets  : {target_names[:42]}",
                        f"[+] Progress : {scanned_total} / {total_owned} Owned GCs",
                        f"[💀] Removed : {removed_total} Times",
                    ]
                    if skipped_total:
                        lines.append(f"[~] Skipped  : {skipped_total}")
                    lines.append(f"[!] Status   : {status_text}")
                    lines.append("=================================")
                    lines.append("```")
                    return "\n".join(lines)

                try:
                    await _safe_edit(build_purge_panel("PURGING TARGETS..."))

                    for gc_ch in owned_matching_gcs:
                        if globals().get("SWARM_LOCKED"):
                            await _safe_edit(build_purge_panel("HALTED // SWARM LOCKED."))
                            return

                        scanned_total += 1
                        rec_ids = {r.id for r in getattr(gc_ch, "recipients", [])}

                        for uid in target_ids:
                            if uid not in rec_ids:
                                continue

                            remove_url = f"https://discord.com/api/v9/channels/{gc_ch.id}/recipients/{uid}"
                            net_retries = 0

                            while True:
                                if globals().get("SWARM_LOCKED"):
                                    await _safe_edit(build_purge_panel("HALTED // SWARM LOCKED."))
                                    return

                                try:
                                    sess = self.ensure_raw_session()
                                    async with sess.delete(
                                        remove_url,
                                        headers=ultra_headers,
                                        timeout=req_timeout,
                                    ) as resp:
                                        # CRITICAL: Always drain body so aiohttp reuses hot TLS keep-alive sockets
                                        body_bytes = await resp.read()
                                        status = resp.status

                                    if status in (200, 204):
                                        removed_total += 1
                                        break

                                    elif status == 429:
                                        retry_after = 1.0
                                        try:
                                            rate_data = _j_loads(body_bytes)
                                            if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                                retry_after = float(rate_data["retry_after"])
                                        except Exception:
                                            hdr = resp.headers.get("Retry-After")
                                            if hdr:
                                                try:
                                                    retry_after = float(hdr)
                                                except ValueError:
                                                    retry_after = 1.0

                                        wait_s = max(0.2, retry_after) + 0.2
                                        await _safe_edit(build_purge_panel(f"PAUSING FOR RATE LIMIT ({wait_s:.1f}s)..."))
                                        await asyncio.sleep(wait_s)
                                        last_edit_time = time.monotonic()
                                        continue

                                    elif status == 401:
                                        # Token invalidated -> stop immediately
                                        await _safe_edit(build_purge_panel("HALTED // HTTP 401 UNAUTHORIZED"))
                                        return

                                    elif status in (400, 403, 404):
                                        # No longer owner, target already left, or GC deleted -> skip safely
                                        skipped_total += 1
                                        break

                                    elif status >= 500 and net_retries < 2:
                                        net_retries += 1
                                        await asyncio.sleep(1.5 * net_retries)
                                        continue

                                    else:
                                        skipped_total += 1
                                        break

                                except asyncio.CancelledError:
                                    raise
                                except (aiohttp.ClientError, asyncio.TimeoutError):
                                    net_retries += 1
                                    if net_retries <= 2:
                                        await asyncio.sleep(1.5 * net_retries)
                                        continue
                                    skipped_total += 1
                                    break
                                except Exception:
                                    skipped_total += 1
                                    break

                            await asyncio.sleep(0.4)

                        # Throttled live panel update (once every 3s via monotonic clock)
                        now_m = time.monotonic()
                        if now_m - last_edit_time >= 3.0:
                            await _safe_edit(build_purge_panel("PURGING TARGETS..."))
                            last_edit_time = now_m

                    await _safe_edit(build_purge_panel("PURGE COMPLETE // TARGETS NEUTRALIZED."))

                except asyncio.CancelledError:
                    await _safe_edit(build_purge_panel("TERMINATED BY USER."))
                    return
                finally:
                    cur_task = asyncio.current_task()
                    ch_list = _gcnc_reg.get(channel_id)
                    if isinstance(ch_list, list) and cur_task in ch_list:
                        ch_list.remove(cur_task)
                        if not ch_list:
                            _gcnc_reg.pop(channel_id, None)

            task = asyncio.create_task(purge_users_loop(), name=task_name)
            _gcnc_reg[channel_id].append(task)
        
        elif command == "ungccreate":
            # Usage: ^ungccreate (all bots)  OR  ^ungccreate @bot (precision stop)
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _ungcc_killed = globals().setdefault("_UNGCCREATE_KILLED", set())

            cur_task = asyncio.current_task()
            uid_suffix = f"_{self.user.id}"
            to_cancel = []

            # Each bot cancels ONLY its own active gccreate task(s) (avoids Bot #1 stealing kills from co-bots)
            for task in asyncio.all_tasks():
                if task is cur_task or task.done():
                    continue
                t_name = task.get_name()
                is_mine = t_name.startswith("gccreate_") and t_name.endswith(uid_suffix)
                is_legacy = is_leader and not mentioned_bots and t_name == f"gccreate_{message.channel.id}"
                if is_mine or is_legacy:
                    task.cancel()
                    to_cancel.append(task)

            # Wait for cancelled loop(s) to update their panel & run finally: cleanup
            if to_cancel:
                await asyncio.gather(*to_cancel, return_exceptions=True)

            killed_count = len(to_cancel)
            if killed_count > 0:
                _ungcc_killed.add(message.id)
                if len(_ungcc_killed) > 300:
                    _ungcc_killed.clear()

            # Prune finished references from gcnc_tasks without touching active ^gcnc/^cgcnc loops
            _gcnc_reg = globals().get("gcnc_tasks")
            if isinstance(_gcnc_reg, dict):
                for cid in list(_gcnc_reg.keys()):
                    if isinstance(_gcnc_reg[cid], list):
                        _gcnc_reg[cid] = [
                            t for t in _gcnc_reg[cid]
                            if hasattr(t, "done") and not t.done()
                        ]
                        if not _gcnc_reg[cid]:
                            _gcnc_reg.pop(cid, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 12) * 0.25)

            try:
                if killed_count > 0:
                    await message.channel.send(
                        f"🛑 FORB1D🔥 **{self.user.name}** terminated its active GC creation loop."
                    )
                elif mentioned_bots:
                    await message.channel.send(
                        f"⚠️ **{self.user.name}** found no active GC creation loops running."
                    )
                elif is_leader:
                    # Brief wait so slower co-nodes register their kill before reporting "none active"
                    await asyncio.sleep(0.5)
                    if message.id not in _ungcc_killed:
                        await message.channel.send(
                            "⚠️ **FORB1D🔥** No active GC creation loops running on any node."
                        )
            except Exception:
                pass


        elif command == "gccall":
            if message.mentions and self.user not in message.mentions:
                return
            if not isinstance(message.channel, discord.GroupChannel):
                return await message.channel.send(f"❌ **{self.user.name}** Error: This command only works inside Group Chats.")

            task_name = f"gccall_{message.channel.id}_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == task_name and not existing_task.done():
                    return await message.channel.send(f"⚠️ **{self.user.name}** Group call spam is already active in this GC.")

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            if message.mentions or is_leader:
                await message.channel.send(
                    f"⚡ **[ FORB1D MISSED-CALL ASSAULT ]** ⚡\n"
                    f"> 📞 Target: `GROUP CHAT`\n"
                    f"> 🩸 Status: `2-SEC RING & DROP LOOP ENGAGED...`\n"
                    f"> 💀 Node: **{self.user.name}**"
                )

            channel_id = message.channel.id

            async def gateway_call_loop():
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = self.user.id % current_swarm_size

                ring_payload = {
                    "op": 4,
                    "d": {"guild_id": None, "channel_id": str(channel_id), "self_mute": True, "self_deaf": True, "self_video": False},
                }
                drop_payload = {
                    "op": 4,
                    "d": {"guild_id": None, "channel_id": None, "self_mute": True, "self_deaf": True, "self_video": False},
                }

                try:
                    await asyncio.sleep(my_math_id * 0.4)
                    while not globals().get("SWARM_LOCKED"):
                        try:
                            if self.ws and getattr(self.ws, "open", False):
                                await self.ws.send_as_json(ring_payload)
                            await asyncio.sleep(2.0)
                            if self.ws and getattr(self.ws, "open", False):
                                await self.ws.send_as_json(drop_payload)
                            await asyncio.sleep(1.5 + (my_math_id * 0.1))
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            await asyncio.sleep(2.0)
                except asyncio.CancelledError:
                    return
                finally:
                    try:
                        if self.ws and getattr(self.ws, "open", False):
                            await self.ws.send_as_json(drop_payload)
                    except Exception:
                        pass
                    cur_t = asyncio.current_task()
                    ch_list = gcnc_tasks.get(channel_id)
                    if isinstance(ch_list, list) and cur_t in ch_list:
                        ch_list.remove(cur_t)

            task = asyncio.create_task(gateway_call_loop(), name=task_name)
            gcnc_tasks.setdefault(channel_id, []).append(task)

        elif command == "ungccall":
            if message.mentions and self.user not in message.mentions:
                return
            my_task_name = f"gccall_{message.channel.id}_{self.user.id}"
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == my_task_name and not task.done():
                    task.cancel()
                    killed = True

            try:
                if self.ws and getattr(self.ws, "open", False):
                    await self.ws.send_as_json({
                        "op": 4,
                        "d": {"guild_id": None, "channel_id": None, "self_mute": True, "self_deaf": True, "self_video": False},
                    })
            except Exception:
                pass

            await asyncio.sleep((_bot_slot(self.user.id)[0]) * 0.2)
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            if killed:
                await message.channel.send(
                    f"🛑 **[ FORB1D AUDIO ASSAULT TERMINATED ]** 🛑\n"
                    f"> 💤 Status: `GATEWAY ROUTER DISENGAGED`\n"
                    f"> 💀 Node: **{self.user.name}**"
                )
            elif message.mentions or is_leader:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active GC call loop running here.")

        elif command == "reset":
            # Usage: ^reset — Full multi-node in-memory purge, task teardown, socket recycle & Linux RAM trim
            if message.author.id != MAIN_OWNER and message.author.id not in AUTHORIZED_USERS:
                if _mark_seen("_RESET_DENY_SEEN", message.id, 200):
                    try:
                        await message.channel.send(
                            f"❌ **{self.user.name}** Access Denied: You cannot reset the network."
                        )
                    except Exception:
                        pass
                return

            # Atomic FIFO per-message UI reporter election (works even if Bot #0 isn't in this channel)
            _reset_stats = globals().setdefault("_RESET_STATS", OrderedDict())
            is_ui_reporter = _mark_seen("_RESET_CMD_SEEN", message.id)
            if is_ui_reporter:
                _reset_stats[message.id] = {
                    "nodes": 0,
                    "tasks": 0,
                    "vcs": 0,
                    "sessions": 0,
                }
                while len(_reset_stats) > 50:
                    _reset_stats.popitem(last=False)

            progress_msg = None
            if is_ui_reporter:
                try:
                    progress_msg = await message.channel.send(
                        "⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                        "> 🔌 Status: `INITIALIZING MULTI-NODE SYSTEM PURGE...`\n"
                        "> 📊 Progress: `[▒▒▒▒▒▒▒▒▒▒] 0%`"
                    )
                except Exception:
                    progress_msg = None

            async def _safe_edit(text):
                if progress_msg is not None:
                    try:
                        await progress_msg.edit(content=text)
                    except Exception:
                        pass

            cur_task = asyncio.current_task()
            local_cancelled = 0
            local_vcs = 0
            local_sessions = 0

            try:
                # =========================================================
                # PHASE 1: DISARM FLAGS, EPOCHS, PRESENCE & PENDING SYNC DROPS
                # =========================================================
                self.loud_active = False
                self.song_active = False
                self.cam_active = False
                self._loud_epoch = getattr(self, "_loud_epoch", 0) + 1
                self._cam_epoch = getattr(self, "_cam_epoch", 0) + 1
                self.custom_stream_active = False
                self._last_presence_type = None
                globals()["ARCADE_KILL_SWITCH"] = True

                # Grab RGB task reference before stop_rgb_task() clears it so we can count & await clean exit
                _prev_rgb = getattr(self, "_rgb_task", None)
                self.stop_rgb_task()
                if _prev_rgb is not None and _prev_rgb is not cur_task and hasattr(_prev_rgb, "done") and not _prev_rgb.done():
                    local_cancelled += 1
                    try:
                        await asyncio.wait_for(asyncio.gather(_prev_rgb, return_exceptions=True), timeout=2.0)
                    except Exception:
                        pass

                # Disarm shared ^song sync countdown so pre-warming FFmpeg workers abort cleanly
                _sync = globals().get("_FORB1D_SYNC")
                if isinstance(_sync, dict) and _sync.get("active"):
                    _sync["active"] = False
                    _sync["epoch"] = _sync.get("epoch", 0) + 1
                    _sync["job"] = None
                    _sync_ev = _sync.get("play_event")
                    if _sync_ev is not None:
                        _sync_ev.set()

                try:
                    await asyncio.wait_for(
                        self.change_presence(activity=None, status=discord.Status.online),
                        timeout=3.0,
                    )
                except Exception:
                    pass

                # =========================================================
                # PHASE 2: PER-NODE SUBSYSTEM TEARDOWN (WAKE -> CANCEL -> AWAIT -> CLOSE)
                # =========================================================
                # 2A. Kill ^ping monitors owned by this node
                _ping_to_await = []
                for _pt in list(getattr(self, "active_ping_tasks", {}).values()):
                    if _pt is not cur_task and hasattr(_pt, "done") and not _pt.done():
                        _pt.cancel()
                        _ping_to_await.append(_pt)
                        local_cancelled += 1
                if _ping_to_await:
                    try:
                        await asyncio.wait_for(asyncio.gather(*_ping_to_await, return_exceptions=True), timeout=2.0)
                    except Exception:
                        pass
                if hasattr(self, "active_ping_tasks"):
                    self.active_ping_tasks.clear()
                if hasattr(self, "active_monitors"):
                    self.active_monitors.clear()
                if hasattr(self, "active_ping_deadlines"):
                    self.active_ping_deadlines.clear()

                # 2B. Cleanly tear down sgcncall (handles active AND stale/half-crashed states)
                _armed = globals().get("SGCNCALL_ARMED")
                if isinstance(_armed, dict):
                    _armed.pop(self.user.id, None)

                _st = getattr(self, "_sgcncall_state", None)
                self._sgcncall_state = None
                if isinstance(_st, dict):
                    _st["active"] = False
                    for _ev_key in ("sched_wake", "work_ready", "sweep_wake"):
                        _ev_obj = _st.get(_ev_key)
                        if _ev_obj is not None:
                            _ev_obj.set()

                    _sg_tasks = [
                        t for t in list(_st.get("tasks", []))
                        if t is not cur_task and hasattr(t, "done") and not t.done()
                    ]
                    for _t in _sg_tasks:
                        _t.cancel()
                        local_cancelled += 1
                    if _sg_tasks:
                        try:
                            await asyncio.wait_for(asyncio.gather(*_sg_tasks, return_exceptions=True), timeout=3.0)
                        except Exception:
                            pass

                    for _k in (
                        "tasks", "p0_queue", "p1_queue", "p0_set", "p1_set",
                        "in_flight", "dirty", "last_seen", "gc_last_win",
                        "gc_emoji_idx", "retry_heap", "gc_reset_at",
                        "gc_shared_streak", "dead_gcs",
                    ):
                        _container = _st.get(_k)
                        if hasattr(_container, "clear"):
                            _container.clear()

                    for _sk in ("session", "owned_session"):
                        _sess = _st.get(_sk)
                        if _sess and not _sess.closed:
                            try:
                                await _sess.close()
                                local_sessions += 1
                            except Exception:
                                pass

                # 2C. Cancel & await ALL background tasks strictly owned by THIS bot
                _my_uid = str(self.user.id)
                _exact_owned = {
                    f"quest_{_my_uid}",
                    f"song_{_my_uid}",
                    f"cam_{_my_uid}",
                    f"loud_{_my_uid}",
                    f"slide_{_my_uid}",
                    f"rgbstream_{_my_uid}",
                    f"gcncall_{_my_uid}",
                    f"gcspamall_{_my_uid}",
                    f"gcleave_{_my_uid}",
                    f"gcleaveall_{_my_uid}",
                    f"gcremoveall_{_my_uid}",
                }
                _owned_prefixes = (
                    f"sgcncall_{_my_uid}",
                    f"quest_{_my_uid}_",
                    f"serverjoin_{_my_uid}_",
                    f"serverleave_{_my_uid}_",
                    f"purge_{_my_uid}_",
                    f"gcjoin_{_my_uid}_",
                )
                _shared_prefixes = (
                    "spam_", "roast_", "gcnc_", "cgcnc_",
                    "forward_", "gccreate_", "gccall_", "cms_",
                    "arcade_",
                )

                _owned_tasks = []
                for _task in asyncio.all_tasks():
                    if _task is cur_task or _task.done():
                        continue
                    _tname = _task.get_name()
                    if (
                        _tname in _exact_owned
                        or _tname.startswith(_owned_prefixes)
                        or (
                            _tname.startswith(_shared_prefixes)
                            and (f"_{_my_uid}_" in _tname or _tname.endswith(f"_{_my_uid}"))
                        )
                    ):
                        _task.cancel()
                        _owned_tasks.append(_task)
                        local_cancelled += 1

                if _owned_tasks:
                    try:
                        await asyncio.wait_for(asyncio.gather(*_owned_tasks, return_exceptions=True), timeout=3.0)
                    except Exception:
                        pass

                # =========================================================
                # PHASE 3: VOICE SEVERANCE, SOCKET RECYCLE & LOCAL CACHE PURGE
                # =========================================================
                for _vc in list(self.voice_clients):
                    try:
                        if _vc.is_playing():
                            _vc.stop()
                        await asyncio.wait_for(_vc.disconnect(force=True), timeout=4.0)
                        local_vcs += 1
                    except Exception:
                        try:
                            if getattr(_vc, "guild", None) is not None:
                                await asyncio.wait_for(
                                    _vc.guild.change_voice_state(channel=None),
                                    timeout=3.0,
                                )
                                local_vcs += 1
                        except Exception:
                            pass

                # Sever any lingering Group Chat ring state from ^gccall via Gateway Op 4
                try:
                    if self.ws and getattr(self.ws, "open", False):
                        await asyncio.wait_for(
                            self.ws.send_as_json({
                                "op": 4,
                                "d": {
                                    "guild_id": None,
                                    "channel_id": None,
                                    "self_mute": True,
                                    "self_deaf": True,
                                    "self_video": False,
                                },
                            }),
                            timeout=2.0,
                        )
                except Exception:
                    pass

                # Unhook antiratelimit governor & recycle raw_session to flush stale/half-open TLS sockets
                self._gov_patched = False
                self._gov_active = False
                self._gov_session = None
                if hasattr(self, "_original_request"):
                    delattr(self, "_original_request")

                if self.raw_session and not self.raw_session.closed:
                    try:
                        await self.raw_session.close()
                        local_sessions += 1
                    except Exception:
                        pass
                self.raw_session = None
                if not globals().get("SWARM_LOCKED") and not self.is_closed():
                    self.ensure_raw_session()

                # Purge per-bot message & dedup memory caches
                self.processed_sspam_ids.clear()
                _conn = getattr(self, "_connection", None)
                if _conn is not None and getattr(_conn, "_messages", None) is not None:
                    _conn._messages.clear()

                # Self-heal ACTIVE_SWARM membership (NEVER wipe ACTIVE_SWARM)
                if self.user.id not in ACTIVE_SWARM:
                    ACTIVE_SWARM.append(self.user.id)

                # Publish this node's cleanup telemetry to the shared reset accumulator
                _stat_bucket = _reset_stats.get(message.id)
                if isinstance(_stat_bucket, dict):
                    _stat_bucket["nodes"] += 1
                    _stat_bucket["tasks"] += local_cancelled
                    _stat_bucket["vcs"] += local_vcs
                    _stat_bucket["sessions"] += local_sessions

                # =========================================================
                # PHASE 4: GLOBAL REGISTRY FLUSH, ORPHAN SWEEP & LINUX HEAP TRIM (REPORTER ONLY)
                # =========================================================
                if is_ui_reporter:
                    await _safe_edit(
                        "⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                        "> 🔌 Status: `SYNCHRONIZING CO-NODES & FLUSHING REGISTRIES...`\n"
                        "> 📊 Progress: `[████▒▒▒▒▒▒] 40%`"
                    )

                    # Yield briefly so every co-bot finishes its own clean teardown & session close
                    await asyncio.sleep(1.0)

                    # 4A. Cancel any remaining tasks referenced inside global registries BEFORE clearing them
                    _orphan_tasks = []
                    for _reg in (
                        globals().get("spam_tasks"),
                        globals().get("gcnc_tasks"),
                        globals().get("quest_tasks"),
                        globals().get("GLOBAL_GCNC_ALL_TASKS"),
                    ):
                        if isinstance(_reg, dict):
                            for _entry in list(_reg.values()):
                                _items = _entry if isinstance(_entry, list) else [_entry]
                                for _t in _items:
                                    if _t is not cur_task and hasattr(_t, "done") and not _t.done():
                                        _t.cancel()
                                        _orphan_tasks.append(_t)
                            _reg.clear()

                    # 4B. Final orphan sweep for EVERY upgraded & legacy background task prefix
                    _all_prefixes = (
                        "spam_", "roast_", "gcnc_", "cgcnc_", "forward_",
                        "gcspamall_", "gcncall_", "sgcncall_", "gccreate_",
                        "gccall_", "cms_", "quest_", "song_", "cam_", "loud_",
                        "rgbstream_", "arcade_", "serverjoin_", "serverleave_",
                        "gcleave_", "gcleaveall_", "gcremoveall_",
                        "purge_", "gcjoin_",
                    )
                    for _task in asyncio.all_tasks():
                        if _task is cur_task or _task.done():
                            continue
                        if _task.get_name().startswith(_all_prefixes):
                            _task.cancel()
                            if _task not in _orphan_tasks:
                                _orphan_tasks.append(_task)

                    if _orphan_tasks:
                        try:
                            await asyncio.wait_for(asyncio.gather(*_orphan_tasks, return_exceptions=True), timeout=3.0)
                        except Exception:
                            pass

                    # 4C. Wipe global target tables & ALL transient dedup/resolve caches (preserves ACTIVE_SWARM, AUTHORIZED_USERS, BLACKLIST, SWARM_GOV_SEM)
                    for _global_name in (
                        "SLIDE_TARGETS",
                        "SSPAM_TARGETS",
                        "SGCNC_TARGETS",
                        "AUTO_REACT_TARGETS",
                        "SGCNCALL_ARMED",
                        "_SGCNC_CMD_SEEN",
                        "_SSPAM_CMD_SEEN",
                        "_CS_MSG_SEEN",
                        "_RS_MSG_SEEN",
                        "_CMS_MSG_SEEN",
                        "_CGCNC_MSG_SEEN",
                        "_GCNC_MSG_SEEN",
                        "_GCNCALL_MSG_SEEN",
                        "_SGCNCALL_MSG_SEEN",
                        "_UNSGCNCALL_KILLED",
                        "_GCREMOVE_MSG_SEEN",
                        "_GCREMOVE_MATCHED",
                        "_GCCREATE_MSG_SEEN",
                        "_UNGCCREATE_KILLED",
                        "_PRESENCE_MSG_SEEN",
                        "_STREAM_MSG_SEEN",
                        "_RGB_MSG_SEEN",
                        "_RECON_MSG_SEEN",
                        "_LOUD_MSG_SEEN",
                        "_LOUD_FOUND_MSGS",
                        "_LOUD_DROP_CLOCKS",
                        "_SERVERLEAVE_MSG_SEEN",
                        "_SERVERLEAVE_MATCHED",
                        "_SERVERLEAVE_RESOLVE_CACHE",
                        "_SERVERJOIN_MSG_SEEN",
                        "_SERVERJOIN_BAD_INVITES",
                        "_AUTOREACT_CMD_SEEN",
                        "_SLIDE_CMD_SEEN",
                        "_GRANT_CMD_SEEN",
                        "_BLACKLIST_CMD_SEEN",
                        "_UNSPAM_KILLED",
                        "_PLAY_CMD_SEEN",
                        "_UNPLAY_CMD_SEEN",
                        "_SHUTDOWN_CMD_SEEN",
                        "_LOCK_CMD_SEEN",
                        "_PING_DEL_SEEN",
                        "_CAM_CMD_SEEN",
                        "_RESET_DENY_SEEN",
                        "_ROAST_MSG_SEEN",
                        "_ROAST_COOLDOWN",
                        "_OWNER_DENY_SEEN",
                        "_SONG_ERR_SEEN",
                        "_RPC_ASSET_CACHE",
                    ):
                        _obj = globals().get(_global_name)
                        if hasattr(_obj, "clear"):
                            _obj.clear()

                    globals()["global_last_log"] = 0.0

                    await _safe_edit(
                        "⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                        "> 🔌 Status: `RECLAIMING PYTHON OBJECTS & LINUX HEAP...`\n"
                        "> 📊 Progress: `[████████▒▒] 80%`"
                    )

                    # Re-arm ^play only if the swarm wasn't locked mid-reset
                    await asyncio.sleep(0.5)
                    if not globals().get("SWARM_LOCKED"):
                        globals()["ARCADE_KILL_SWITCH"] = False

                    final_stats = _reset_stats.pop(message.id, {})
                    total_killed = final_stats.get("tasks", 0) + len(_orphan_tasks)
                    total_nodes = final_stats.get("nodes", 1)
                    total_vcs = final_stats.get("vcs", 0)
                    total_sessions = final_stats.get("sessions", 0)

                    # 4D. Run full GC via globals() + Linux malloc_trim
                    _g_gc = globals().get("gc")
                    collected = _g_gc.collect() if _g_gc is not None else 0
                    try:
                        ctypes.CDLL("libc.so.6").malloc_trim(0)
                    except Exception:
                        pass

                    await _safe_edit(
                        "⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                        "> 🔌 Status: `SYSTEMS RESTORED // ALL NODES GREEN`\n"
                        f"> 🧠 Nodes Cleansed: `{total_nodes}` | 🌐 Active Swarm: `{len(ACTIVE_SWARM)}`\n"
                        f"> 💀 Tasks Killed: `{total_killed}` | 🔊 Voice Dropped: `{total_vcs}`\n"
                        f"> ♻️ Sockets Recycled: `{total_sessions}` | 🧹 Objects Freed: `{collected}`\n"
                        "> 📊 Progress: `[██████████] 100%`\n"
                        "✨ **SUCCESS: Network fully cleansed and combat-ready.**"
                    )

                print(
                    f"🔄 [{self.user.name}] In-Memory Reset complete "
                    f"(killed={local_cancelled}, vcs={local_vcs}, sessions={local_sessions}).",
                    flush=True,
                )

            except Exception as e:
                print(f"❌ [{self.user.name}] [Reset Error]: {e}", flush=True)
                if is_ui_reporter:
                    _reset_stats.pop(message.id, None)
                    if not globals().get("SWARM_LOCKED"):
                        globals()["ARCADE_KILL_SWITCH"] = False
                    await _safe_edit(
                        "⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                        f"> ❌ Status: `RESET INTERRUPTED: {type(e).__name__}`"
                    )
                    
        elif command == "gcspamall":
            # Usage: ^gcspamall <text>  OR  ^gcspamall @bot <text>
            if message.mentions and self.user not in message.mentions:
                return

            if len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}gcspamall <text>` or `{PREFIX}gcspamall @bot <text>`"
                )

            # Strip any @bot mentions cleanly from the spam text
            raw_text = message.content[len(PREFIX) + len(parts[0]):].strip()
            for _m in message.mentions:
                raw_text = raw_text.replace(f"<@{_m.id}>", "").replace(f"<@!{_m.id}>", "")
            user_text = " ".join(raw_text.split())

            if not user_text:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Error: You must include text for Global GC Spam!"
                )

            # Per-bot dedup: cancel any existing gcspamall loop on THIS bot before starting a new one
            task_name = f"gcspamall_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == task_name and not existing_task.done():
                    existing_task.cancel()

            def _j_dumps(obj):
                return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

            def _j_loads(raw_bytes):
                return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

            # 1. Pre-render all raw UTF-8 JSON packets ONCE (zero string/JSON work inside hot loop)
            emojis = ["💀", "👑", "⚡", "🔥", "☠️"]
            safe_user_text = user_text[:450]
            pre_baked_packets = []
            for _e in emojis:
                base_text = f"👑 **𝙁𝙊𝙍𝘽1𝘿 // 𝗧𝗛𝗘 𝗞𝗜𝗡𝗚**\n> ⚡ `{safe_user_text} ({_e})`"
                spaced_content = base_text.replace(" ", " \u200B")
                if len(spaced_content) > 1950:
                    spaced_content = spaced_content[:1950]
                multiplier = max(1, 1950 // (len(spaced_content) + 2))
                final_content = "\n\n".join([spaced_content] * multiplier)[:1990]
                pre_baked_packets.append(_j_dumps({"content": final_content}))

            # Build authentic headers once outside the loop
            ultra_headers = BROWSER_HEADERS.copy()
            ultra_headers["Authorization"] = str(self.http.token)
            ultra_headers["Content-Type"] = "application/json"
            _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
            if _super_props and "X-Super-Properties" not in ultra_headers:
                ultra_headers["X-Super-Properties"] = _super_props

            channel_id = message.channel.id
            _spam_reg = globals().setdefault("spam_tasks", {})

            async def global_gc_spam_loop():
                req_timeout = aiohttp.ClientTimeout(total=8.0)
                dead_gcs = {}  # gc_id -> unblock monotonic timestamp (blocks 403/404 invalid-req bans)

                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = _bot_slot(self.user.id)[0]

                idx = my_math_id % len(pre_baked_packets)
                # Initial swarm stagger so bots don't hit the same GC simultaneously
                await asyncio.sleep((my_math_id % 12) * 0.25)

                try:
                    while True:
                        if globals().get("SWARM_LOCKED"):
                            return

                        now = time.monotonic()
                        if dead_gcs:
                            dead_gcs = {gid: ts for gid, ts in dead_gcs.items() if ts > now}

                        # Dynamic GC scan every cycle: picks up newly created/joined GCs & drops left GCs
                        target_gcs = [
                            ch for ch in list(self.private_channels)
                            if isinstance(ch, discord.GroupChannel) and now >= dead_gcs.get(ch.id, 0.0)
                        ]

                        if not target_gcs:
                            await asyncio.sleep(5.0)
                            continue

                        # Rotate starting offset per bot so multiple bots spread across different GCs
                        gc_count = len(target_gcs)
                        offset = my_math_id % gc_count
                        ordered_gcs = target_gcs[offset:] + target_gcs[:offset]

                        raw_packet = pre_baked_packets[idx]
                        idx = (idx + 1) % len(pre_baked_packets)

                        for gc_ch in ordered_gcs:
                            if globals().get("SWARM_LOCKED"):
                                return

                            target_url = f"https://discord.com/api/v9/channels/{gc_ch.id}/messages"
                            try:
                                sess = self.ensure_raw_session()
                                async with sess.post(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as resp:
                                    body_bytes = await resp.read()
                                    status = resp.status

                                if status == 429:
                                    retry_after = 1.0
                                    is_global = resp.headers.get("X-RateLimit-Global", "false").lower() == "true"
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict):
                                            retry_after = float(rate_data.get("retry_after", 1.0))
                                            is_global = is_global or bool(rate_data.get("global", False))
                                    except Exception:
                                        hdr = resp.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 1.0

                                    await asyncio.sleep(max(0.2, retry_after) + 0.05)

                                    if not globals().get("SWARM_LOCKED") and not is_global:
                                        try:
                                            sess_r = self.ensure_raw_session()
                                            async with sess_r.post(
                                                target_url,
                                                data=raw_packet,
                                                headers=ultra_headers,
                                                timeout=req_timeout,
                                            ) as r2:
                                                await r2.read()
                                                if r2.status == 401:
                                                    return
                                                elif r2.status in (403, 404) and len(dead_gcs) < 4000:
                                                    dead_gcs[gc_ch.id] = time.monotonic() + 600.0
                                        except Exception:
                                            pass

                                elif status == 401:
                                    # Token invalidated -> stop immediately
                                    return

                                elif status in (403, 404):
                                    # Kicked/deleted GC -> blacklist 10 min (prevents invalid-request bans)
                                    if len(dead_gcs) < 4000:
                                        dead_gcs[gc_ch.id] = time.monotonic() + 600.0
                                    continue

                                elif status == 400:
                                    # Rejected payload/channel -> skip without burning requests
                                    continue

                                await asyncio.sleep(0.4)

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError):
                                await asyncio.sleep(0.5)
                            except Exception:
                                await asyncio.sleep(0.4)

                        await asyncio.sleep(3.0)

                except asyncio.CancelledError:
                    return
                finally:
                    cur_task = asyncio.current_task()
                    ch_list = _spam_reg.get(channel_id)
                    if isinstance(ch_list, list) and cur_task in ch_list:
                        ch_list.remove(cur_task)
                    if isinstance(ch_list, list) and not ch_list:
                        _spam_reg.pop(channel_id, None)

            task = asyncio.create_task(global_gc_spam_loop(), name=task_name)
            if channel_id not in _spam_reg or not isinstance(_spam_reg[channel_id], list):
                _spam_reg[channel_id] = []
            _spam_reg[channel_id].append(task)

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            if message.mentions or is_leader:
                gc_now = sum(1 for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel))
                await message.channel.send(
                    f"✅ FORB1D🔥 **Global GC Spam** initiated by **{self.user.name}** (`{gc_now}` active GCs, dynamic scan ON)."
                )

        elif command == "ungcspamall":
            # Usage: ^ungcspamall (all bots)  OR  ^ungcspamall @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            # Each bot cancels ONLY its own gcspamall task (fixes Bot #1 stealing kills from Bots #2–#19)
            my_task_name = f"gcspamall_{self.user.id}"
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == my_task_name and not task.done():
                    task.cancel()
                    killed = True

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.2)

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated its Global GC Spam loop."
                )
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active Global GC Spam running."
                )

        elif command == "gcncall":
            # Usage: ^gcncall <text>  |  ^gcncall @bot <text>  |  ^gcncall stop  |  ^gcncall @bot stop
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _gcncall_seen = globals().setdefault("_GCNCALL_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _gcncall_seen:
                    return
                _gcncall_seen.add(message.id)
                if len(_gcncall_seen) > 300:
                    _gcncall_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 2:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}gcncall <text>` | `{PREFIX}gcncall @bot <text>` | `{PREFIX}gcncall stop`"
                )

            # Strip ONLY mentioned swarm bots from arguments
            raw_args = message.content[len(PREFIX) + len(parts[0]):].strip()
            for _b in mentioned_bots:
                raw_args = raw_args.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
            base_name = " ".join(raw_args.split())

            if not base_name:
                return await safe_send_once(f"❌ Error: You must provide text or `stop` for `{PREFIX}gcncall`.")

            task_name = f"gcncall_{self.user.id}"

            # Handle `^gcncall stop` / `^gcncall @bot stop`
            if base_name.lower() == "stop":
                killed = False
                for existing_task in asyncio.all_tasks():
                    if existing_task.get_name() == task_name and not existing_task.done():
                        existing_task.cancel()
                        killed = True

                try:
                    my_idx = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_idx = _bot_slot(self.user.id)[0]
                await asyncio.sleep((my_idx % 8) * 0.2)

                if killed:
                    return await message.channel.send(
                        f"🛑 FORB1D🔥 **{self.user.name}** terminated its Global GC Name Flasher."
                    )
                elif mentioned_bots or is_leader:
                    return await message.channel.send(
                        f"⚠️ **{self.user.name}** found no active Global GC Name Flasher running."
                    )
                return

            # Safe JSON helpers (zero local imports)
            def _j_dumps(obj):
                return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

            def _j_loads(raw_bytes):
                return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

            # 1. Pre-bake all raw UTF-8 JSON packets ONCE (strictly <= 100 chars, zero hot-loop serialization)
            emojis = ("💀", "👑", "⚡", "🔥", "☠️", "🔱", "💎", "💥")
            safe_base = base_name[:74].strip()
            pre_baked_packets = [
                _j_dumps({"name": f"{e} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {safe_base} 】 {e} ﷽﷽"[:100]})
                for e in emojis
            ]

            # 2. Per-bot dedup: cancel any previous gcncall loop on THIS bot so loops never stack
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == task_name and not existing_task.done():
                    existing_task.cancel()

            _gcnc_tasks = globals().setdefault("gcnc_tasks", {})
            if channel_id not in _gcnc_tasks or not isinstance(_gcnc_tasks[channel_id], list):
                _gcnc_tasks[channel_id] = []

            # Authentic client headers built once outside the loop
            ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
            ultra_headers["Authorization"] = str(self.http.token)
            ultra_headers["Content-Type"] = "application/json"
            _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
            if _super_props and "X-Super-Properties" not in ultra_headers:
                ultra_headers["X-Super-Properties"] = _super_props

            # Ensure session is warm immediately (auto-heals after ^lock -> ^unlock)
            self.ensure_raw_session()

            async def math_global_gcnc_loop():
                req_timeout = aiohttp.ClientTimeout(total=8.0)
                pool_len = len(pre_baked_packets)
                dead_gcs = {}   # gc_id -> unblock monotonic ts (blocks 403/404 invalid-request bans)
                gc_cursor = {}  # gc_id -> next rotating payload index

                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = self.user.id % current_swarm_size

                # Initial swarm stagger so all bots don't fire on the exact same millisecond
                await asyncio.sleep((my_math_id % 12) * 0.15)

                try:
                    while True:
                        if globals().get("SWARM_LOCKED"):
                            return

                        now = time.monotonic()
                        if dead_gcs:
                            dead_gcs = {gid: ts for gid, ts in dead_gcs.items() if ts > now}

                        # Snapshot private_channels safely (picks up newly joined/created GCs dynamically)
                        target_gcs = [
                            ch for ch in list(self.private_channels)
                            if isinstance(ch, discord.GroupChannel) and now >= dead_gcs.get(ch.id, 0.0)
                        ]
                        if not target_gcs:
                            await asyncio.sleep(3.0)
                            continue

                        # Prune dead GC cursors so RAM stays flat over multi-day runs
                        if len(gc_cursor) > 1500:
                            live_ids = {ch.id for ch in target_gcs}
                            gc_cursor = {gid: idx for gid, idx in gc_cursor.items() if gid in live_ids}

                        # Spread bots across different starting GCs so they don't collide on the same bucket
                        offset = my_math_id % len(target_gcs)
                        ordered_gcs = target_gcs[offset:] + target_gcs[:offset]

                        for index, gc_ch in enumerate(ordered_gcs):
                            if globals().get("SWARM_LOCKED"):
                                return

                            gc_id = gc_ch.id
                            p_idx = gc_cursor.get(gc_id, (index + my_math_id) % pool_len)
                            raw_packet = pre_baked_packets[p_idx]
                            gc_cursor[gc_id] = (p_idx + 1) % pool_len

                            target_url = f"https://discord.com/api/v9/channels/{gc_id}"

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.patch(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as resp:
                                    # CRITICAL: Always drain body so aiohttp reuses hot TLS keep-alive sockets
                                    body_bytes = await resp.read()
                                    status = resp.status

                                if 200 <= status < 300:
                                    await asyncio.sleep(0.08)

                                elif status == 429:
                                    retry_after = 0.5
                                    is_global = resp.headers.get("X-RateLimit-Global", "false").lower() == "true"
                                    scope = (resp.headers.get("X-RateLimit-Scope") or "").lower()
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict):
                                            if rate_data.get("retry_after") is not None:
                                                retry_after = float(rate_data["retry_after"])
                                            is_global = is_global or bool(rate_data.get("global", False))
                                    except Exception:
                                        hdr = resp.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 0.5

                                    if is_global or scope != "shared":
                                        await asyncio.sleep(max(0.2, retry_after) + 0.05)
                                    else:
                                        # Shared bucket busy on this GC -> move on to the next GC immediately
                                        await asyncio.sleep(0.05)

                                elif status == 401:
                                    # Token invalidated -> stop immediately
                                    return

                                elif status in (403, 404):
                                    # Kicked/deleted GC -> blacklist 10 min (prevents invalid-request bans)
                                    if len(dead_gcs) < 4000:
                                        dead_gcs[gc_id] = time.monotonic() + 600.0
                                    continue

                                elif status == 400:
                                    continue

                                elif status >= 500:
                                    await asyncio.sleep(1.0)

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError):
                                await asyncio.sleep(0.5)
                            except Exception:
                                await asyncio.sleep(0.2)

                        await asyncio.sleep(0.5)

                except asyncio.CancelledError:
                    return
                finally:
                    cur_task = asyncio.current_task()
                    ch_list = _gcnc_tasks.get(channel_id)
                    if isinstance(ch_list, list) and cur_task in ch_list:
                        ch_list.remove(cur_task)
                        if not ch_list:
                            _gcnc_tasks.pop(channel_id, None)

            task = asyncio.create_task(math_global_gcnc_loop(), name=task_name)
            _gcnc_tasks[channel_id].append(task)

            gc_now = sum(1 for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel))
            if mentioned_bots:
                await message.channel.send(
                    f"✅ FORB1D🔥 **Hyper-Speed Global GCNC** engaged by **{self.user.name}** (`{gc_now}` GCs): `{safe_base}`"
                )
            else:
                await safe_send_once(
                    f"✅ FORB1D🔥 **Hyper-Speed Global GCNC** engaged (`{len(ACTIVE_SWARM) or 1}` nodes | `{gc_now}` GCs): `{safe_base}`"
                )

        elif command == "ungcncall":
            # Usage: ^ungcncall (all bots)  OR  ^ungcncall @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            # Each bot cancels ONLY its own gcncall task (fixes Bot #1 stealing kills from Bots #2–#19)
            my_task_name = f"gcncall_{self.user.id}"
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == my_task_name and not task.done():
                    task.cancel()
                    killed = True

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.2)

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated its Global GC Name Flasher."
                )
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active Global GC Name Flasher running."
                )

        elif command == "gcjoin":
            # Usage: ^gcjoin <link> OR ^gcjoin @bot <link>
            if len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}gcjoin <link>` or `{PREFIX}gcjoin @bot <link>`"
                )

            try:
                invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
                match = re.search(invite_pattern, message.content)
                if match:
                    invite_code = match.group(1)
                else:
                    invite_code = parts[-1].strip("<>").split("?")[0].rstrip("/").split("/")[-1].strip()

                if not invite_code:
                    return await message.channel.send(f"❌ **{self.user.name}** Invalid invite link.")

                if message.mentions:
                    if self.user not in message.mentions:
                        return
                    stagger = random.uniform(0.2, 1.0)
                else:
                    my_math_id = _bot_slot(self.user.id)[0]
                    stagger = (my_math_id * 1.5) + random.uniform(0.5, 1.5)

                async def join_group_chat():
                    try:
                        await asyncio.sleep(stagger)
                        if globals().get("SWARM_LOCKED") or self.is_closed():
                            return

                        invite = await self.fetch_invite(invite_code)

                        if invite.guild is not None:
                            await message.channel.send(
                                f"❌ **{self.user.name}** Error: That is a server invite, not a Group Chat link! Use `{PREFIX}serverjoin` instead."
                            )
                            return

                        await invite.accept()
                        print(f"✅ [{self.user.name}] Successfully joined GC invite {invite_code}", flush=True)
                        await message.channel.send(f"✅ FORB1D🔥 Group Chat infiltrated by **{self.user.name}**.")

                    except asyncio.CancelledError:
                        return
                    except discord.NotFound:
                        try:
                            await message.channel.send(
                                f"❌ **{self.user.name}** Error: Group chat invite is invalid or expired."
                            )
                        except Exception:
                            pass
                    except discord.HTTPException as e:
                        print(f"❌ [{self.user.name}] GC join HTTP error: {e}", flush=True)
                        try:
                            if e.status == 400 or "maximum number of members" in str(e).lower():
                                await message.channel.send(
                                    f"⚠️ **{self.user.name}** Failed: Group chat is completely **filled** or unavailable."
                                )
                            else:
                                await message.channel.send(f"❌ Breach failed for **{self.user.name}** (HTTP `{e.status}`).")
                        except Exception:
                            pass
                    except Exception as e:
                        print(f"❌ [{self.user.name}] GC join error: {e}", flush=True)
                        try:
                            await message.channel.send(f"❌ Error for **{self.user.name}**: `{type(e).__name__}`")
                        except Exception:
                            pass

                asyncio.create_task(join_group_chat(), name=f"gcjoin_{self.user.id}_{message.id}")

            except Exception as e:
                print(f"❌ [{self.user.name}] gcjoin command error: {e}", flush=True)
                    

        
        elif command in ("sgcnc", "smartgcnc"):
            # Usage: ^sgcnc <text> @user1 @user2  |  ^sgcnc list
            # Atomic per-message dedup: exact 1-bot execution & 1 clean reply (works even if Bot #0 isn't in this GC)
            _seen = globals().setdefault("_SGCNC_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # Optional quick viewer: ^sgcnc list
            if len(parts) == 2 and parts[1].lower() == "list":
                if not SGCNC_TARGETS:
                    return await message.channel.send("⚠️ **FORB1D🔥** No Smart GCNC targets currently armed.")
                lines = [f"> 🎯 <@{uid}> ➔ `{txt}`" for uid, txt in list(SGCNC_TARGETS.items())[:20]]
                return await message.channel.send(
                    f"⚡ **FORB1D🔥 ARMED SMART GCNC TARGETS ({len(SGCNC_TARGETS)})**\n" + "\n".join(lines)
                )

            if not message.mentions or len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}sgcnc <text> @user1 @user2` or `{PREFIX}sgcnc list`"
                )

            # Strip all mentions & normalize extra whitespace
            content_after_cmd = message.content[len(PREFIX) + len(parts[0]):].strip()
            for mention in message.mentions:
                content_after_cmd = (
                    content_after_cmd
                    .replace(f"<@{mention.id}>", "")
                    .replace(f"<@!{mention.id}>", "")
                )
            custom_text = " ".join(content_after_cmd.split())

            if not custom_text:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Error: You must include text for Smart GCNC!"
                )

            # Cap to 70 chars so atomic_gcnc_override templates stay safely under Discord's 100-char GC name limit
            custom_text = custom_text[:70].strip()

            # Deduplicate targets & block targeting own swarm bots (prevents infinite bot-vs-bot rename loops)
            swarm_ids = set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added_names = []
            skipped_bots = 0

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                if target.id in swarm_ids:
                    skipped_bots += 1
                    continue
                SGCNC_TARGETS[target.id] = custom_text
                added_names.append(target.name)

            if not added_names:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Error: You can't target your own swarm bots with Smart GCNC."
                )

            skip_note = f" *(ignored {skipped_bots} swarm bot(s))*" if skipped_bots else ""
            try:
                await message.channel.send(
                    f"⚡ FORB1D🔥 **Smart GCNC Armed** (`{len(ACTIVE_SWARM) or 1}` nodes watching)\n"
                    f"> 📝 Text: `{custom_text}`\n"
                    f"> 🎯 Target(s): `{', '.join(added_names)}`{skip_note}"
                )
            except Exception:
                pass

        elif command in ("unsgcnc", "unsmartgcnc"):
            # Usage: ^unsgcnc (clears all)  OR  ^unsgcnc @user1 @user2 (removes specific targets)
            _seen = globals().setdefault("_SGCNC_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            if message.mentions:
                seen_targets = set()
                removed_names = []
                for target in message.mentions:
                    if target.id in seen_targets:
                        continue
                    seen_targets.add(target.id)
                    removed = (
                        SGCNC_TARGETS.pop(target.id, None) is not None
                        or SGCNC_TARGETS.pop(str(target.id), None) is not None
                    )
                    if removed:
                        removed_names.append(target.name)

                try:
                    if removed_names:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Smart GCNC Disarmed** target(s): `{', '.join(removed_names)}` (`{len(SGCNC_TARGETS)}` remaining)."
                        )
                    else:
                        await message.channel.send("⚠️ None of those users were on the Smart GCNC list.")
                except Exception:
                    pass
            else:
                count = len(SGCNC_TARGETS)
                SGCNC_TARGETS.clear()
                try:
                    if count > 0:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Smart GCNC Wiped** — removed all `{count}` target(s)."
                        )
                    else:
                        await message.channel.send("⚠️ Smart GCNC target list is already empty.")
                except Exception:
                    pass

        elif command in ("sspam", "smartspam"):
            # Usage: ^sspam <text> @user1 @user2  |  ^sspam list
            # Atomic per-message dedup: exact 1-bot execution & 1 clean reply (works even if Bot #0 isn't in this GC)
            _seen = globals().setdefault("_SSPAM_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # Quick viewer: ^sspam list
            if len(parts) == 2 and parts[1].lower() == "list":
                if not SSPAM_TARGETS:
                    return await message.channel.send("⚠️ **FORB1D🔥** No Smart Spam targets currently armed.")
                lines = [f"> 🎯 <@{uid}> ➔ `{txt[:60]}`" for uid, txt in list(SSPAM_TARGETS.items())[:20]]
                return await message.channel.send(
                    f"⚡ **FORB1D🔥 ARMED SMART SPAM TARGETS ({len(SSPAM_TARGETS)})**\n" + "\n".join(lines)
                )

            if not message.mentions or len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}sspam <text> @user1 @user2` or `{PREFIX}sspam list`"
                )

            # Strip all mentions & normalize extra whitespace
            content_after_cmd = message.content[len(PREFIX) + len(parts[0]):].strip()
            for mention in message.mentions:
                content_after_cmd = (
                    content_after_cmd
                    .replace(f"<@{mention.id}>", "")
                    .replace(f"<@!{mention.id}>", "")
                )
            custom_text = " ".join(content_after_cmd.split())

            if not custom_text:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Error: You must include text for Smart Spam!"
                )

            # Safe cap so expanded wall-of-text templates always stay under Discord's 2000-char ceiling
            custom_text = custom_text[:450].strip()

            # Deduplicate mentions & block targeting own swarm bots (prevents infinite bot-vs-bot DM/GC spam loops)
            swarm_ids = set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added_names = []
            skipped_bots = 0

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                if target.id in swarm_ids:
                    skipped_bots += 1
                    continue
                SSPAM_TARGETS[target.id] = custom_text
                added_names.append(target.name)

            if not added_names:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Error: You can't target your own swarm bots with Smart Spam."
                )

            skip_note = f" *(ignored {skipped_bots} swarm bot(s))*" if skipped_bots else ""
            try:
                await message.channel.send(
                    f"⚡ FORB1D🔥 **Smart Spam Armed** (`{len(ACTIVE_SWARM) or 1}` nodes watching)\n"
                    f"> 📝 Text: `{custom_text[:100]}`\n"
                    f"> 🎯 Target(s): `{', '.join(added_names)}`{skip_note}"
                )
            except Exception:
                pass

        elif command in ("unsspam", "unsmartspam"):
            # Usage: ^unsspam (clears all)  OR  ^unsspam @user1 @user2 (removes specific targets)
            _seen = globals().setdefault("_SSPAM_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            if message.mentions:
                seen_targets = set()
                removed_names = []
                for target in message.mentions:
                    if target.id in seen_targets:
                        continue
                    seen_targets.add(target.id)
                    removed = (
                        SSPAM_TARGETS.pop(target.id, None) is not None
                        or SSPAM_TARGETS.pop(str(target.id), None) is not None
                    )
                    if removed:
                        removed_names.append(target.name)

                try:
                    if removed_names:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Smart Spam Disarmed** target(s): `{', '.join(removed_names)}` (`{len(SSPAM_TARGETS)}` remaining)."
                        )
                    else:
                        await message.channel.send("⚠️ None of those users were on the Smart Spam list.")
                except Exception:
                    pass
            else:
                count = len(SSPAM_TARGETS)
                SSPAM_TARGETS.clear()
                try:
                    if count > 0:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Smart Spam Wiped** — removed all `{count}` target(s)."
                        )
                    else:
                        await message.channel.send("⚠️ Smart Spam target list is already empty.")
                except Exception:
                    pass

        elif command == "slide":
            # Usage: ^slide @user1 @user2 ...  |  ^slide list
            # Atomic per-message dedup: exact 1-bot execution & 1 clean reply (works even if Bot #0 isn't in this GC)
            _seen = globals().setdefault("_SLIDE_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # Quick viewer: ^slide list
            if len(parts) == 2 and parts[1].lower() == "list":
                if not SLIDE_TARGETS:
                    return await message.channel.send("⚠️ **FORB1D🔥** No slide targets currently locked.")
                lines = [f"> 🎯 <@{uid}>" for uid in list(SLIDE_TARGETS)[:25]]
                return await message.channel.send(
                    f"⚡ **FORB1D🔥 LOCKED SLIDE TARGETS ({len(SLIDE_TARGETS)})**\n" + "\n".join(lines)
                )

            if not message.mentions:
                return await message.channel.send(
                    f"❌ Usage: `{PREFIX}slide @user1 @user2 ...` or `{PREFIX}slide list`"
                )

            # Deduplicate mentions & block targeting own swarm bots (prevents infinite bot-vs-bot reply loops)
            swarm_ids = set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added_names = []
            already_in = []
            skipped_bots = 0

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                if target.id in swarm_ids:
                    skipped_bots += 1
                    continue
                if target.id not in SLIDE_TARGETS:
                    SLIDE_TARGETS.add(target.id)
                    added_names.append(target.name)
                else:
                    already_in.append(target.name)

            try:
                if added_names:
                    notes = []
                    if already_in:
                        notes.append(f"already locked: {', '.join(already_in)}")
                    if skipped_bots:
                        notes.append(f"ignored {skipped_bots} swarm bot(s)")
                    extra = f" *({' | '.join(notes)})*" if notes else ""
                    await message.channel.send(
                        f"🎯 FORB1D🔥 **Slide Locked** (`{len(ACTIVE_SWARM) or 1}` nodes watching): `{', '.join(added_names)}`{extra}"
                    )
                elif already_in:
                    await message.channel.send(
                        f"⚠️ Already on the slide list: `{', '.join(already_in)}`."
                    )
                else:
                    await message.channel.send(
                        "❌ Error: You can't target your own swarm bots with Slide."
                    )
            except Exception:
                pass

        elif command == "unslide":
            # Usage: ^unslide (clears all)  OR  ^unslide @user1 @user2 (removes specific targets)
            _seen = globals().setdefault("_SLIDE_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            if message.mentions:
                seen_targets = set()
                removed_names = []
                for target in message.mentions:
                    if target.id in seen_targets:
                        continue
                    seen_targets.add(target.id)
                    was_present = target.id in SLIDE_TARGETS or str(target.id) in SLIDE_TARGETS
                    SLIDE_TARGETS.discard(target.id)
                    SLIDE_TARGETS.discard(str(target.id))
                    if was_present:
                        removed_names.append(target.name)

                try:
                    if removed_names:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Slide Removed** target(s): `{', '.join(removed_names)}` (`{len(SLIDE_TARGETS)}` remaining)."
                        )
                    else:
                        await message.channel.send("⚠️ None of those users were on the slide list.")
                except Exception:
                    pass
            else:
                count = len(SLIDE_TARGETS)
                SLIDE_TARGETS.clear()
                try:
                    if count > 0:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Slide Wiped** — removed all `{count}` target(s)."
                        )
                    else:
                        await message.channel.send("⚠️ Slide target list is already empty.")
                except Exception:
                    pass

        elif command == "grant":
            # Usage: ^grant @user1 @user2  |  ^grant list
            _seen = globals().setdefault("_GRANT_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # LOCK: Only the main owner can authorize new users
            if message.author.id != MAIN_OWNER:
                try:
                    await message.channel.send(
                        "❌ Access Denied: Only the main owner can grant network access."
                    )
                except Exception:
                    pass
                return

            # Quick viewer: ^grant list
            if len(parts) == 2 and parts[1].lower() == "list":
                if not AUTHORIZED_USERS:
                    return await message.channel.send("⚠️ **FORB1D🔥** No additional users are currently authorized.")
                lines = [f"> 🔑 <@{uid}>" for uid in list(AUTHORIZED_USERS)[:25]]
                return await message.channel.send(
                    f"🔑 **FORB1D🔥 AUTHORIZED USERS ({len(AUTHORIZED_USERS)})**\n" + "\n".join(lines)
                )

            if not message.mentions:
                return await message.channel.send(
                    f"❌ Usage: `{PREFIX}grant @user` or `{PREFIX}grant list`"
                )

            swarm_ids = set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added_names = []
            already_auth = []
            skipped_bots = 0

            for target_user in message.mentions:
                if target_user.id in seen_targets:
                    continue
                seen_targets.add(target_user.id)
                if target_user.id == MAIN_OWNER or target_user.id in AUTHORIZED_USERS:
                    already_auth.append(target_user.name)
                    continue
                if target_user.id in swarm_ids:
                    skipped_bots += 1
                    continue
                AUTHORIZED_USERS.append(target_user.id)
                added_names.append(target_user.name)
                print(
                    f"🔑 [Security] User {target_user.id} ({target_user.name}) added to AUTHORIZED_USERS.",
                    flush=True,
                )

            try:
                if added_names:
                    notes = []
                    if already_auth:
                        notes.append(f"already authorized: {', '.join(already_auth)}")
                    if skipped_bots:
                        notes.append(f"ignored {skipped_bots} swarm bot(s)")
                    extra = f" *({' | '.join(notes)})*" if notes else ""
                    await message.channel.send(
                        f"✅ FORB1D🔥 **Access Granted** to: `{', '.join(added_names)}`{extra}"
                    )
                elif already_auth:
                    await message.channel.send(
                        f"⚠️ Already authorized on the network: `{', '.join(already_auth)}`."
                    )
                else:
                    await message.channel.send(
                        "❌ Error: Swarm bot accounts do not need manual authorization."
                    )
            except Exception:
                pass

        elif command == "ungrant":
            # Usage: ^ungrant @user1 @user2  |  ^ungrant all
            _seen = globals().setdefault("_GRANT_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # LOCK: Only the main owner can revoke access
            if message.author.id != MAIN_OWNER:
                try:
                    await message.channel.send(
                        "❌ Access Denied: Only the main owner can revoke network access."
                    )
                except Exception:
                    pass
                return

            # Wipe all authorized users: ^ungrant all
            if not message.mentions and len(parts) == 2 and parts[1].lower() == "all":
                count = len(AUTHORIZED_USERS)
                AUTHORIZED_USERS.clear()
                try:
                    if count > 0:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Access Wiped** — revoked all `{count}` authorized user(s)."
                        )
                    else:
                        await message.channel.send("⚠️ Authorized users list is already empty.")
                except Exception:
                    pass
                return

            if not message.mentions:
                return await message.channel.send(
                    f"❌ Usage: `{PREFIX}ungrant @user` or `{PREFIX}ungrant all`"
                )

            seen_targets = set()
            removed_names = []
            not_auth = []
            owner_hit = False

            for target_user in message.mentions:
                if target_user.id in seen_targets:
                    continue
                seen_targets.add(target_user.id)
                if target_user.id == MAIN_OWNER:
                    owner_hit = True
                    continue
                if target_user.id in AUTHORIZED_USERS:
                    AUTHORIZED_USERS.remove(target_user.id)
                    removed_names.append(target_user.name)
                    print(
                        f"🔑 [Security] User {target_user.id} ({target_user.name}) removed from AUTHORIZED_USERS.",
                        flush=True,
                    )
                else:
                    not_auth.append(target_user.name)

            try:
                if removed_names:
                    await message.channel.send(
                        f"🛑 FORB1D🔥 **Access Revoked** from: `{', '.join(removed_names)}` (`{len(AUTHORIZED_USERS)}` remaining)."
                    )
                elif owner_hit and not not_auth:
                    await message.channel.send("⚠️ Cannot revoke access from the Main Owner.")
                else:
                    await message.channel.send(
                        f"⚠️ Not currently authorized: `{', '.join(not_auth)}`."
                    )
            except Exception:
                pass
                

        elif command == "rs":
            # Usage: ^rs <text> <delay>  OR  ^rs @bot <text> <delay>
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            _rs_seen = globals().setdefault("_RS_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _rs_seen:
                    return
                _rs_seen.add(message.id)
                if len(_rs_seen) > 300:
                    _rs_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 3:
                return await safe_send_once(f"❌ Usage: `{PREFIX}rs <text> <delay>` or `{PREFIX}rs @bot <text> <delay>`")

            try:
                # Strip ONLY mentioned swarm bots so victim pings (<@victim>) remain intact in user_text
                raw_mid = " ".join(parts[1:-1])
                for _b in mentioned_bots:
                    raw_mid = raw_mid.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
                user_text = " ".join(raw_mid.split())

                if not user_text:
                    return await safe_send_once("❌ `text` cannot be empty.")

                try:
                    delay = float(parts[-1])
                    if math.isnan(delay) or math.isinf(delay) or delay < 0 or delay > 300:
                        raise ValueError
                except ValueError:
                    return await safe_send_once("❌ `delay` must be a valid number between `0` and `300`.")

                # Safe JSON helpers (zero local imports)
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                emojis = ("🔱", "👑", "🔥", "⚡", "💀", "💎", "⚔️")

                templates = (
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} तेरी माँ की चूत ] ☠️",
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} आपका रेप हो गया। ] ☠️",
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} आपके परिवार के साथ बलात्कार किया गया। ] ☠️",
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} तेरी माँ को बिना कंडोम के चौदा। ] ☠️",
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} चल, अपनी औकात बना, गीले टट्टे। ] ☠️",
                    "# ╬═❖ 👑 FORBID 👑 ❖═╬ ➔ ☠️ [ {user_text} तेरे बाप को छोड़ दिया। ] ☠️",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ 🪓 **{user_text} SON OF FAGG0T** ⪧ 【💀】",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ ⚡ **{user_text} FXKEED UR MOM RAW** ⪧ 【🔥】",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ 🌌 **{user_text} घी खत्म हो गया है।** ⪧ 【🤯】",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ 🛑 **{user_text} BITCH** ⪧ 【😂】",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ ⚔️ **{user_text} CUDKAD** ⪧ 【💥】",
                    "# █▓▒░ 👑 FORBID KING ║ ➔ 👿 **{user_text} GULAMI KR** ⪧ 【🔱】",
                )

                _rs_tasks = globals().setdefault("spam_tasks", {})
                _rs_swarm = globals().get("ACTIVE_SWARM") or [self.user.id]

                # 1. Pre-render payloads ONCE (deduplicates templates without {chosen_emoji} & enforces <= 1985 chars so nonce never overflows 2000)
                pre_rendered_bases = []
                safe_user_text = user_text[:450]
                for t in templates:
                    variants = (
                        [t.replace("{user_text}", safe_user_text).replace("{chosen_emoji}", e) for e in emojis]
                        if "{chosen_emoji}" in t
                        else [t.replace("{user_text}", safe_user_text)]
                    )
                    for base_text in variants:
                        if len(base_text) > 1980:
                            base_text = base_text[:1980]
                        multiplier = max(1, 1940 // (len(base_text) + 2))
                        wall_of_text = "\n\n".join([base_text] * multiplier)[:1980]
                        pre_rendered_bases.append(wall_of_text)

                # Authentic client headers built once outside the loop
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                # Warm session immediately (auto-rebuilds after ^lock -> ^unlock)
                self.ensure_raw_session()

                async def spam_loop():
                    target_url = f"https://discord.com/api/v9/channels/{channel_id}/messages"
                    req_timeout = aiohttp.ClientTimeout(total=10.0)
                    pool_len = len(pre_rendered_bases)
                    backoff = 0.2

                    current_swarm_size = max(1, len(_rs_swarm))
                    try:
                        my_math_id = _rs_swarm.index(self.user.id)
                    except ValueError:
                        my_math_id = self.user.id % current_swarm_size

                    # Offset each bot's starting template so bots don't fire identical walls simultaneously
                    idx = my_math_id % pool_len
                    step = max(delay, 0.05)
                    perfect_stagger = min((step / float(current_swarm_size)) * my_math_id, 30.0)

                    # Zero-drift monotonic clock (immune to NTP wall-clock jumps)
                    next_fire = time.monotonic() + perfect_stagger

                    try:
                        while True:
                            if globals().get("SWARM_LOCKED"):
                                return

                            now = time.monotonic()
                            sleep_amount = next_fire - now
                            if sleep_amount > 0:
                                await asyncio.sleep(sleep_amount)
                            else:
                                next_fire = now

                            if globals().get("SWARM_LOCKED"):
                                return

                            next_fire += step

                            raw_payload = pre_rendered_bases[idx]
                            idx = (idx + 1) % pool_len
                            nonce = uuid.uuid4().hex[:8]
                            raw_packet = _j_dumps({"content": f"{raw_payload}\n[{nonce}]"})

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.post(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as response:
                                    # CRITICAL: Always drain body so aiohttp reuses hot keep-alive TLS sockets
                                    body_bytes = await response.read()
                                    status = response.status

                                if 200 <= status < 300:
                                    backoff = 0.2
                                    # Proactively respect per-channel bucket reset to avoid unnecessary 429s
                                    if response.headers.get("X-RateLimit-Remaining") == "0":
                                        reset_hdr = response.headers.get("X-RateLimit-Reset-After")
                                        if reset_hdr:
                                            try:
                                                next_fire = max(next_fire, time.monotonic() + float(reset_hdr))
                                            except ValueError:
                                                pass

                                elif status == 429:
                                    backoff = 0.2
                                    retry_after = 1.0
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                            retry_after = float(rate_data["retry_after"])
                                    except Exception:
                                        hdr = response.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 1.0

                                    now_m = time.monotonic()
                                    if now_m - globals().get("global_last_log", 0.0) > 60.0:
                                        print(f"⚠️ [RS] Network Rate Limit. Pausing for {retry_after:.2f}s.", flush=True)
                                        globals()["global_last_log"] = now_m

                                    next_fire = time.monotonic() + max(0.2, retry_after) + 0.05

                                elif status in (400, 401, 403, 404):
                                    # Token safety: halt immediately on kicked/deleted/muted channel or dead token
                                    err_preview = body_bytes.decode("utf-8", errors="ignore")[:120]
                                    print(f"❌ [{self.user.name}] RS Halted (HTTP {status}): {err_preview}", flush=True)
                                    return

                                elif status >= 500:
                                    await asyncio.sleep(backoff)
                                    backoff = min(backoff * 2.0, 10.0)
                                    next_fire = time.monotonic()

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                                print(f"⚠️ [{self.user.name}] RS Socket/Timeout: {e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                next_fire = time.monotonic()
                            except Exception as e:
                                print(f"⚠️ [{self.user.name}] RS Loop Error: {e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                next_fire = time.monotonic()

                    except asyncio.CancelledError:
                        return
                    finally:
                        cur_task = asyncio.current_task()
                        ch_list = _rs_tasks.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _rs_tasks.pop(channel_id, None)

                # Unique per-bot + per-message task name (supports ^unspam, ^lock, ^reset & clean pruning)
                unique_rs_name = f"spam_{channel_id}_rs_{self.user.id}_{message.id}"
                task = asyncio.create_task(spam_loop(), name=unique_rs_name)

                if channel_id not in _rs_tasks or not isinstance(_rs_tasks[channel_id], list):
                    _rs_tasks[channel_id] = []
                _rs_tasks[channel_id].append(task)

                if mentioned_bots:
                    await message.channel.send(
                        f"✅ FORB1D🔥 **{self.user.name}** HFT Zero-Drift Engine Started (`{delay}s`)."
                    )
                else:
                    await safe_send_once(
                        f"✅ FORB1D🔥 **HFT Zero-Drift Engine Started** (`{len(_rs_swarm)}` nodes | `{delay}s`)."
                    )

            except Exception as e:
                await safe_send_once(f"❌ **{self.user.name}** Error: `{e}`")

        

        elif command == "cs":
            # Usage: ^cs <text> <delay>  OR  ^cs @bot <text> <delay>  (stacks side-by-side)
            try:
                mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
                if mentioned_bots and self.user not in mentioned_bots:
                    return

                bot_user = getattr(self, "user", None)
                bot_http = getattr(self, "http", None)
                channel_id = getattr(message.channel, "id", 0)
                if not bot_user or not bot_http or not channel_id:
                    return

                bot_id = bot_user.id
                bot_name = bot_user.name
                bot_token = getattr(bot_http, "token", None)

                # Atomic 1-bot responder for validation errors & confirmations (works even if Bot #0 isn't in this GC)
                _cs_msg_seen = globals().setdefault("_CS_MSG_SEEN", set())

                async def safe_send_once(text_content):
                    if message.id in _cs_msg_seen:
                        return
                    _cs_msg_seen.add(message.id)
                    if len(_cs_msg_seen) > 300:
                        _cs_msg_seen.clear()
                    try:
                        await message.channel.send(text_content)
                    except Exception as e:
                        print(f"⚠️ [{bot_name}] cs send failed: {e}", flush=True)

                if len(parts) < 3:
                    return await safe_send_once(f"❌ Usage: `{PREFIX}cs <text> <delay>`")

                if not bot_token:
                    return await safe_send_once(f"❌ Fatal: **{bot_name}** token missing.")

                # Strip ONLY mentioned swarm bots so victim pings (<@victim>) stay intact inside user_text
                raw_mid = " ".join(parts[1:-1])
                for _b in mentioned_bots:
                    raw_mid = raw_mid.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
                user_text = " ".join(raw_mid.split())

                if not user_text:
                    return await safe_send_once("❌ `text` cannot be empty.")

                try:
                    delay = float(parts[-1])
                    if math.isnan(delay) or math.isinf(delay) or delay < 0 or delay > 300:
                        raise ValueError
                except ValueError:
                    return await safe_send_once("❌ `delay` must be a valid number between `0` and `300`.")

                # Safe JSON helpers (zero local imports)
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                # 1. Pre-bake UTF-8 JSON payloads once (enforces Discord's 2000-char limit safely)
                hearts = ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎"]
                local_len = len(hearts)
                pre_baked_bytes = []

                for heart in hearts:
                    base_text = f"# {user_text} - ({heart})"
                    spaced_text = base_text.replace(" ", " \u200B")
                    char_len = len(spaced_text)

                    if char_len > 1995:
                        return await safe_send_once("❌ Base text is too long for Discord's 2000-character limit.")

                    multiplier = max(1, 1995 // (char_len + 2))
                    final_content = "\n\n".join([spaced_text] * multiplier)[:1995]
                    pre_baked_bytes.append(_j_dumps({"content": final_content}))

                _cs_tasks = globals().setdefault("spam_tasks", {})
                if "global_last_log" not in globals() or globals()["global_last_log"] is None:
                    globals()["global_last_log"] = 0.0
                _cs_swarm = globals().get("ACTIVE_SWARM") or [bot_id]

                current_swarm_size = max(1, len(_cs_swarm))
                try:
                    my_math_id = _cs_swarm.index(bot_id)
                except ValueError:
                    my_math_id = bot_id % current_swarm_size

                base_pace = delay if delay > 0 else 0.25
                perfect_stagger = min((base_pace / float(current_swarm_size)) * my_math_id, 30.0)

                clean_token = bot_token.decode("utf-8") if isinstance(bot_token, bytes) else str(bot_token)
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = clean_token
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(bot_http, "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                # Ensure session exists right away (auto-rebuilds cleanly after ^lock -> ^unlock)
                self.ensure_raw_session()

                # 2. Core HTTP burst engine (self-healing session, full socket drain, side-by-side safe)
                async def custom_loop():
                    color_index = bot_id % local_len
                    target_url = f"https://discord.com/api/v9/channels/{channel_id}/messages"
                    req_timeout = aiohttp.ClientTimeout(total=10.0)
                    backoff = 0.2
                    burst_start = time.monotonic()

                    try:
                        if perfect_stagger > 0:
                            await asyncio.sleep(perfect_stagger)
                        burst_start = time.monotonic()

                        while True:
                            if globals().get("SWARM_LOCKED"):
                                break

                            raw_packet = pre_baked_bytes[color_index]
                            color_index = (color_index + 1) % local_len

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.post(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as response:
                                    status = response.status
                                    body_bytes = await response.read()

                                    if 200 <= status < 300:
                                        backoff = 0.2

                                        # Respect per-channel bucket reset proactively to cut avoidable 429s
                                        rem = response.headers.get("X-RateLimit-Remaining")
                                        reset_after = response.headers.get("X-RateLimit-Reset-After")
                                        bucket_wait = 0.0
                                        if rem == "0" and reset_after:
                                            try:
                                                bucket_wait = max(0.0, float(reset_after))
                                            except ValueError:
                                                bucket_wait = 0.0

                                        if delay <= 0:
                                            # OP Burst Mechanic: 5s max-speed sprint -> 3-5s randomized ghost rest
                                            if time.monotonic() - burst_start >= 5.0:
                                                await asyncio.sleep(max(bucket_wait, random.uniform(3.0, 5.0)))
                                                burst_start = time.monotonic()
                                            elif bucket_wait > 0:
                                                await asyncio.sleep(bucket_wait)
                                            else:
                                                await asyncio.sleep(0)
                                        else:
                                            await asyncio.sleep(max(delay, bucket_wait))

                                    elif status == 429:
                                        backoff = 0.2
                                        retry_after = 1.0
                                        try:
                                            rate_data = _j_loads(body_bytes)
                                            if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                                retry_after = float(rate_data["retry_after"])
                                        except Exception:
                                            hdr = response.headers.get("Retry-After")
                                            if hdr:
                                                try:
                                                    retry_after = float(hdr)
                                                except ValueError:
                                                    retry_after = 1.0

                                        now_m = time.monotonic()
                                        if now_m - globals().get("global_last_log", 0.0) > 60.0:
                                            print(f"⚠️ [{bot_name}] CS Rate Limit. Backing off {retry_after:.2f}s.", flush=True)
                                            globals()["global_last_log"] = now_m

                                        await asyncio.sleep(max(0.2, retry_after) + 0.05)
                                        burst_start = time.monotonic()

                                    elif 400 <= status < 500:
                                        err_preview = body_bytes.decode("utf-8", errors="ignore")[:150]
                                        print(f"❌ [{bot_name}] CS Fatal API Error {status}: {err_preview}", flush=True)
                                        break

                                    elif status >= 500:
                                        print(f"⚠️ [{bot_name}] Discord Server Error {status}. Retrying in {backoff:.1f}s...", flush=True)
                                        await asyncio.sleep(backoff)
                                        backoff = min(backoff * 2.0, 10.0)
                                        burst_start = time.monotonic()

                                    else:
                                        await asyncio.sleep(max(0.2, delay))

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                                print(f"⚠️ [{bot_name}] CS Network/Timeout: {e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                burst_start = time.monotonic()
                            except Exception as inner_e:
                                print(f"⚠️ [{bot_name}] CS Unexpected Loop Error: {inner_e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                burst_start = time.monotonic()

                    except asyncio.CancelledError:
                        return
                    except Exception as critical_e:
                        print(f"❌ [{bot_name}] CS Critical Crash: {critical_e}", flush=True)
                    finally:
                        # Cleanly remove ONLY this finished task (preserves all side-by-side tasks)
                        cur_task = asyncio.current_task()
                        ch_list = _cs_tasks.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _cs_tasks.pop(channel_id, None)

                # Unique per-bot + per-message task name: supports side-by-side stacking AND ^unspam/^lock cleanup
                unique_task_name = f"spam_{channel_id}_cs_{bot_id}_{message.id}"
                task = asyncio.create_task(custom_loop(), name=unique_task_name)

                if channel_id not in _cs_tasks or not isinstance(_cs_tasks[channel_id], list):
                    _cs_tasks[channel_id] = []
                _cs_tasks[channel_id].append(task)

                await safe_send_once(
                    f"🌌 **UNIVERSAL SPEEDS ATTAINED.** Hyper-Engine Online (Side-by-Side): `{user_text}` (`{delay}s`)"
                )

            except Exception as outer_e:
                try:
                    await message.channel.send(f"❌ **{self.user.name}** Critical Setup Error: `{outer_e}`")
                except Exception:
                    pass
        
 
        elif command in ["fs", "forwardspam"]:
            # Usage: ^fs <text> <delay>  OR  ^fs @bot <text> <delay>
            if message.mentions and self.user not in message.mentions:
                return

            if len(parts) < 3:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}fs <text> <delay>`"
                )

            try:
                # Strip any @bot mentions from the spam text
                raw_mid = " ".join(parts[1:-1])
                for _m in message.mentions:
                    raw_mid = raw_mid.replace(f"<@{_m.id}>", "").replace(f"<@!{_m.id}>", "")
                user_text = raw_mid.strip()

                if not user_text:
                    return await message.channel.send(f"❌ **{self.user.name}** Text cannot be empty.")

                try:
                    delay = float(parts[-1])
                    if math.isnan(delay) or math.isinf(delay) or delay < 0 or delay > 60:
                        return await message.channel.send(
                            f"❌ **{self.user.name}** Delay must be between `0` and `60` seconds."
                        )
                except ValueError:
                    return await message.channel.send(f"❌ **{self.user.name}** Delay must be a valid number.")

                emojis = ["💀", "👑", "⚡", "🔥", "🔪", "🗡️", "⚔", "🩸", "☠️", "🔱"]

                forward_styles = [
                    "👑 **【 F O R B 1 D   K I N G   M A J E S T Y 】** 👑\n> ⚡ *HEIR TO THE THRONE OF ABSOLUTE TERROR*\n> ☠️ `{user_text} ({chosen_emoji})`",
                    "⚔ **【 F O R B 1 D   K I N G   R U L E 】** ⚔️\n> 🩸 *BOW DOWN TO THE KING OF KINGS*\n> 👑 `{user_text} ({chosen_emoji})`",
                    "🔥 **【 F O R B 1 D   K I N G   D E C R E E 】** 🔥\n> 🔱 *THE SUPREME RULER HAS SPOKEN*\n> 💀 `{user_text} ({chosen_emoji})`"
                ]

                # 1. Pre-render payloads once (enforces Discord's 2000-char / UTF-16 ceiling cleanly)
                base_payloads = []
                for style in forward_styles:
                    for emoji in emojis:
                        base_text = style.replace("{user_text}", user_text).replace("{chosen_emoji}", emoji)
                        utf16_len = (len(base_text.encode("utf-16-le")) // 2) + 2
                        multiplier = max(1, 1988 // max(1, utf16_len))
                        wall_of_text = "\n\n".join([base_text] * multiplier)

                        b_wall = wall_of_text.encode("utf-16-le")
                        if len(b_wall) > 3980:
                            wall_of_text = b_wall[:3980].decode("utf-16-le", "ignore")
                        if len(wall_of_text) > 1990:
                            wall_of_text = wall_of_text[:1990]

                        base_payloads.append(wall_of_text)

                _fs_tasks = globals().setdefault("spam_tasks", {})
                _fs_swarm = globals().get("ACTIVE_SWARM") or [self.user.id]
                channel_id = message.channel.id

                # 2. Per-bot task dedup (prevents swarm bots from cancelling each other!)
                unique_fs_name = f"spam_{channel_id}_fs_{self.user.id}"
                for _t in asyncio.all_tasks():
                    if _t.get_name() == unique_fs_name and not _t.done():
                        _t.cancel()

                if channel_id not in _fs_tasks or not isinstance(_fs_tasks[channel_id], list):
                    _fs_tasks[channel_id] = []
                else:
                    _fs_tasks[channel_id] = [t for t in _fs_tasks[channel_id] if hasattr(t, "done") and not t.done()]

                # Authentic client headers (matches session fingerprint)
                ultra_headers = BROWSER_HEADERS.copy()
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                async def forward_loop():
                    perf_counter = time.perf_counter
                    target_url = f"https://discord.com/api/v10/channels/{channel_id}/messages"

                    current_swarm_size = max(1, len(_fs_swarm))
                    try:
                        my_math_id = _fs_swarm.index(self.user.id)
                    except ValueError:
                        my_math_id = 0

                    step = max(delay, 0.05)
                    perfect_stagger = (step / float(current_swarm_size)) * my_math_id

                    next_fire = perf_counter() + perfect_stagger
                    bot_global_pause = 0.0
                    fatal_error = False

                    # Bounded pipeline (max 5 concurrent HTTP requests — zero unbounded task pileup)
                    sem = asyncio.Semaphore(5)
                    pending_reqs = set()
                    req_timeout = aiohttp.ClientTimeout(total=8.0)

                    async def fire_request(raw_body):
                        nonlocal next_fire, bot_global_pause, fatal_error
                        try:
                            if fatal_error or globals().get("SWARM_LOCKED"):
                                return
                            sess = self.ensure_raw_session()
                            async with sess.post(
                                target_url,
                                data=raw_body,
                                headers=ultra_headers,
                                timeout=req_timeout,
                            ) as response:
                                # CRITICAL: Always drain body so aiohttp reuses the hot keep-alive TLS socket
                                body_bytes = await response.read()
                                status = response.status

                                if 200 <= status < 300:
                                    rem = response.headers.get("X-RateLimit-Remaining")
                                    if rem == "0":
                                        reset = response.headers.get("X-RateLimit-Reset-After")
                                        if reset:
                                            try:
                                                next_fire = max(next_fire, perf_counter() + float(reset))
                                            except ValueError:
                                                pass

                                elif status == 429:
                                    retry = 1.0
                                    is_global = response.headers.get("X-RateLimit-Global", "false").lower() == "true"
                                    reset_after = response.headers.get("X-RateLimit-Reset-After")
                                    if reset_after:
                                        try:
                                            retry = float(reset_after)
                                        except ValueError:
                                            retry = 1.0
                                    else:
                                        try:
                                            rate_data = _j_loads(body_bytes)
                                            retry = float(rate_data.get("retry_after", 1.0))
                                            is_global = is_global or bool(rate_data.get("global", False))
                                        except Exception:
                                            retry = 1.0

                                    if retry > 120.0:
                                        fatal_error = True
                                        return

                                    if is_global:
                                        bot_global_pause = max(bot_global_pause, perf_counter() + retry + 0.05)
                                    else:
                                        next_fire = max(next_fire, perf_counter() + retry + 0.02)

                                elif status in (400, 401, 403, 404):
                                    # Token safety: halt immediately on kicked/deleted/invalid channel
                                    fatal_error = True

                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            pass
                        finally:
                            sem.release()

                    payload_idx = my_math_id % len(base_payloads)
                    num_payloads = len(base_payloads)

                    try:
                        while not fatal_error:
                            if globals().get("SWARM_LOCKED"):
                                return

                            now = perf_counter()
                            if now < bot_global_pause:
                                await asyncio.sleep(bot_global_pause - now)
                                next_fire = max(next_fire, perf_counter() + step)
                                continue

                            sleep_amount = next_fire - now
                            if sleep_amount > 0:
                                await asyncio.sleep(sleep_amount)
                            else:
                                next_fire = now

                            next_fire += step * random.uniform(0.95, 1.05)

                            # Acquire pipeline slot BEFORE creating task (prevents RAM leak on slow networks)
                            await sem.acquire()
                            if fatal_error or globals().get("SWARM_LOCKED"):
                                sem.release()
                                return

                            raw_body = _j_dumps({
                                "content": base_payloads[payload_idx],
                                "nonce": secrets.token_hex(8),
                            })
                            payload_idx = (payload_idx + 1) % num_payloads

                            req_task = asyncio.create_task(fire_request(raw_body))
                            pending_reqs.add(req_task)
                            req_task.add_done_callback(pending_reqs.discard)

                    except asyncio.CancelledError:
                        return
                    finally:
                        # Instantly kill all in-flight child requests (zero ghost messages after ^unfs)
                        for _rt in list(pending_reqs):
                            if not _rt.done():
                                _rt.cancel()
                        pending_reqs.clear()

                        # Prune dead reference from global registry
                        cur_task = asyncio.current_task()
                        ch_list = _fs_tasks.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)

                task = asyncio.create_task(forward_loop(), name=unique_fs_name)
                _fs_tasks[channel_id].append(task)

                if message.mentions or (not _fs_swarm or self.user.id == _fs_swarm[0]):
                    await message.channel.send(
                        f"📦 **FORB1D🔥 SOVEREIGN FORWARD ENGINE ONLINE.** (`{delay}s` pace | Pipelined)"
                    )

            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Forward Spam Error: `{e}`")

        elif command in ["unfs", "unforwardspam"]:
            # Usage: ^unfs (all bots in this channel) OR ^unfs @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]

            if not isinstance(message.channel, discord.DMChannel) and (message.mentions or is_leader):
                try:
                    await message.delete()
                except Exception:
                    pass

            # Only cancel THIS bot's forward-spam tasks (leaves other bots' feedback & ^rs/^cs untouched)
            my_fs_name = f"spam_{channel_id}_fs_{self.user.id}"
            killed_count = 0

            for task in asyncio.all_tasks():
                t_name = task.get_name()
                if (
                    t_name == my_fs_name
                    or t_name.startswith(f"spam_{channel_id}_fs_{self.user.id}_")
                    or (is_leader and t_name == f"forward_{channel_id}")
                ):
                    if not task.done():
                        task.cancel()
                        killed_count += 1

            # Clean only cancelled/done tasks from spam_tasks[channel_id] (never wipes active ^rs/^cs tasks)
            _reg_tasks = globals().get("spam_tasks", {})
            if channel_id in _reg_tasks and isinstance(_reg_tasks[channel_id], list):
                _reg_tasks[channel_id] = [
                    t for t in _reg_tasks[channel_id]
                    if hasattr(t, "done") and not t.done()
                ]
                if not _reg_tasks[channel_id]:
                    _reg_tasks.pop(channel_id, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.15)

            if killed_count > 0:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated forward spam here."
                )
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active forward spam in this channel."
                )



        elif command == "unspam":
            # Usage: ^unspam (all bots in this channel)  OR  ^unspam @bot (precision stop)
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            cid = str(channel_id)
            uid = str(self.user.id)
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _unspam_killed = globals().setdefault("_UNSPAM_KILLED", set())

            cur_task = asyncio.current_task()
            to_cancel = []

            # Each bot cancels ONLY its own live spam tasks in this channel (prevents Bot #1 stealing kills from Bots #2–#19)
            for task in asyncio.all_tasks():
                if task is cur_task or task.done():
                    continue
                t_name = task.get_name()
                is_mine = (
                    t_name.startswith((f"spam_{cid}_", f"roast_{cid}_", f"cms_{cid}_", f"forward_{cid}_"))
                    and (f"_{uid}_" in t_name or t_name.endswith(f"_{uid}"))
                )
                is_legacy = (
                    is_leader
                    and not mentioned_bots
                    and t_name in (f"spam_{cid}", f"roast_{cid}", f"cms_{cid}", f"forward_{cid}")
                )
                if is_mine or is_legacy:
                    task.cancel()
                    to_cancel.append(task)

            # Wait for cancelled tasks to finish their finally: blocks cleanly (zero ghost messages)
            if to_cancel:
                await asyncio.gather(*to_cancel, return_exceptions=True)

            killed_count = len(to_cancel)
            if killed_count > 0:
                _unspam_killed.add(message.id)
                if len(_unspam_killed) > 300:
                    _unspam_killed.clear()

            # Surgically prune only finished tasks from spam_tasks[channel_id] (preserves other bots' live loops on @bot stop)
            _spam_reg = globals().get("spam_tasks", {})
            if channel_id in _spam_reg and isinstance(_spam_reg[channel_id], list):
                _spam_reg[channel_id] = [
                    t for t in _spam_reg[channel_id]
                    if hasattr(t, "done") and not t.done()
                ]
                if not _spam_reg[channel_id]:
                    _spam_reg.pop(channel_id, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 12) * 0.25)

            try:
                if killed_count > 0:
                    await message.channel.send(
                        f"🛑 FORB1D🔥 **{self.user.name}** terminated `{killed_count}` active spam loop(s) here."
                    )
                elif mentioned_bots:
                    await message.channel.send(
                        f"⚠️ **{self.user.name}** found no active spam in this channel."
                    )
                elif is_leader:
                    # Brief wait so slower co-nodes register kills before reporting "none active"
                    await asyncio.sleep(0.5)
                    if message.id not in _unspam_killed:
                        await message.channel.send(
                            "⚠️ **FORB1D🔥** No active spam loops running in this channel."
                        )
            except Exception:
                pass

        elif command == "serverjoin":
            # Usage: ^serverjoin <link|code>  OR  ^serverjoin @bot <link|code>
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            _sj_seen = globals().setdefault("_SERVERJOIN_MSG_SEEN", set())
            _sj_bad = globals().setdefault("_SERVERJOIN_BAD_INVITES", {})

            async def safe_send_once(text_content):
                if message.id in _sj_seen:
                    return
                _sj_seen.add(message.id)
                if len(_sj_seen) > 300:
                    _sj_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip mentions & angle brackets so both `@bot <link>` and `<link> @bot` work cleanly
            mention_tokens = {f"<@{m.id}>" for m in message.mentions} | {f"<@!{m.id}>" for m in message.mentions}
            clean_args = [tok.strip("<>") for tok in parts[1:] if tok not in mention_tokens]

            if not clean_args:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}serverjoin <link|code>` or `{PREFIX}serverjoin @bot <link|code>`"
                )

            invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
            match = re.search(invite_pattern, message.content)
            if match:
                invite_code = match.group(1)
            else:
                invite_code = clean_args[-1].split("?")[0].rstrip("/").split("/")[-1].strip()

            if not invite_code or not re.fullmatch(r"[a-zA-Z0-9-]+", invite_code):
                return await safe_send_once("❌ Error: Could not extract a valid invite code.")

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]

            if mentioned_bots:
                try:
                    b_idx = mentioned_bots.index(self.user)
                except ValueError:
                    b_idx = 0
                stagger = (b_idx * 1.2) + random.uniform(0.2, 0.7)
            else:
                # Safe wave stagger across the full swarm (prevents simultaneous join anti-spam flags)
                stagger = (my_idx * 1.6) + random.uniform(0.4, 1.2)

            print(f"[{self.user.name}] Engaging infiltration protocol ({invite_code}). Stagger: {stagger:.2f}s...", flush=True)

            async def join_server():
                cache_key = (message.id, invite_code)
                try:
                    await asyncio.sleep(stagger)
                    if globals().get("SWARM_LOCKED") or self.is_closed():
                        return

                    # Abort silently if an earlier node already confirmed the invite is dead or a Group Chat
                    if cache_key in _sj_bad:
                        return

                    invite = await self.fetch_invite(invite_code)

                    # Guard against Group Chat invites
                    if invite.guild is None:
                        if len(_sj_bad) > 100:
                            _sj_bad.clear()
                        _sj_bad[cache_key] = "GC"
                        return await safe_send_once(
                            f"❌ Error: `{invite_code}` is a Group Chat invite, not a server! Use `{PREFIX}gcjoin` instead."
                        )

                    guild_name = getattr(invite.guild, "name", invite_code)

                    # Skip accept() if already inside the server (avoids pointless API calls & captcha triggers)
                    if self.get_guild(invite.guild.id) is not None:
                        print(f"ℹ️ [{self.user.name}] Already inside {guild_name} ({invite.guild.id}).", flush=True)
                        if mentioned_bots:
                            try:
                                await message.channel.send(
                                    f"ℹ️ **{self.user.name}** is already inside `{guild_name}`."
                                )
                            except Exception:
                                pass
                        return

                    await invite.accept()
                    print(f"✅ [{self.user.name}] Successfully joined {guild_name} ({invite_code})", flush=True)
                    try:
                        await message.channel.send(
                            f"✅ FORB1D🔥 **{self.user.name}** infiltrated `{guild_name}` (`{invite_code}`)"
                        )
                    except Exception:
                        pass

                except asyncio.CancelledError:
                    return
                except discord.NotFound:
                    if len(_sj_bad) > 100:
                        _sj_bad.clear()
                    _sj_bad[cache_key] = "INVALID"
                    await safe_send_once(
                        f"❌ Error: Invite `{invite_code}` is invalid or expired."
                    )
                except discord.HTTPException as e:
                    err_low = str(e).lower()
                    if "captcha" in err_low:
                        reason = "Captcha required (stopped for token safety)"
                    elif "maximum number of guilds" in err_low:
                        reason = "Server limit reached (100/200 cap)"
                    elif e.status == 429:
                        reason = "Rate-limited on joins (slow down)"
                    elif e.status == 401:
                        reason = "Token unauthorized (401)"
                    else:
                        reason = str(e)[:120]
                    print(f"❌ [{self.user.name}] Join failed: {reason}", flush=True)
                    try:
                        await message.channel.send(f"❌ Breach failed for **{self.user.name}**: `{reason}`")
                    except Exception:
                        pass
                except Exception as e:
                    print(f"❌ [{self.user.name}] Join failed: {e}", flush=True)
                    try:
                        await message.channel.send(f"❌ Breach failed for **{self.user.name}**: `{e}`")
                    except Exception:
                        pass

            asyncio.create_task(join_server(), name=f"serverjoin_{self.user.id}_{message.id}")
        elif command == "serverleave":
            # Usage: ^serverleave <invite|server_id|here>  OR  ^serverleave @bot <invite|server_id|here>
            if message.mentions and self.user not in message.mentions:
                return

            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            _sl_seen = globals().setdefault("_SERVERLEAVE_MSG_SEEN", set())
            _sl_matched = globals().setdefault("_SERVERLEAVE_MATCHED", set())
            _sl_cache = globals().setdefault("_SERVERLEAVE_RESOLVE_CACHE", {})

            async def safe_send_once(text_content):
                if message.id in _sl_seen:
                    return
                _sl_seen.add(message.id)
                if len(_sl_seen) > 300:
                    _sl_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip mentions so both `^serverleave @bot <link>` and `^serverleave <link> @bot` work
            mention_tokens = {f"<@{m.id}>" for m in message.mentions} | {f"<@!{m.id}>" for m in message.mentions}
            clean_args = [tok.strip("<>") for tok in parts[1:] if tok not in mention_tokens]

            if not clean_args:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}serverleave <link|server_id|here>` or `{PREFIX}serverleave @bot <link|server_id|here>`"
                )

            raw_target = clean_args[-1]
            direct_guild_id = None
            invite_code = None

            if raw_target.lower() == "here":
                if message.guild is None:
                    return await safe_send_once(
                        f"❌ Error: This channel is not a server. Use `{PREFIX}gcleave` for Group Chats."
                    )
                direct_guild_id = message.guild.id
            elif raw_target.isdigit() and len(raw_target) >= 17:
                direct_guild_id = int(raw_target)
            else:
                invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
                match = re.search(invite_pattern, message.content)
                if match:
                    invite_code = match.group(1)
                else:
                    invite_code = raw_target.split("?")[0].rstrip("/").split("/")[-1].strip()

                if not invite_code:
                    return await safe_send_once("❌ Error: Could not extract a valid invite code or server ID.")

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]

            stagger = (
                random.uniform(0.2, 0.8)
                if message.mentions
                else ((my_idx % 12) * 0.85 + random.uniform(0.15, 0.55))
            )

            async def leave_server():
                try:
                    await asyncio.sleep(stagger)
                    if globals().get("SWARM_LOCKED") or self.is_closed():
                        return

                    guild_id = direct_guild_id

                    # Resolve invite ONCE across the whole swarm via shared cache (saves N-1 API calls)
                    if guild_id is None:
                        cache_key = (message.id, invite_code)
                        if cache_key in _sl_cache:
                            cached = _sl_cache[cache_key]
                            if cached == "NOT_GUILD":
                                return
                            if cached == "INVALID":
                                return
                            guild_id = cached
                        else:
                            try:
                                invite = await self.fetch_invite(invite_code)
                                if invite.guild is None:
                                    if len(_sl_cache) > 100:
                                        _sl_cache.clear()
                                    _sl_cache[cache_key] = "NOT_GUILD"
                                    return await safe_send_once(
                                        f"❌ Error: That is a Group Chat invite, not a server! Use `{PREFIX}gcleave` instead."
                                    )
                                guild_id = invite.guild.id
                                if len(_sl_cache) > 100:
                                    _sl_cache.clear()
                                _sl_cache[cache_key] = guild_id
                            except discord.NotFound:
                                if len(_sl_cache) > 100:
                                    _sl_cache.clear()
                                _sl_cache[cache_key] = "INVALID"
                                return await safe_send_once(
                                    f"❌ Error: Invite `{invite_code}` is invalid or expired. Pass the raw Server ID instead."
                                )
                            except Exception as e:
                                return await safe_send_once(f"❌ Failed to resolve invite `{invite_code}`: `{e}`")

                    guild_to_leave = self.get_guild(guild_id)
                    if guild_to_leave is None:
                        print(f"⚠️ [{self.user.name}] Aborted: Not in guild {guild_id}", flush=True)
                        if message.mentions:
                            try:
                                await message.channel.send(f"⚠️ **{self.user.name}** is not in that server.")
                            except Exception:
                                pass
                        elif is_leader:
                            await asyncio.sleep(1.5)
                            if message.id not in _sl_matched:
                                await safe_send_once("⚠️ **FORB1D🔥** No active swarm node is inside that server.")
                        return

                    if getattr(guild_to_leave, "owner_id", None) == self.user.id:
                        try:
                            await message.channel.send(
                                f"⚠️ **{self.user.name}** owns `{guild_to_leave.name}` — Discord blocks owners from leaving without transferring ownership."
                            )
                        except Exception:
                            pass
                        return

                    _sl_matched.add(message.id)
                    if len(_sl_matched) > 300:
                        _sl_matched.clear()

                    guild_name = guild_to_leave.name
                    leaving_current_guild = message.guild is not None and message.guild.id == guild_to_leave.id

                    # CRITICAL: If command was run INSIDE the target server, announce BEFORE leaving (otherwise Discord returns 403/404)
                    if leaving_current_guild:
                        try:
                            await message.channel.send(
                                f"✅ FORB1D🔥 **{self.user.name}** extracting from: `{guild_name}`"
                            )
                            await asyncio.sleep(0.35)
                        except Exception:
                            pass

                    await guild_to_leave.leave()
                    print(f"✅ [{self.user.name}] Successfully extracted from {guild_name} ({guild_id})", flush=True)

                    if not leaving_current_guild:
                        try:
                            await message.channel.send(
                                f"✅ FORB1D🔥 **{self.user.name}** extracted from: `{guild_name}`"
                            )
                        except Exception:
                            pass

                except asyncio.CancelledError:
                    return
                except Exception as e:
                    print(f"❌ [{self.user.name}] Extraction failed: {e}", flush=True)
                    try:
                        await message.channel.send(f"❌ Extraction failed for **{self.user.name}**: `{e}`")
                    except Exception:
                        pass

            asyncio.create_task(leave_server(), name=f"serverleave_{self.user.id}_{message.id}")

        elif command == "autoreact":
            # Usage: ^autoreact @user1 @user2 💀  |  ^autoreact 💀 @user  |  ^autoreact list
            # Atomic per-message dedup: exact 1-bot update & 1 clean reply (works even if Bot #0 isn't in this GC)
            _seen = globals().setdefault("_AUTOREACT_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            # Quick viewer: ^autoreact list
            if len(parts) == 2 and parts[1].lower() == "list":
                if not AUTO_REACT_TARGETS:
                    return await message.channel.send("⚠️ **FORB1D🔥** No Auto-React targets currently armed.")
                lines = [f"> 🎯 <@{uid}> ➔ {emj}" for uid, emj in list(AUTO_REACT_TARGETS.items())[:25]]
                return await message.channel.send(
                    f"⚡ **FORB1D🔥 ARMED AUTO-REACT TARGETS ({len(AUTO_REACT_TARGETS)})**\n" + "\n".join(lines)
                )

            if not message.mentions or len(parts) < 3:
                return await message.channel.send(
                    f"❌ Usage: `{PREFIX}autoreact @user <emoji>` | `{PREFIX}autoreact @u1 @u2 <emoji>` | `{PREFIX}autoreact list`"
                )

            # Separate non-mention tokens so both `^autoreact @user 💀` and `^autoreact 💀 @user` work cleanly
            mention_tokens = {f"<@{m.id}>" for m in message.mentions} | {f"<@!{m.id}>" for m in message.mentions}
            non_mention_tokens = [tok for tok in parts[1:] if tok not in mention_tokens]

            if not non_mention_tokens:
                return await message.channel.send(
                    f"❌ Error: Missing emoji! Usage: `{PREFIX}autoreact @user <emoji>`"
                )

            chosen_emoji = non_mention_tokens[-1].strip()
            is_custom_emoji = bool(re.fullmatch(r"<a?:[a-zA-Z0-9_]{2,32}:\d{15,22}>", chosen_emoji))
            is_unicode_emoji = (not chosen_emoji.isascii()) and len(chosen_emoji) <= 32

            if not (is_custom_emoji or is_unicode_emoji):
                return await message.channel.send(
                    f"❌ Error: `{chosen_emoji[:30]}` is not a valid Unicode or Discord custom emoji."
                )

            # Deduplicate targets & block targeting own swarm bots (prevents massive 429 reaction storms during spam)
            swarm_ids = set(ACTIVE_SWARM) | {self.user.id}
            seen_targets = set()
            added_names = []
            skipped_bots = 0

            for target in message.mentions:
                if target.id in seen_targets:
                    continue
                seen_targets.add(target.id)
                if target.id in swarm_ids:
                    skipped_bots += 1
                    continue
                AUTO_REACT_TARGETS[target.id] = chosen_emoji
                added_names.append(target.name)

            if not added_names:
                return await message.channel.send(
                    "❌ Error: You can't target your own swarm bots with Auto-React."
                )

            skip_note = f" *(ignored {skipped_bots} swarm bot(s))*" if skipped_bots else ""
            try:
                await message.channel.send(
                    f"✅ FORB1D🔥 **Auto-React Locked** (`{len(ACTIVE_SWARM) or 1}` nodes watching)\n"
                    f"> 🎭 Emoji: {chosen_emoji}\n"
                    f"> 🎯 Target(s): `{', '.join(added_names)}`{skip_note}"
                )
            except Exception:
                pass

        elif command == "unautoreact":
            # Usage: ^unautoreact (clears all)  OR  ^unautoreact @user1 @user2 (removes specific targets)
            _seen = globals().setdefault("_AUTOREACT_CMD_SEEN", set())
            if message.id in _seen:
                return
            _seen.add(message.id)
            if len(_seen) > 300:
                _seen.clear()

            if message.mentions:
                seen_targets = set()
                removed_names = []
                for target in message.mentions:
                    if target.id in seen_targets:
                        continue
                    seen_targets.add(target.id)
                    removed = (
                        AUTO_REACT_TARGETS.pop(target.id, None) is not None
                        or AUTO_REACT_TARGETS.pop(str(target.id), None) is not None
                    )
                    if removed:
                        removed_names.append(target.name)

                try:
                    if removed_names:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Auto-React Disengaged** from: `{', '.join(removed_names)}` (`{len(AUTO_REACT_TARGETS)}` remaining)."
                        )
                    else:
                        await message.channel.send("⚠️ None of those users were on the Auto-React list.")
                except Exception:
                    pass
            else:
                count = len(AUTO_REACT_TARGETS)
                AUTO_REACT_TARGETS.clear()
                try:
                    if count > 0:
                        await message.channel.send(
                            f"🛑 FORB1D🔥 **Auto-React Wiped** — removed all `{count}` target(s)."
                        )
                    else:
                        await message.channel.send("⚠️ Auto-React target list is already empty.")
                except Exception:
                    pass

        elif command == "gcnc":
            # Usage: ^gcnc <name> <delay>  OR  ^gcnc @bot <name> <delay>
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            channel_id = message.channel.id
            _gcnc_seen = globals().setdefault("_GCNC_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _gcnc_seen:
                    return
                _gcnc_seen.add(message.id)
                if len(_gcnc_seen) > 300:
                    _gcnc_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            if len(parts) < 3:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}gcnc <name> <delay>` or `{PREFIX}gcnc @bot <name> <delay>` (e.g. `{PREFIX}gcnc testing 1`)"
                )

            if not isinstance(message.channel, discord.GroupChannel):
                return await safe_send_once("❌ FORB1D🔥 Error: This command only works in Group Chats.")

            try:
                # Strip ONLY mentioned swarm bots from the name text
                raw_mid = " ".join(parts[1:-1])
                for _b in mentioned_bots:
                    raw_mid = raw_mid.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
                base_name = " ".join(raw_mid.split())

                if not base_name:
                    return await safe_send_once("❌ Error: GC name text cannot be empty.")

                try:
                    raw_delay = float(parts[-1])
                    if math.isnan(raw_delay) or math.isinf(raw_delay) or raw_delay < 0 or raw_delay > 300:
                        raise ValueError
                    delay = max(raw_delay, 0.05)
                except ValueError:
                    return await safe_send_once("❌ Error: Delay must be a valid number between `0` and `300` (e.g. `1.5`).")

                # Safe JSON helpers (zero local imports)
                def _j_dumps(obj):
                    return orjson.dumps(obj) if orjson else json.dumps(obj).encode("utf-8")

                def _j_loads(raw_bytes):
                    return orjson.loads(raw_bytes) if orjson else json.loads(raw_bytes.decode("utf-8", errors="ignore"))

                emojis = ("💀", "👿", "🔥", "👑", "⚡", "🔱", "💎", "☠️")
                templates = (
                    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {user_text} 】 ﷽﷽﷽﷽﷽﷽",
                    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ ꧅ {user_text} ꧅ 𒐫𒐫𒐫𒐫𒐫𒐫",
                    "{chosen_emoji} 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ☠️ {user_text} ☠️ 𒈙𒈙𒈙𒈙𒈙𒈙",
                    "{chosen_emoji} 𝙁𝙊𝙍𝘽1𝘿 𝙆𝙄𝙉𝙂 ⚡ {user_text} ⚡ ꧅꧅꧅꧅꧅꧅",
                    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 ╳ {user_text} ╳ ﷽𒐫﷽𒐫﷽𒐫",
                    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ 👑 {user_text} 👑 𒈙꧅𒈙꧅𒈙꧅",
                    "{chosen_emoji} 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ░ {user_text} ░ ﷽𒈙﷽𒈙﷽𒈙",
                    "{chosen_emoji} 𝙁𝙊𝙍𝘽1𝘿 𝙆𝙄𝙉𝙂 💥 {user_text} 💥 𒐫꧅𒐫꧅𒐫꧅",
                    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 𒈙 {user_text} 𒈙 ﷽﷽﷽﷽﷽﷽",
                    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ ★ {user_text} ★ ꧅𒐫𒈙꧅𒐫𒈙",
                )

                # 1. Pre-bake the full 40-step (lcm(8, 10)) UTF-8 JSON cycle ONCE (strictly <= 100 chars)
                safe_base = base_name[:65].strip()
                cycle_len = math.lcm(len(emojis), len(templates))
                pre_baked_payloads = [
                    _j_dumps({
                        "name": (
                            templates[i % len(templates)]
                            .replace("{user_text}", safe_base)
                            .replace("{chosen_emoji}", emojis[i % len(emojis)])
                        )[:100]
                    })
                    for i in range(cycle_len)
                ]

                # 2. Per-bot task dedup (prevents stacking duplicate loops & stops swarm bots from colliding)
                task_name = f"gcnc_{channel_id}_{self.user.id}"
                for existing_task in asyncio.all_tasks():
                    if existing_task.get_name() == task_name and not existing_task.done():
                        existing_task.cancel()

                _gcnc_reg = globals().setdefault("gcnc_tasks", {})
                if channel_id not in _gcnc_reg or not isinstance(_gcnc_reg[channel_id], list):
                    _gcnc_reg[channel_id] = []

                # Authentic client headers built once outside the loop
                ultra_headers = dict(globals().get("BROWSER_HEADERS") or {"User-Agent": "Mozilla/5.0"})
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"
                _super_props = getattr(getattr(self, "http", None), "encoded_super_properties", None)
                if _super_props and "X-Super-Properties" not in ultra_headers:
                    ultra_headers["X-Super-Properties"] = _super_props

                # Ensure session is warm immediately (auto-heals after ^lock -> ^unlock)
                self.ensure_raw_session()

                async def gcnc_loop():
                    target_url = f"https://discord.com/api/v9/channels/{channel_id}"
                    req_timeout = aiohttp.ClientTimeout(total=8.0)
                    pool_len = len(pre_baked_payloads)

                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    try:
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = self.user.id % current_swarm_size

                    # Gatling Gun synchronization: evenly spaces bots across the delay window
                    micro_stagger = min(my_math_id * (delay / float(current_swarm_size)), 10.0)
                    idx = my_math_id % pool_len
                    consecutive_429s = 0
                    net_backoff = 0.5

                    try:
                        if micro_stagger > 0:
                            await asyncio.sleep(micro_stagger)

                        while True:
                            if globals().get("SWARM_LOCKED"):
                                return

                            raw_packet = pre_baked_payloads[idx]
                            idx = (idx + 1) % pool_len

                            try:
                                sess = self.ensure_raw_session()
                                async with sess.patch(
                                    target_url,
                                    data=raw_packet,
                                    headers=ultra_headers,
                                    timeout=req_timeout,
                                ) as resp:
                                    # CRITICAL: Always drain body so aiohttp reuses hot TLS keep-alive sockets
                                    body_bytes = await resp.read()
                                    status = resp.status

                                if 200 <= status < 300:
                                    consecutive_429s = 0
                                    net_backoff = 0.5

                                    # Proactively honor bucket reset if remaining hits 0
                                    bucket_wait = 0.0
                                    if resp.headers.get("X-RateLimit-Remaining") == "0":
                                        reset_hdr = resp.headers.get("X-RateLimit-Reset-After")
                                        if reset_hdr:
                                            try:
                                                bucket_wait = max(0.0, float(reset_hdr))
                                            except ValueError:
                                                bucket_wait = 0.0

                                    await asyncio.sleep(max(delay, bucket_wait))

                                elif status == 429:
                                    consecutive_429s += 1
                                    net_backoff = 0.5
                                    retry_after = 1.0
                                    try:
                                        rate_data = _j_loads(body_bytes)
                                        if isinstance(rate_data, dict) and rate_data.get("retry_after") is not None:
                                            retry_after = float(rate_data["retry_after"])
                                    except Exception:
                                        hdr = resp.headers.get("Retry-After")
                                        if hdr:
                                            try:
                                                retry_after = float(hdr)
                                            except ValueError:
                                                retry_after = 1.0

                                    scope = (resp.headers.get("X-RateLimit-Scope") or "").lower()
                                    if scope == "shared":
                                        # Sniper recovery on shared GC lock
                                        pad = 0.05
                                    else:
                                        # Safe capped padding on user/global 429 to protect tokens
                                        pad = min(0.15 * consecutive_429s, 2.5)

                                    await asyncio.sleep(max(0.1, retry_after) + pad)

                                elif status in (400, 401, 403, 404):
                                    # Token safety: halt immediately if kicked, GC deleted, or token invalidated
                                    return

                                elif status >= 500:
                                    await asyncio.sleep(net_backoff)
                                    net_backoff = min(net_backoff * 2.0, 10.0)

                                else:
                                    await asyncio.sleep(0.5)

                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError):
                                await asyncio.sleep(net_backoff)
                                net_backoff = min(net_backoff * 2.0, 10.0)
                            except Exception:
                                await asyncio.sleep(net_backoff)
                                net_backoff = min(net_backoff * 2.0, 10.0)

                    except asyncio.CancelledError:
                        return
                    finally:
                        # Surgically prune ONLY this finished task (preserves active ^cgcnc/^gccall)
                        cur_task = asyncio.current_task()
                        ch_list = _gcnc_reg.get(channel_id)
                        if isinstance(ch_list, list) and cur_task in ch_list:
                            ch_list.remove(cur_task)
                            if not ch_list:
                                _gcnc_reg.pop(channel_id, None)

                task = asyncio.create_task(gcnc_loop(), name=task_name)
                _gcnc_reg[channel_id].append(task)

                if mentioned_bots:
                    await message.channel.send(
                        f"✅ FORB1D🔥 **{self.user.name}** OVERRIDE ENGAGED (`{delay}s`) | Targets: `{safe_base}`"
                    )
                else:
                    await safe_send_once(
                        f"✅ FORB1D🔥 **GCNC OVERRIDE ENGAGED** (`{len(ACTIVE_SWARM) or 1}` nodes | `{delay}s`) | Targets: `{safe_base}`"
                    )

            except Exception as e:
                await safe_send_once(f"❌ **{self.user.name}** Command Error: `{e}`")

        elif command == "ungcnc":
            # Usage: ^ungcnc (all bots here)  OR  ^ungcnc @bot (precision stop)
            if message.mentions and self.user not in message.mentions:
                return

            channel_id = message.channel.id
            is_leader = not ACTIVE_SWARM or self.user.id == ACTIVE_SWARM[0]
            my_task_name = f"gcnc_{channel_id}_{self.user.id}"

            # Each bot cancels ONLY its own gcnc task (fixes Bot #1 stealing kills from Bots #2–#19)
            killed = False
            for task in asyncio.all_tasks():
                t_name = task.get_name()
                if t_name == my_task_name or (is_leader and t_name == f"gcnc_{channel_id}"):
                    if not task.done():
                        task.cancel()
                        killed = True

            # Prune only finished tasks (never wipes active ^cgcnc or ^gccall tasks)
            _gcnc_reg = globals().get("gcnc_tasks", {})
            if channel_id in _gcnc_reg and isinstance(_gcnc_reg[channel_id], list):
                _gcnc_reg[channel_id] = [
                    t for t in _gcnc_reg[channel_id]
                    if hasattr(t, "done") and not t.done()
                ]
                if not _gcnc_reg[channel_id]:
                    _gcnc_reg.pop(channel_id, None)

            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            await asyncio.sleep((my_idx % 8) * 0.2)

            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** terminated GC Name Flasher here."
                )
                print(f"🛑 [{self.user.name}] Stopped gcnc task in GC: {channel_id}", flush=True)
            elif message.mentions or is_leader:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** found no active FORB1D🔥 GC Name Flasher running here."
                )


        elif command == "gcleave":
            # Usage: !gcleave (this GC) | !gcleave @bot (target bot) | !gcleave all (every GC)
            mode = "current"
            if len(parts) > 1:
                if parts[1].lower() == "all":
                    mode = "all"
                elif message.mentions:
                    mode = "targeted"
            
            # Base jitter so the 8 bots don't hit Discord's message endpoint at the exact same ms
            jitter = random.uniform(0.1, 0.6)

            if mode == "targeted":
                # If this specific bot was NOT mentioned, it ignores the command completely
                if self.user not in message.mentions:
                    return
                
                if message.channel.type != discord.ChannelType.group:
                    await asyncio.sleep(jitter)
                    return await message.channel.send(f"❌ **{self.user.name}** Error: This is not a Group Chat.")
                
                # It MUST send the message BEFORE leaving, otherwise Discord blocks the message!
                await asyncio.sleep(jitter)
                await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** is extracting from this GC.")
                
                await asyncio.sleep(0.5) # Wait half a second to ensure the message sent
                await message.channel.leave()
                print(f"✅ [{self.user.name}] Left GC: {message.channel.id}", flush=True)

            elif mode == "current":
                # Standard !gcleave (all bots leave this specific GC)
                if message.channel.type != discord.ChannelType.group:
                    await asyncio.sleep(jitter)
                    return await message.channel.send(f"❌ **{self.user.name}** Error: This is not a Group Chat.")
                
                await asyncio.sleep(jitter)
                await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** is extracting from this GC.")
                
                await asyncio.sleep(0.5)
                await message.channel.leave()
                print(f"✅ [{self.user.name}] Left GC: {message.channel.id}", flush=True)

            elif mode == "all":
                task_name = f"gcleave_{self.user.id}"
                for existing_task in asyncio.all_tasks():
                    if existing_task.get_name() == task_name and not existing_task.done():
                        return await message.channel.send(f"⚠️ **{self.user.name}** is already running mass GC extraction.")

                gcs_to_leave = [ch for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel)]
                current_is_gc = isinstance(message.channel, discord.GroupChannel)
                if current_is_gc:
                    gcs_to_leave = [ch for ch in gcs_to_leave if ch.id != message.channel.id]

                channel_id = message.channel.id

                async def _gcleave_all_runner():
                    leave_count = 0
                    try:
                        for gc_ch in gcs_to_leave:
                            if globals().get("SWARM_LOCKED") or self.is_closed():
                                return
                            while True:
                                if globals().get("SWARM_LOCKED") or self.is_closed():
                                    return
                                try:
                                    await gc_ch.leave()
                                    leave_count += 1
                                    await asyncio.sleep(random.uniform(0.8, 2.0))
                                    break
                                except discord.HTTPException as e:
                                    if e.status == 429:
                                        retry = getattr(e, "retry_after", None)
                                        if retry is None and getattr(e, "response", None) is not None:
                                            retry = e.response.headers.get("Retry-After")
                                        try:
                                            wait_s = max(0.5, float(retry))
                                        except (TypeError, ValueError):
                                            wait_s = 5.0
                                        await asyncio.sleep(wait_s + 0.5)
                                        continue
                                    elif e.status == 401:
                                        return
                                    else:
                                        break
                                except asyncio.CancelledError:
                                    raise
                                except Exception:
                                    break

                        total_left = leave_count + (1 if current_is_gc else 0)
                        try:
                            my_idx = ACTIVE_SWARM.index(self.user.id)
                        except ValueError:
                            my_idx = _bot_slot(self.user.id)[0]
                        await asyncio.sleep(jitter + (my_idx % 8) * 0.6)
                        try:
                            await message.channel.send(
                                f"✅ FORB1D🔥 **{self.user.name}** successfully extracted from `{total_left}` GCs."
                            )
                        except Exception:
                            pass
                        print(f"✅ [{self.user.name}] Mass GC extraction complete ({total_left}).", flush=True)

                        if current_is_gc and not globals().get("SWARM_LOCKED"):
                            await asyncio.sleep(1.0)
                            try:
                                await message.channel.leave()
                            except Exception:
                                pass
                    except asyncio.CancelledError:
                        return
                    finally:
                        cur_t = asyncio.current_task()
                        ch_list = gcnc_tasks.get(channel_id)
                        if isinstance(ch_list, list) and cur_t in ch_list:
                            ch_list.remove(cur_t)
                            if not ch_list:
                                gcnc_tasks.pop(channel_id, None)

                t = asyncio.create_task(_gcleave_all_runner(), name=task_name)
                gcnc_tasks.setdefault(channel_id, []).append(t)

        elif command == "gcleaveall":
            # Usage: ^gcleaveall @bot1 @bot2
            if not message.mentions:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}gcleaveall @bot1 @bot2`"
                )

            # 1. TARGET LOCK: Ignore if this bot wasn't explicitly mentioned
            if self.user not in message.mentions:
                return

            # Prevent duplicate concurrent extractions on the same bot
            task_name = f"gcleaveall_{self.user.id}"
            for existing_task in asyncio.all_tasks():
                if existing_task.get_name() == task_name and not existing_task.done():
                    return await message.channel.send(
                        f"⚠️ **{self.user.name}** Mass GC extraction is already running!"
                    )

            # 2. SNAPSHOT MEMORY SCAN (safe copy so live gateway events never mutate iteration)
            gcs_to_leave = [
                ch for ch in list(self.private_channels)
                if isinstance(ch, discord.GroupChannel)
            ]

            current_is_gc = isinstance(message.channel, discord.GroupChannel)
            if current_is_gc:
                gcs_to_leave = [ch for ch in gcs_to_leave if ch.id != message.channel.id]

            total_target = len(gcs_to_leave) + (1 if current_is_gc else 0)
            if total_target == 0:
                return await message.channel.send(
                    f"⚠️ **{self.user.name}** is not inside any Group Chats."
                )

            channel_id = message.channel.id
            try:
                panel_msg = await message.channel.send(
                    f"`[!] FORB1D🔥 // NODE {self.user.name} INITIATING GHOST PROTOCOL ({total_target} GCs)...`"
                )
            except Exception:
                return

            async def _safe_edit(text):
                try:
                    await panel_msg.edit(content=text)
                except Exception:
                    pass

            # 3. NON-BLOCKING BACKGROUND EXTRACTION TASK (cancellable via ^lock / ^reset)
            async def extract_gcs_loop():
                leave_count = 0
                skipped_count = 0
                last_edit_time = time.monotonic()

                def build_panel(status_text, done_footer=False):
                    lines = [
                        "```yaml",
                        "☢️ FORB1D // MASS EXTRACTION ☢️",
                        "================================",
                        f"[+] Node    : {self.user.name}",
                        f"[💀] Purged : {leave_count} / {total_target} GCs",
                    ]
                    if skipped_count:
                        lines.append(f"[~] Skipped : {skipped_count}")
                    lines.append(f"[!] Status  : {status_text}")
                    lines.append("================================")
                    if done_footer:
                        lines.append("[!] GHOST PROTOCOL COMPLETED.")
                    lines.append("```")
                    return "\n".join(lines)

                try:
                    for gc_ch in gcs_to_leave:
                        if globals().get("SWARM_LOCKED") or self.is_closed():
                            await _safe_edit(build_panel("HALTED // SWARM LOCKED."))
                            return

                        consecutive_net_err = 0
                        while True:
                            if globals().get("SWARM_LOCKED") or self.is_closed():
                                await _safe_edit(build_panel("HALTED // SWARM LOCKED."))
                                return

                            try:
                                await gc_ch.leave()
                                leave_count += 1
                                await asyncio.sleep(random.uniform(0.8, 1.5))
                                break

                            except discord.HTTPException as e:
                                if e.status == 429:
                                    retry = getattr(e, "retry_after", None)
                                    if retry is None and getattr(e, "response", None) is not None:
                                        retry = e.response.headers.get("Retry-After")
                                    try:
                                        wait_s = max(0.5, float(retry))
                                    except (TypeError, ValueError):
                                        wait_s = 5.0

                                    await _safe_edit(build_panel(f"429 COOLDOWN ({wait_s:.1f}s)..."))
                                    await asyncio.sleep(wait_s + random.uniform(0.4, 0.8))
                                    last_edit_time = time.monotonic()
                                    continue

                                elif e.status == 401:
                                    await _safe_edit(build_panel("HALTED // HTTP 401 UNAUTHORIZED"))
                                    return

                                else:
                                    skipped_count += 1
                                    break

                            except asyncio.CancelledError:
                                raise

                            except Exception:
                                consecutive_net_err += 1
                                if consecutive_net_err <= 2:
                                    await asyncio.sleep(2.0)
                                    continue
                                skipped_count += 1
                                break

                        now_m = time.monotonic()
                        if now_m - last_edit_time >= 5.0:
                            await _safe_edit(build_panel("EXTRACTION IN PROGRESS..."))
                            last_edit_time = now_m

                    # Leave the current GC LAST (update panel first so Discord doesn't block the edit)
                    if current_is_gc:
                        leave_count += 1

                    await asyncio.sleep(random.uniform(0.1, 0.6))
                    await _safe_edit(build_panel("SECURE WIPE", done_footer=True))
                    print(
                        f"✅ [{self.user.name}] Targeted mass GC extraction complete ({leave_count}/{total_target}).",
                        flush=True,
                    )

                    if current_is_gc and not globals().get("SWARM_LOCKED"):
                        await asyncio.sleep(1.0)
                        try:
                            await message.channel.leave()
                        except Exception:
                            pass

                except asyncio.CancelledError:
                    await _safe_edit(build_panel("TERMINATED BY USER."))
                    return
                finally:
                    cur_t = asyncio.current_task()
                    ch_list = gcnc_tasks.get(channel_id)
                    if isinstance(ch_list, list) and cur_t in ch_list:
                        ch_list.remove(cur_t)
                        if not ch_list:
                            gcnc_tasks.pop(channel_id, None)

            task = asyncio.create_task(extract_gcs_loop(), name=task_name)
            gcnc_tasks.setdefault(channel_id, []).append(task)
                
        elif command == "stream":
            # Usage: ^stream <text>  |  ^stream @bot <text>  |  ^stream stop  |  ^stream @bot stop
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            _stream_seen = globals().setdefault("_STREAM_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _stream_seen:
                    return
                _stream_seen.add(message.id)
                if len(_stream_seen) > 300:
                    _stream_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip ONLY mentioned swarm bots so clean stream text remains
            raw_text = message.content[len(PREFIX) + len(parts[0]):].strip()
            for _b in mentioned_bots:
                raw_text = raw_text.replace(f"<@{_b.id}>", "").replace(f"<@!{_b.id}>", "")
            stream_text = " ".join(raw_text.split())

            if not stream_text:
                return await safe_send_once(
                    f"❌ Usage: `{PREFIX}stream <text>` | `{PREFIX}stream @bot <text>` | `{PREFIX}stream stop`"
                )

            # Even swarm stagger so multiple nodes don't hit gateway presence updates simultaneously
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if not mentioned_bots:
                await asyncio.sleep((my_idx % 12) * 0.35 + random.uniform(0.05, 0.2))

            if globals().get("SWARM_LOCKED"):
                return

            # Kill any running RGB loop first so it never clashes
            self.stop_rgb_task()

            try:
                node_label = self.user.name if mentioned_bots else f"ALL ({len(ACTIVE_SWARM) or 1} NODES)"

                if stream_text.lower() == "stop":
                    await self.change_presence(status=discord.Status.online, activity=None)
                    self.custom_stream_active = False
                    # Reset tracker so immortal_presence_loop actually restores the default stream
                    self._last_presence_type = None

                    panel = (
                        f"```yaml\n"
                        f"🟣 FORB1D // STREAM CONTROLLER 🟣\n"
                        f"=================================\n"
                        f"[+] Node     : {node_label}\n"
                        f"[+] Action   : TERMINATE STREAM\n"
                        f"[!] Status   : DEFAULT LOOP RESUMED\n"
                        f"=================================\n"
                        f"```"
                    )
                else:
                    # Enforce Discord's 128-character activity name limit
                    clean_stream_text = stream_text[:128]
                    twitch_url = "https://www.twitch.tv/forb1d"
                    activity = discord.Activity(
                        type=discord.ActivityType.streaming,
                        name=clean_stream_text,
                        url=twitch_url,
                    )
                    await self.change_presence(status=discord.Status.online, activity=activity)
                    self.custom_stream_active = True
                    self._last_presence_type = "custom"

                    panel = (
                        f"```yaml\n"
                        f"🟣 FORB1D // STREAM CONTROLLER 🟣\n"
                        f"=================================\n"
                        f"[+] Node     : {node_label}\n"
                        f"[+] Payload  : {clean_stream_text}\n"
                        f"[+] Vector   : TWITCH OVERRIDE\n"
                        f"[!] Status   : LIVE STREAM LOCKED\n"
                        f"=================================\n"
                        f"```"
                    )

                if mentioned_bots:
                    await message.channel.send(panel)
                else:
                    await safe_send_once(panel)

            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Failed to update status: `{e}`")

        elif command == "presence":
            # Usage: ^presence <mode> <text> [gif_url]  |  ^presence @bot <mode> <text>  |  ^presence stop
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            if mentioned_bots and self.user not in mentioned_bots:
                return

            _pres_seen = globals().setdefault("_PRESENCE_MSG_SEEN", set())

            async def safe_send_once(text_content):
                if message.id in _pres_seen:
                    return
                _pres_seen.add(message.id)
                if len(_pres_seen) > 300:
                    _pres_seen.clear()
                try:
                    await message.channel.send(text_content)
                except Exception:
                    pass

            # Strip ONLY mentioned swarm bots so clean positional args remain
            clean_tokens = []
            bot_mention_tokens = {f"<@{b.id}>" for b in mentioned_bots} | {f"<@!{b.id}>" for b in mentioned_bots}
            for tok in parts[1:]:
                if tok not in bot_mention_tokens:
                    clean_tokens.append(tok)

            # 1. BEGINNER-FRIENDLY MENU (instant, sent once — no 19x flood)
            if not clean_tokens:
                help_panel = (
                    f"```yaml\n"
                    f"🎭 FORB1D // PRESENCE CONTROL MENU 🎭\n"
                    f"=======================================\n"
                    f"[1] Rich RPC : {PREFIX}presence gamebox <text> [gif_link]\n"
                    f"[2] Console  : {PREFIX}presence <xbox/ps5> <game_name>\n"
                    f"[3] Activity : {PREFIX}presence <play/listen/watch/compete> <text>\n"
                    f"[4] Status   : {PREFIX}presence <dnd/idle/online/invisible> <text>\n"
                    f"[5] Reset    : {PREFIX}presence stop  (or @bot stop)\n"
                    f"---------------------------------------\n"
                    f"💡 Tip: Use '|' in text for 2 lines! (Ex: FORB1D | TOP 1%)\n"
                    f"=======================================\n"
                    f"```"
                )
                return await safe_send_once(help_panel)

            mode = clean_tokens[0].lower()
            valid_modes = {
                "stop", "gamebox", "xbox", "ps5",
                "play", "listen", "watch", "compete",
                "dnd", "idle", "online", "invisible",
            }
            if mode not in valid_modes:
                return await safe_send_once(
                    f"❌ Unknown mode `{mode}`! Type `{PREFIX}presence` to see the menu."
                )

            # Even swarm stagger (only after validation passes)
            try:
                my_idx = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_idx = _bot_slot(self.user.id)[0]
            if not mentioned_bots:
                await asyncio.sleep((my_idx % 12) * 0.35 + random.uniform(0.05, 0.2))

            if globals().get("SWARM_LOCKED"):
                return

            # Stop any active RGB loop so it never clashes
            self.stop_rgb_task()

            # 2. STOP / RESET MODE (also resets _last_presence_type so immortal_presence_loop actually resumes)
            if mode == "stop":
                self.custom_stream_active = False
                self._last_presence_type = None
                try:
                    await self.change_presence(status=discord.Status.online, activity=None)
                except Exception as e:
                    return await message.channel.send(f"❌ **{self.user.name}** Reset failed: `{e}`")

                if mentioned_bots:
                    return await message.channel.send(
                        f"🛑 **{self.user.name}** presence reset. Default loop resumed."
                    )
                return await safe_send_once(
                    f"🛑 **FORB1D🔥** Presence reset across `{len(ACTIVE_SWARM) or 1}` nodes. Default loop resumed."
                )

            raw_args = clean_tokens[1:] if len(clean_tokens) > 1 else ["FORB1D // OPS"]

            try:
                # 3. RICH PRESENCE MODES (gamebox, xbox, ps5)
                if mode in ("gamebox", "xbox", "ps5"):
                    # Strip <...> BEFORE URL check so suppressed links (<https://...>) work properly
                    last_stripped = raw_args[-1].strip("<>")
                    if last_stripped.startswith(("http://", "https://")):
                        gif_url = last_stripped
                        full_text = " ".join(raw_args[:-1]).strip() or "FORB1D // OPS"
                    else:
                        gif_url = None
                        full_text = " ".join(raw_args).strip() or "FORB1D // OPS"

                    # Support "Title | Subtitle" with '|' and clamp to Discord's 128-char RPC field cap
                    if "|" in full_text:
                        left, right = full_text.split("|", 1)
                        main_title = (left.strip() or "FORB1D // OPS")[:128]
                        sub_state = (right.strip() or "FORB1D // NETWORK")[:128]
                    else:
                        main_title = full_text[:128]
                        sub_state = "FORB1D // NETWORK"

                    rpc_app_id = "363445589247131668"
                    av_url = str(self.user.display_avatar.url).split("?")[0]
                    mp_avatar = (
                        "mp:" + av_url.split("discordapp.com/")[1]
                        if "discordapp.com/" in av_url
                        else None
                    )
                    large_asset = mp_avatar
                    asset_tag = "AVATAR RPC"

                    # Resolve GIF/Image URL once per message (shared embed-proxy cache -> fallback to external-assets API)
                    if gif_url:
                        _asset_cache = globals().setdefault("_RPC_ASSET_CACHE", {})
                        cache_key = (message.id, gif_url)
                        resolved_asset = _asset_cache.get(cache_key)

                        if resolved_asset is None:
                            target = gif_url
                            try:
                                embeds = message.embeds
                                if not embeds:
                                    await asyncio.sleep(0.7)
                                    fresh = await message.channel.fetch_message(message.id)
                                    embeds = fresh.embeds
                                if embeds:
                                    emb = embeds[0]
                                    target = str(
                                        (emb.thumbnail and emb.thumbnail.proxy_url)
                                        or (emb.image and emb.image.proxy_url)
                                        or (emb.video and emb.video.url)
                                        or gif_url
                                    )
                            except Exception:
                                pass

                            if "/external/" in target:
                                ext = target.split("/external/")[1].split("?")[0]
                                if "tenor.com" in ext and ext.endswith(".mp4"):
                                    ext = ext[:-4] + ".gif"
                                resolved_asset = (f"mp:external/{ext}", "ANIMATED GIF")
                            elif "discordapp." in target:
                                parts_cdn = target.split("discordapp.", 1)[1].split("/", 1)
                                if len(parts_cdn) == 2:
                                    resolved_asset = ("mp:" + parts_cdn[1].split("?")[0], "DISCORD GIF")

                            # Fallback to Discord's /external-assets endpoint (handles <link> & direct URLs)
                            if resolved_asset is None:
                                ext_mp = await self.get_rpc_image(rpc_app_id, gif_url)
                                if ext_mp:
                                    resolved_asset = (ext_mp, "EXTERNAL GIF")

                            if resolved_asset is not None:
                                if len(_asset_cache) > 100:
                                    _asset_cache.clear()
                                _asset_cache[cache_key] = resolved_asset

                        if resolved_asset is not None:
                            large_asset, asset_tag = resolved_asset

                    assets = {
                        "large_text": f"NODE // {self.user.name}"[:128],
                        "small_text": "VERIFIED",
                    }
                    if large_asset:
                        assets["large_image"] = large_asset
                    if mp_avatar:
                        assets["small_image"] = mp_avatar

                    now_ms = int(time.time() * 1000)
                    act_data = {
                        "name": main_title,
                        "type": 0,
                        "application_id": rpc_app_id,
                        "details": f"⚡ Node: {self.user.name}"[:128],
                        "state": sub_state,
                        "timestamps": {"start": now_ms},
                        "assets": assets,
                        "buttons": ["FORB1D NETWORK", "SYSTEM OPS"],
                        "metadata": {
                            "button_urls": [
                                "https://www.guns.lol/forbiddenway",
                                "https://forb1dd.netlify.app/",
                            ]
                        },
                    }
                    if mode in ("xbox", "ps5"):
                        act_data["platform"] = mode
                        asset_tag = f"CONSOLE ({mode.upper()})"

                    if not self.ws or not getattr(self.ws, "open", False):
                        raise RuntimeError("Gateway WebSocket is reconnecting")

                    payload = {
                        "op": 3,
                        "d": {
                            "since": now_ms,
                            "activities": [act_data],
                            "status": "online",
                            "afk": False,
                        },
                    }
                    self.custom_stream_active = True
                    self._last_presence_type = "custom"
                    await self.ws.send_as_json(payload)
                    mode_label = f"{mode.upper()} [{asset_tag}]"
                    display_text = main_title

                # 4. CLEAN ACTIVITY & STATUS MODES (play, listen, watch, compete, dnd, idle, online, invisible)
                else:
                    display_text = (" ".join(raw_args).strip() or "FORB1D // OPS")[:128]
                    status_lookup = {
                        "dnd": discord.Status.dnd,
                        "idle": discord.Status.idle,
                        "invisible": discord.Status.invisible,
                        "online": discord.Status.online,
                    }
                    chosen_status = status_lookup.get(mode, discord.Status.online)

                    if mode in ("play", "dnd", "idle", "online", "invisible"):
                        act = discord.Activity(type=discord.ActivityType.playing, name=display_text)
                    elif mode == "listen":
                        act = discord.Activity(type=discord.ActivityType.listening, name=display_text)
                    elif mode == "watch":
                        act = discord.Activity(type=discord.ActivityType.watching, name=display_text)
                    else:
                        act = discord.Activity(type=discord.ActivityType.competing, name=display_text)

                    self.custom_stream_active = True
                    self._last_presence_type = "custom"
                    await self.change_presence(status=chosen_status, activity=act)
                    mode_label = mode.upper()

                # 5. CLEAN CYBERPUNK CONFIRMATION PANEL
                node_label = self.user.name if mentioned_bots else f"ALL ({len(ACTIVE_SWARM) or 1} NODES)"
                panel = (
                    f"```yaml\n"
                    f"🎭 FORB1D // PRESENCE ENGINE 🎭\n"
                    f"=================================\n"
                    f"[+] Node     : {node_label}\n"
                    f"[+] Mode     : {mode_label}\n"
                    f"[+] Payload  : {display_text}\n"
                    f"[!] Status   : LOCKED & ACTIVE\n"
                    f"=================================\n"
                    f"```"
                )
                if mentioned_bots:
                    await message.channel.send(panel)
                else:
                    await safe_send_once(panel)

            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Presence error: `{e}`")

        elif command == "help":
            # STAGGER MATH: All 8 bots respond, staggered by 1 second so Discord doesn't block them!
            stagger = (_bot_slot(self.user.id)[0] * 1.0) + random.uniform(0.1, 0.4)
            await asyncio.sleep(stagger)

            # Stage 1: Infiltration & GC Ops
            help_panel_part1 = textwrap.dedent(f"""```yaml
🔥 FORB1D OPS | MASTER CONTROL (1/2) 🔥
======================================
"Dominate the network. Engineered by FORB1D🔥"

[ 📡 INFILTRATION & EXTRACTION ]
> ^serverjoin <link>    (Swarm joins)
> ^serverjoin @bot      (Precision join)
> ^serverleave <link>   (Swarm leaves)
> ^serverleave @bot     (Precision leave)
> ^ping                 (Live latency)
> ^unping               (Stop latency)
> ^reset                (Refresh Script)

[ 👥 GROUP CHAT OPS ]
> ^gcjoin <link>        (Join GC via Link)
> ^gcnc <name> <delay>  (GC Name Flasher)
> ^sgcncall <text>      (Smart GC Guard)
> ^unsgcncall           (Stop GC Guard)
> ^ungcnc               (Stop flasher)
> ^gcleave              (Leave This GC)
> ^gcleave all          (Leave ALL GCs)
> ^gcleaveall @bot      (All GC Wipe)
> ^gcleave @bot         (Precision Leave)
> ^sgcnc <text> @userx  (Fastest GCNC)
> ^unsgcnc @user        (Remove SGCNC)
> ^gcspamall <text>     (Spam Every GC)
> ^gcncall <text>       (GCNC Every GC)
> ^ungcspamall          (Stop GC Spam)
> ^ungcncall            (Stop All GCNC)
> ^gccall               (Spam Call GC)
> ^ungccall             (Stop Spam Calls)
> ^gccreate @bot @user  (GC Creation)
> ^ungccreate           (Stop Creation)
> ^gcremoveall @users   (Remove From ALL)
> ^cgcnc <txt> <delay>  (Custom Name)
> ^uncgcnc              (Stop Name)

======================================
⚡ Powered by FORB1D🔥 Network ⚡
[ {self.user.name} - System Online ]
```""")

            # Stage 2: Targeting & Presence
            help_panel_part2 = textwrap.dedent(f"""```yaml
🔥 FORB1D OPS | MASTER CONTROL (2/2) 🔥
======================================
[ 🎯 TARGETING & SPAM OPS ]
> ^loud @user           (Loud On User)
> ^unloud               (Stop Loud)
> ^autoreact @user      (Reactors)
> ^unautoreact          (Remove Reactors)
> ^unautoreact @user    (Unlock @user)
> ^rs <text> <delay>    (Roast Spam)
> ^cs <text> <delay>    (Custom Spam)
> ^fs <text> <delay>    (Forward Spam)
> ^sspam <text> @user1  (Fast Smart Spam)
> ^unsspam @user        (Stop Smart Spam)
> ^unspam               (Stop All Spam)
> ^slide @u1 @u2        (Auto Roaster)
> ^unslide @u1 @u2      (Precise Remove)
> ^cms <txt> <delay>    (Custom Spam)
> ^uncms                (Stop CMS)

[ 🎭 FLEX & PRESENCE OPS ]
> ^grant @user          (Grant Access)
> ^ungrant @user        (Revoke Access)
> ^presence <md> <msg>  (Set Status)
> ^stream <text>        (Purple Stream)
> ^stream stop          (Wipe Stream)
> ^rgbstream <txt> <d>  (RGB Stream)
> ^unrgbstream          (Stop RGB)
> ^recon @user          (Acc Info)
> ^purge @bot <amt>     (Del Msgs)
> ^say @bot <text>      (Bot Speak)
> ^quest all            (Swarm Autoplay)
> ^quest @bot           (Precision Quest)
> ^unquest @bot         (Stop Quests)
> ^shutdown             (Kill Switch)
> ^antiratelimit on/off (Rate Limit)
> ^blacklist            (Mute All)
> ^blacklist @user      (Mute User)
> ^unblacklist          (Unmute All)
> ^unblacklist @user    (Unmute User)
> ^play                 (Boot Arcade)
> ^unplay               (Stop Arcade)
> ^lock                 (Lock Swarm)
> ^unlock               (Unlock Swarm)
> ^song @user <music>   (Play Songs)
> ^unsong               (Stop Songs)
> ^cam @user <video>    (Cam Video)
> ^uncam                (Stop Cam)
> ^camvol <0-500>       (Cam Volume)

======================================
⚡ Powered by FORB1D🔥 Network ⚡
[ {self.user.name} - System Online ]
```""")

            try:
                await message.channel.send(help_panel_part1)
                await asyncio.sleep(0.3)
                await message.channel.send(help_panel_part2)
            except Exception as e:
                print(f"❌ [{self.user.name}] Help Panel failed: {e}", flush=True)
       
    async def ram_cleaner_loop(self):
        await self.wait_until_ready()
        unlock_event = get_swarm_unlock_event()

        try:
            _libc = ctypes.CDLL("libc.so.6")
            _libc.malloc_trim.argtypes = [ctypes.c_size_t]
            _libc.malloc_trim.restype = ctypes.c_int
        except Exception:
            _libc = None

        def _trim_linux_ram():
            if _libc is not None:
                try:
                    _libc.malloc_trim(0)
                except Exception:
                    pass

        while not self.is_closed():
            try:
                if globals().get("SWARM_LOCKED"):
                    await unlock_event.wait()
                    continue

                await asyncio.sleep(600)
                if globals().get("SWARM_LOCKED") or self.is_closed():
                    continue

                if ACTIVE_SWARM and self.user.id != ACTIVE_SWARM[0]:
                    continue

                for _reg in (spam_tasks, gcnc_tasks, globals().get("quest_tasks")):
                    if not isinstance(_reg, dict):
                        continue
                    for cid in list(_reg.keys()):
                        entry = _reg.get(cid)
                        if isinstance(entry, list):
                            alive = [t for t in entry if hasattr(t, "done") and not t.done()]
                            if alive:
                                _reg[cid] = alive
                            else:
                                _reg.pop(cid, None)
                        elif not entry or (hasattr(entry, "done") and entry.done()):
                            _reg.pop(cid, None)

                collected = gc.collect()
                _trim_linux_ram()
                print(f"🧹 [Memory Engine] Deep RAM Purge complete. Freed {collected} dead objects.", flush=True)
            except asyncio.CancelledError:
                return
            except Exception as e:
                print(f"⚠️ [Memory Engine] Purge failed: {e}", flush=True)

    async def close(self):
        st = getattr(self, "_sgcncall_state", None)
        self._sgcncall_state = None
        if isinstance(st, dict):
            st["active"] = False
            for _ev_k in ("sched_wake", "work_ready", "sweep_wake"):
                if st.get(_ev_k) is not None:
                    st[_ev_k].set()
            _to_stop = [t for t in list(st.get("tasks", [])) if hasattr(t, "done") and not t.done()]
            for _t in _to_stop:
                _t.cancel()
            if _to_stop:
                try:
                    await asyncio.wait_for(asyncio.gather(*_to_stop, return_exceptions=True), timeout=3.0)
                except Exception:
                    pass
            st.get("tasks", []).clear()
            for _sk in ("session", "owned_session"):
                _sess = st.get(_sk)
                if _sess and not _sess.closed:
                    try:
                        await _sess.close()
                    except Exception:
                        pass
        if self.raw_session and not self.raw_session.closed:
            try:
                await self.raw_session.close()
            except Exception:
                pass
        await super().close()


# 4. Master Engine Initialization
async def main():
    raw_tokens = os.environ.get('BOT_TOKENS')
    if not raw_tokens:
        print("❌ ERROR: No BOT_TOKENS found in Environment Variables!", flush=True)
        return

    token_list = [t.strip() for t in raw_tokens.split(',') if t.strip()]
    global TOTAL_NODES
    TOTAL_NODES = max(1, len(token_list))
    print(f"⚡ Initializing multi-token array with {len(token_list)} targets...", flush=True)

    async def safe_start(token, start_delay, node_num):
        if start_delay > 0:
            await asyncio.sleep(start_delay)
        backoff = 5.0
        while True:
            client = ForbidToken()
            CLIENTS.append(client)
            started_at = time.monotonic()
            try:
                await client.start(token)
                break  # Clean shutdown via client.close()
            except discord.LoginFailure:
                print(f"💀 DEAD TOKEN SKIPPED [Node #{node_num}]: Invalid token", flush=True)
                break
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if time.monotonic() - started_at > 60.0:
                    backoff = 5.0
                print(
                    f"🔁 [Node #{node_num}] Hard disconnect ({type(e).__name__}) — auto-reconnecting in {backoff:.0f}s...",
                    flush=True,
                )
            finally:
                uid = getattr(getattr(client, "user", None), "id", None)
                if uid in ACTIVE_SWARM:
                    ACTIVE_SWARM.remove(uid)
                if client in CLIENTS:
                    CLIENTS.remove(client)
                try:
                    if not client.is_closed():
                        await client.close()
                except Exception:
                    pass
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2.0, 30.0)

    tasks = []
    cumulative_delay = 0.0
    for i, token in enumerate(token_list, start=1):
        tasks.append(asyncio.create_task(safe_start(token, cumulative_delay, i)))
        if i < len(token_list):
            step = 1.5 if FAST_BOOT else (15.0 + random.uniform(1.0, 5.0))
            cumulative_delay += step

    print(f"🚀 Firing {len(tasks)} connections with staggered spacing...", flush=True)
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    keep_alive()
    asyncio.run(main())




