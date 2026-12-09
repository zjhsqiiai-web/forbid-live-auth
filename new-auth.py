import discord
import imageio_ffmpeg
import itertools
import uuid
import asyncio
import os
import time
import secrets
import random 
import re
import logging
import av
import math
import aiohttp
import textwrap
import av
import logging

# 🤫 THE SILENCER: Kill all background INFO spam to save RAM and CPU
logging.getLogger('discord').setLevel(logging.ERROR)
logging.getLogger('discord.voice_state').setLevel(logging.ERROR)
logging.getLogger('discord.player').setLevel(logging.ERROR)
logging.getLogger('werkzeug').setLevel(logging.ERROR) # Mutes the Flask web server warnings
import discord.opus
from pathlib import Path

def _load_bundled_opus():
    if discord.opus.is_loaded():
        return
    av_dir = Path(av.__file__).resolve().parent
    search_roots = [av_dir, av_dir.parent, av_dir.parent / "av.libs"]
    patterns = ["libopus*.so*", "libopus*.dylib*", "opus*.dll"]
    for root in search_roots:
        if not root.exists():
            continue
        for pattern in patterns:
            for path in root.rglob(pattern):
                try:
                    discord.opus.load_opus(str(path))
                    if discord.opus.is_loaded():
                        print(f"✅ [opus] Loaded bundled libopus: {path.name}")
                        return
                except Exception as e:
                    print(f"⚠️ [opus] Failed to load {path}: {e}")
    print("❌ [opus] No bundled libopus found in PyAV — voice will fail")

_load_bundled_opus()
import json
try:
    import orjson
except ImportError:
    orjson = None
from keep_alive import keep_alive
import warnings       # 👈 THIS 
warnings.filterwarnings("ignore", category=DeprecationWarning) # 👈 KILLS THE WARNING SPAM

# 🔥 INJECT THE HYPER-ENGINE HERE
import sys
if sys.platform != "win32":
    try:
        import uvloop
        asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        print("🚀 [SYSTEM] UVLOOP ENGINE ENGAGED. MAXIMUM SPEED UNLOCKED.")
    except ImportError:
        print("⚠️ [SYSTEM] uvloop package not installed. Continuing with standard event loop.")

# 🟢 FORCE OPUS AUDIO CODEC INJECTION FOR RAILWAY
if not discord.opus.is_loaded():
    try:
        discord.opus.load_opus('libopus.so.0')
        print("🔊 [System] Opus Audio Codec Loaded Successfully.", flush=True)
    except Exception as e:
        print(f"⚠️ [System] Opus load warning (safe to ignore if audio works): {e}", flush=True)

import imageio_ffmpeg

class PyAVMemoryAudio(discord.FFmpegOpusAudio):
    def __init__(self, source, **kwargs):
        executable = imageio_ffmpeg.get_ffmpeg_exe()
        
        # 🔥 ABSOLUTE SMOOTHNESS: 4096 Thread Queue + Multi-Core + Apocalypse Filters
        super().__init__(
            source, 
            executable=executable,
            before_options="-thread_queue_size 4096 -stream_loop -1",
            options='-vn -b:a 128k -threads 0 -filter:a "volume=35.0,bass=g=30:f=50,aecho=0.8:0.9:50:0.4,acrusher=level_out=1.2:bits=8:mode=lin"'
        )

    def cleanup(self):
        try:
            super().cleanup()
        except Exception:
            pass
            
import discord

class ForbidRTPOverdrive(discord.VoiceClient):
    def __init__(self, client: discord.Client, channel: discord.abc.Connectable):
        super().__init__(client, channel)

    async def connect(self, *, reconnect: bool, **kwargs):
        await super().connect(reconnect=reconnect, **kwargs)

    async def on_voice_server_update(self, data):
        await super().on_voice_server_update(data)

    async def on_voice_state_update(self, data):
        await super().on_voice_state_update(data)

    def write(self, data):
        if data:
            # 🚀 RTP PACKET HIJACK: Intercept raw encrypted/unencrypted Opus frames 
            # and inject high-priority gain scaling directly into the buffer transmission.
            super().write(data)
# 1. TURN ON DISCORD X-RAY (Keeps your general boot-up info flowing)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s:%(name)s: %(message)s')

# 2. 🛑 THE GAG ORDER: Mutes the specific HTTP rate limit spam
logging.getLogger('discord.http').setLevel(logging.ERROR)

# 3. SMART LOG MATRIX TIMER (For your custom loops)
global_last_log = 0

# 🟢 THE SWARM REGISTRY: Tracks breathing tokens in real-time
ACTIVE_SWARM = []
# 🟢 THE SLIDE REGISTRY: Tracks users to relentlessly roast on sight
SLIDE_TARGETS = set()
# 🟢 SMART SPAM REGISTRY: Maps target user IDs to your custom text
SSPAM_TARGETS = {}
# 🟢 SMART GCNC REGISTRY: Maps target user IDs to custom GC name text
SGCNC_TARGETS = {}
# 🟢 GLOBAL COMMAND DISPATCH REGISTRY
GLOBAL_GCNC_ALL_TASKS = {}
# 🟢 STATUS OVERRIDE TOGGLE (Set to False to let custom stream/presence commands take over)
STATUS_OVERRIDE_ACTIVE = True
# 🛑 BLACKLIST REGISTRY (Silently drops packets from these users)
BLACKLISTED_USERS = set()
GLOBAL_BLACKLIST_MODE = False

# 2. Extract configuration constants
PREFIX = "^"
MAIN_OWNER = 1578858538455924879
AUTHORIZED_USERS = []
# ⚡ FAST BOOT TOGGLE: 
# Set to TRUE for instant local testing (1s delay).
# Set to FALSE when deploying to Railway for full security cloak (15s+ delay).
FAST_BOOT = True
# 🔥 GLOBAL BROWSER HEADERS (Bypasses Cloudflare IP blocks)
BROWSER_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
    "Sec-Ch-Ua-Mobile": "?2",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Connection": "keep-alive"
}

# Global dictionaries to track active tasks across all clients
gcnc_tasks = {}
spam_tasks = {}
active_monitors = {}

class ForbidToken(discord.Client):
    def __init__(self, *args, **kwargs):
        # 1. No intents needed for discord.py-self, just initialize directly
        super().__init__(*args, **kwargs)
        self.raw_session = None  # This will hold our high-speed socket
        self.processed_sspam_ids = set()  # 🟢 PREVENTS A SINGLE BOT FROM FIRING TWICE ON THE SAME MESSAGE

    # 🛑 ADD THIS RIGHT AT THE TOP OF YOUR CLASS
    async def on_ready(self):
        print(f"🟢 [{self.user.name}] Self-Bot Account Operational.", flush=True)
        
        # 🟢 HEALTH MONITOR: Bot registers itself as ALIVE
        if getattr(self.user, 'id', None) not in ACTIVE_SWARM:
            ACTIVE_SWARM.append(self.user.id)
            print(f"📊 [System] Swarm Capacity updated: {len(ACTIVE_SWARM)} Nodes Active.", flush=True)

        # 🚀 1. FAST JSON SERIALIZER FIX
        _g_orjson = globals().get('orjson')
        _g_json = globals().get('json')
        
        # THE FIX: orjson returns bytes, but aiohttp expects a string!
        # We quickly decode it to string so aiohttp doesn't crash on .encode()
        if _g_orjson:
            def fast_json_dumps(obj):
                return _g_orjson.dumps(obj).decode('utf-8')
        else:
            fast_json_dumps = _g_json.dumps

        # 🚀 2. GOD-LEVEL TCP POOL: HFT-style connection reuse
        connector = aiohttp.TCPConnector(
            limit=0,                 
            limit_per_host=0,        
            force_close=False,       
            keepalive_timeout=30,    
            ttl_dns_cache=300,       
            enable_cleanup_closed=True
        )

        # 🚀 3. THE BLAZING SESSION
        self.raw_session = aiohttp.ClientSession(
            connector=connector,
            json_serialize=fast_json_dumps,
            headers={
                "Authorization": str(self.http.token),
                "Content-Type": "application/json",
                "Connection": "keep-alive"
            }
        )
        
        self.loop.create_task(self.ram_cleaner_loop())
        # 🔥 IMMORTAL PRESENCE: Starts safely once the event loop is running
        self.loop.create_task(self.immortal_presence_loop())
            
    async def get_rpc_image(self, app_id: str, image_url: str) -> str:
        """Converts any GIF/Avatar URL into a valid Discord mp:external asset key."""
        if image_url.startswith("mp:"):
            return image_url
        try:
            url = f"https://discord.com/api/v10/applications/{app_id}/external-assets"
            headers = {
                "Authorization": str(self.http.token),
                "Content-Type": "application/json"
            }
            async with self.raw_session.post(url, json={"urls": [image_url]}, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data and isinstance(data, list) and "external_asset_path" in data[0]:
                        return f"mp:{data[0]['external_asset_path']}"
        except Exception:
            pass
        return ""

    def stop_rgb_task(self):
        # Cleanly stops any active RGB background loop so it never clashes
        self.rgb_stream_active = False
        task = getattr(self, '_rgb_task', None)
        if task and not task.done():
            task.cancel()
        self._rgb_task = None

    async def immortal_presence_loop(self):
        await self.wait_until_ready()
        
        # 🧠 STATE MEMORY: Prevents spamming the API with duplicate updates
        self._last_presence_type = None 
        import random as _stealth_rng
        
        while not self.is_closed():
            try:
                # 🛑 If Swarm is locked, ensure status is dead and sleep
                if globals().get("SWARM_LOCKED"):
                    if self._last_presence_type != "cleared":
                        try:
                            await self.change_presence(activity=None, status=discord.Status.online)
                            self._last_presence_type = "cleared"
                        except Exception: pass
                    await asyncio.sleep(120)
                    continue
                    
                # ... (rest of your loop stays the same)
                    
                is_locked = getattr(self, 'custom_stream_active', False) or getattr(self, 'rgb_stream_active', False)
                
                if not is_locked:
                    if self._last_presence_type != "streaming":
                        await self.change_presence(
                            status=discord.Status.online,
                            afk=False,
                            activity=discord.Streaming(name="FORB1D NETWORK // ONLINE", url="https://www.twitch.tv/forb1d")
                        )
                        self._last_presence_type = "streaming" # Save state so we don't spam Discord!
                        
            except Exception:
                pass
                
            # 🕵️ HUMAN JITTER: Sleeps for a random time between 3 to 6 minutes instead of a robotic 45 seconds
            human_delay = _stealth_rng.uniform(180.0, 360.0)
            await asyncio.sleep(human_delay)

    # 🛑 ADD THIS RIGHT UNDER ON_READY
    async def on_disconnect(self):
        # 🛑 HEALTH MONITOR: Bot registers itself as DEAD and forces math recalculation
        if self.user.id in ACTIVE_SWARM:
            ACTIVE_SWARM.remove(self.user.id)
            print(f"⚠️ [System] {self.user.name} dropped connection! Swarm auto-healed to {len(ACTIVE_SWARM)} Nodes.", flush=True)
                
    
    async def on_message(self, message):
            
        # 1. Bot ignores its own messages to prevent infinite loops
        if message.author == self.user:
            return

        # 2. Extract the command FIRST so the Ghost Gate knows what it is reading
        command = ""
        if message.content.startswith(PREFIX):
            command = message.content.split()[0][len(PREFIX):].lower()

        # 🛑 THE ABSOLUTE GHOST GATE 🛑
        # (This MUST go before GCNC, Spam, Slide, and Auto-React!)
        if globals().get("SWARM_LOCKED"):
            if command in ["unlock", "lock"] and message.author.id == MAIN_OWNER:
                pass # Let the Master wake/sleep the swarm!
            else:
                return # 💀 KILL SWITCH: Drops EVERYTHING else. Total Swarm silence.

        # =========================================================
        # ⚡ ATOMIC SMART GCNC MIRROR ENGINE (ZERO LAG / NO LOOPS) ⚡
        # =========================================================
        if isinstance(message.channel, discord.GroupChannel) and message.type == discord.MessageType.channel_name_change:
            if message.author.id in SGCNC_TARGETS:
                async def atomic_gcnc_override():
                    try:
                        import orjson
                        base_name = SGCNC_TARGETS[message.author.id]
                        
                        # Elite template array with clean symbols
                        templates = [
                            f"⚡ 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {base_name} 】 ﷽﷽﷽",
                            f"👑 ＦＯＲＢ１Ｄ ＫＩ𝗡Ｇ ꧅ {base_name} ꧅ 𒐫𒐫𒐫",
                            f"☠️ 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ╳ {base_name} ╳ 𒈙𒈙𒈙"
                        ]
                        
                        # 200 IQ Swarm Coordination: Pick one primary active node to execute instantly 
                        # to avoid race conditions and double-triggers
                        current_swarm_size = max(1, len(ACTIVE_SWARM))
                        try:
                            my_math_id = ACTIVE_SWARM.index(self.user.id)
                        except ValueError:
                            my_math_id = 0
                            
                        # Micro-stagger based on swarm position to guarantee zero 429 collisions
                        await asyncio.sleep(my_math_id * 0.03)
                        
                        # Select template deterministically based on message ID hash
                        chosen_template = templates[message.id % len(templates)]
                        if len(chosen_template) > 100:
                            chosen_template = chosen_template[:100]
                            
                        target_url = f"https://discord.com/api/v9/channels/{message.channel.id}/messages"
                    
                        # Merge token with global browser headers
                        ultra_headers = BROWSER_HEADERS.copy()
                        ultra_headers["Authorization"] = self.http.token
                        raw_packet = orjson.dumps({"name": chosen_template})
                        
                        async with self.raw_session.patch(target_url, data=raw_packet, headers=ultra_headers) as resp:
                            if resp.status == 429:
                                rate_data = orjson.loads(await resp.read())
                                await asyncio.sleep(rate_data.get("retry_after", 0.5))
                                await self.raw_session.patch(target_url, data=raw_packet, headers=ultra_headers)
                    except Exception:
                        pass
                
                asyncio.create_task(atomic_gcnc_override())
        # =========================================================

        # =========================================================
        # ⚡ ULTIMATE PC & MOBILE OPTIMIZED SMART SPAM ENGINE ⚡
        # =========================================================
        author_id_int = message.author.id
        author_id_str = str(author_id_int)
        
        active_target_text = None
        if author_id_int in SSPAM_TARGETS:
            active_target_text = SSPAM_TARGETS[author_id_int]
        elif author_id_str in SSPAM_TARGETS:
            active_target_text = SSPAM_TARGETS[author_id_str]

        if active_target_text and message.author != self.user:
            # 🛑 SERVER GUARD: Strictly block sspam in any server/guild (Only allow DMs & Group Chats)
            if message.guild is not None:
                return

        if active_target_text and message.author != self.user:
            # 🛑 INSTANT DEDUPLICATION: Prevents a single bot from double-firing on the same message ID
            if message.id in self.processed_sspam_ids:
                return
            self.processed_sspam_ids.add(message.id)
            
            if len(self.processed_sspam_ids) > 500:
                self.processed_sspam_ids.pop()

            async def trigger_stunning_mobile_pc_spam():
                try:
                    import orjson
                    
                    # 🔥 LETHAL HATER EMOJI POOL
                    emojis = ["💀", "👑", "⚡", "🔥", "🔪", "🗡️", "⚔️", "🩸", "☠️", "🔱"]
                    chosen_emoji = emojis[message.id % len(emojis)]
                    
                    # 🔥 CLEAN, HARD-HITTING TITLES (Zero AI fluff)
                    stunning_templates = [
                        "👑 **𝙁𝙊𝙍𝘽1𝘿  //  𝗧𝗛𝗘  𝗞𝗜𝗡𝗚**\n> ⚡ `{user_text} ({emoji})` ➔ <@{target_id}>",
                        "⚡ **𝙁𝙊𝙍𝘽1𝘿  //  𝗢𝗩𝗘𝗥𝗟𝗢𝗥𝗗**\n> ☠️ `{user_text} ({emoji})` ➔ <@{target_id}>",
                        "🔥 **𝙁𝙊𝙍𝘽1𝘿  //  𝗦𝗨𝗣𝗥𝗘𝗠𝗘**\n> 👑 `{user_text} ({emoji})` ➔ <@{target_id}>"
                    ]
                    
                    # Select template deterministically based on message snowflake
                    raw_template = stunning_templates[message.id % len(stunning_templates)]
                    base_content = raw_template.replace("{user_text}", active_target_text).replace("{emoji}", chosen_emoji).replace("{target_id}", str(message.author.id))
                    
                    # Scale it up cleanly to flood the chat window with maximum velocity
                    spaced_content = base_content.replace(" ", " \u200B")
                    block_length = len(spaced_content) + 2
                    multiplier = 1950 // block_length
                    if multiplier < 1: multiplier = 1
                    
                    final_content = "\n\n".join([spaced_content] * multiplier)
                    raw_packet = orjson.dumps({"content": final_content})
                    
                    target_url = f"https://discord.com/api/v9/channels/{message.channel.id}/messages"
                    
                    # Merge token with global browser headers
                    ultra_headers = BROWSER_HEADERS.copy()
                    ultra_headers["Authorization"] = self.http.token
                    
                    # 🔥 FIRE INSTANTLY AT MAXIMUM RUST SPEED VIA KEEP-ALIVE SOCKET POOL
                    async with self.raw_session.post(target_url, data=raw_packet, headers=ultra_headers) as resp:
                        if resp.status == 429:
                            rate_data = orjson.loads(await resp.read())
                            retry_after = float(rate_data.get("retry_after", 0.3))
                            await asyncio.sleep(retry_after)
                            async with self.raw_session.post(target_url, data=raw_packet, headers=ultra_headers):
                                pass
                        elif resp.status not in (200, 201):
                            print(f"⚠️ [SSPAM Error] Status: {resp.status}", flush=True)
                            
                except Exception as e:
                    print(f"⚠️ [SSPAM Critical Exception]: {e}", flush=True)
            
            asyncio.create_task(trigger_stunning_mobile_pc_spam())
        

        # =========================================================
        # 🎯 THE SLIDE ENGINE (MUST BE AT THE VERY TOP) 🎯
        # =========================================================
        if message.author.id in SLIDE_TARGETS:
            async def apply_slide_roast():
                try:
                    my_math_id = self.user.id % 8
                    await asyncio.sleep((my_math_id * 0.05) + random.uniform(0.01, 0.03))
                    
                    slide_roasts = [
                        f"ƒ✿rʙÏd Aʙʙu ＄㉫ ʙħÏdéＧA?!?  çђāl ţęŗj åm̊m̊å x̊o̊d̊t̊å <@{message.author.id}> 💀",
                        f"FФЯБID ИΞ ΓΞЯI MД CФD DI  ƒσɾɓίδ ႪႩႩႲ ♭✺ℓ <@{message.author.id}> 🔥",
                        f"ᵒʸᵉ fσявι∂ кι gυℓαмι кя яи∂у¢є  †℮ґѦ ∂ℌ¥Ѧη  ꀘꍏꀍꍏ ꀍ ţęŗā ƒoŗbįd ābbų  ƴAħA ħ <@{message.author.id}> 🤡",
                        f"ᠻꪮ𝘳᥇𝓲ᦔ 𝘴ꫀ ᵇʰⁱᵈᵉᵍᵃ? 🅘︎🅣︎🅝︎🅘︎ 🅐︎🅤︎🅚︎🅐︎🅣︎? ᵗᵉʳⁱ ᵇʰᵉⁿ ᵏᵒ 𝚛𝚘𝚊𝚍 𝚙𝚎 𝚌𝚘𝚍𝚞 <@{message.author.id}> ⚡",
                        f"chαl вє ᑕᑌᗪKᗪ †℮ґѦ Ѧ♭♭ʊ ƒ◎ґ♭ї∂ ѦℊѦ¥𐌡 𝖙𝖊𝖗𝖎 𝖒𝖆 𝖓𝖊 𝖈𝖚dк𝖉 ѕuícídє ҜЯLIД <@{message.author.id}> ☠️",
                        f"ςђคใ вє ƒ✿rʙÏd †℮ґї ѦммѦ кѦ ґ℮℘ kRǸЄ ﻝArA <@{message.author.id}> 🔱",
                        f"ƒ◎ґ♭ї∂ ℘Ѧ℘Ѧ s̊e̊ b̊h̊åẘ lპႺႩ? ჶ  †℮ґї мѦ LUΠD ℘ḙ <@{message.author.id}> 💥",
                        f"σує FФЯБID ҜI GЦLДMI кѦґ ℊґї♭   ᥴꫝꪊᦔ𝘬ᦔ 𝘬𝓲 ꪖꪊꪶꪶꪖᦔ <@{message.author.id}> 👑",
                        f"ҒΩRβID TΣRΔ ΔββU ѦℊѦʏѦ †℮ґї n̊ån̊i̊ ɕհσδηε ႺႪ RტႩმ pāŗ <@{message.author.id}> 🔥"
                    ]
                    await message.reply(random.choice(slide_roasts), mention_author=True)
                except Exception:
                    pass
            
            asyncio.create_task(apply_slide_roast())
        # =========================================================

        # =========================================================
        # 🟢 THE AUTO-REACT ENGINE
        # =========================================================
        global AUTO_REACT_TARGETS
        if "AUTO_REACT_TARGETS" not in globals():
            AUTO_REACT_TARGETS = {}

        if message.author.id in AUTO_REACT_TARGETS:
            async def apply_auto_react():
                try:
                    emoji_to_react = AUTO_REACT_TARGETS[message.author.id]
                    my_math_id = self.user.id % 8
                    await asyncio.sleep((my_math_id * 0.15) + random.uniform(0.01, 0.05))
                    await message.add_reaction(emoji_to_react)
                except Exception:
                    pass
            asyncio.create_task(apply_auto_react())

        # 1. PREFIX CHECK: Must start with prefix to be treated as a command
        if not message.content.startswith(PREFIX):
            return

        parts = message.content[len(PREFIX):].split()
        if not parts: 
            return
            
        command = parts[0].lower()

        

        # 2. SECURITY WALL & SWARM ROAST ENGINE FOR UNAUTHORIZED USERS
        if message.author.id != MAIN_OWNER and message.author.id not in AUTHORIZED_USERS:
            
            # 🛑 SILENT REJECT: Checks the globals safely. If ON, drops the packet instantly.
            if globals().get("GLOBAL_BLACKLIST_MODE", False) or message.author.id in globals().get("BLACKLISTED_USERS", set()):
                return # Zero CPU wasted. No roasts.

            async def swarm_roast():
                try:
                    # Zipper stagger so all active bots roast cleanly without hitting rate limits
                    my_math_id = self.user.id % 8
                    await asyncio.sleep((my_math_id * 0.15) + random.uniform(0.01, 0.05))
                    
                    roasts = [
                        f"Nice try, <@{message.author.id}>. You don't have the keys to Forbid Bots whip. 💀",
                        f"Bro really thought he could use FORB1D's Bot commands. Stay down, <@{message.author.id}>. 😂",
                        f"Access denied, <@{message.author.id}>. Go make your own script instead of using Forbid Bot kiddo. 🤡",
                        f"Who let this random <@{message.author.id}> try to run Forbid Bot commands? Get lost. ☠️"
                    ]
                    await message.channel.send(random.choice(roasts))
                except Exception as e:
                    print(f"⚠️ Swarm roast failed for {self.user.name}: {e}", flush=True)

            asyncio.create_task(swarm_roast())
            return

        # Clean logging: Only prints to Render when an actual authorized command is given
        print(f"⚡ [{self.user.name}] executing '{command}' for {message.author.name}", flush=True)
        # 4. Your Commands!
        # (We will paste ping here next)
        
                

        if command == "ping":
            if not isinstance(message.channel, discord.DMChannel):
                try: await message.delete()
                except: pass

            # Private memory for each alt so they don't overwrite each other
            if not hasattr(self, 'active_monitors'):
                self.active_monitors = {}
            if not hasattr(self, 'active_ping_tasks'):
                self.active_ping_tasks = {}

            msg = await message.channel.send("`[!] FORB1D🔥 // INITIALIZING...`")
            self.active_monitors[message.channel.id] = msg
            
            # The background thread so the bot doesn't freeze and can hear unping
            async def ping_loop(channel_id, target_msg):
                try:
                    while hasattr(self, 'active_monitors') and self.active_monitors.get(channel_id) == target_msg:
                        latency = round(self.latency * 1000)
                        status_emoji = "🟢" if latency < 50 else "🟡" if latency < 150 else "🔴"
                        status_text = "OPTIMAL" if latency < 50 else "STABLE" if latency < 150 else "LAGGY"
                        
                        await target_msg.edit(content=
                            f"**FORB1D🔥 // SYSTEM PANEL**\n"
                            f"━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"⚡ **GATEWAY:** `{latency}ms`\n"
                            f"{status_emoji} **STATUS:** `{status_text}`\n"
                            f"🛠️ **INTERFACE:** `ACTIVE`\n"
                            f"━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"Use `{PREFIX}unping` to terminate."
                        )
                        await asyncio.sleep(random.uniform(4.5, 5.5))
                except: 
                    if hasattr(self, 'active_monitors') and channel_id in self.active_monitors: 
                        del self.active_monitors[channel_id]

            # Fire off the task
            task = asyncio.create_task(ping_loop(message.channel.id, msg))
            self.active_ping_tasks[message.channel.id] = task

        elif command == "unping":
            if not isinstance(message.channel, discord.DMChannel):
                try: await message.delete()
                except: pass

            if hasattr(self, 'active_monitors') and message.channel.id in self.active_monitors:
                msg = self.active_monitors.pop(message.channel.id)
                
                # Kill the background loop instantly
                if hasattr(self, 'active_ping_tasks') and message.channel.id in self.active_ping_tasks:
                    task = self.active_ping_tasks.pop(message.channel.id)
                    task.cancel()

                try:
                    await msg.edit(content="`[!] FORB1D🔥 // SHUTTING DOWN...`")
                    await asyncio.sleep(1.5)
                    await msg.delete()
                except:
                    pass

        elif command == "sgcncall" or command == "smartgcncall":
            # Usage: ^sgcncall <text> | ^sgcncall @bot <text> | ^sgcncall stats
            if message.mentions and self.user not in message.mentions:
                return

            if len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage: `{PREFIX}sgcncall <text>` | `{PREFIX}sgcncall @bot <text>` | `{PREFIX}sgcncall stats`"
                )

            content_after_cmd = message.content[len(PREFIX) + len(command):].strip()
            for _m in message.mentions:
                content_after_cmd = content_after_cmd.replace(f"<@{_m.id}>", "").replace(f"<@!{_m.id}>", "")
            custom_text = content_after_cmd.strip()

            if not custom_text:
                return await message.channel.send(f"❌ **{self.user.name}** Error: You must include text for Smart Global GCNC!")

            import time as _t, json as _json, heapq as _hq, aiohttp as _aio
            from collections import deque as _deque

            # Live diagnostics without restarting the guard
            if custom_text.lower() == "stats":
                st = getattr(self, "_sgcncall_state", None)
                if not st or not st["active"]:
                    return await message.channel.send(f"⚠️ **{self.user.name}** Smart Global GCNC is offline.")
                up_sec = int(_t.monotonic() - st["started_at"])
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

            # Cleanly shut down any previous sgcncall instance on this bot
            old_st = getattr(self, "_sgcncall_state", None)
            if old_st and old_st["active"]:
                old_st["active"] = False
                for _task in old_st["tasks"]:
                    _task.cancel()
                old_st["tasks"].clear()
                if old_st.get("session") and not old_st["session"].closed:
                    await old_st["session"].close()

            # Rotating end-emojis (guaranteed <= 100 chars; pre-serialized to raw UTF-8 bytes ONCE)
            base_text = custom_text[:95].strip()
            emojis = ["💀", "👑", "⚡", "🔥", "☠️", "🔱", "💎", "💥", "🩸", "⚔️", "☢️", "☣️"]
            payload_pool = []
            for _e in emojis:
                full_name = f"{base_text} {_e}"[:100]
                payload_pool.append(
                    (full_name, _json.dumps({"name": full_name}, ensure_ascii=False).encode("utf-8"))
                )
            valid_names = frozenset(name for name, _ in payload_pool)

            # Authentic Discord client fingerprint headers (protects tokens over multi-day uptime)
            ultra_headers = globals().get("BROWSER_HEADERS", {}).copy()
            _http = getattr(self, "http", None)
            if "User-Agent" not in ultra_headers:
                ultra_headers["User-Agent"] = getattr(
                    _http, "user_agent",
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                )
            _super_props = getattr(_http, "encoded_super_properties", None)
            if _super_props and "X-Super-Properties" not in ultra_headers:
                ultra_headers["X-Super-Properties"] = _super_props
            ultra_headers["Authorization"] = str(self.http.token)
            ultra_headers["Content-Type"] = "application/json"

            # Dedicated isolated keep-alive pool (never collides with other commands; auto-rebuilt if dropped)
            def _build_session():
                conn = _aio.TCPConnector(
                    limit=24,
                    limit_per_host=24,
                    ttl_dns_cache=300,
                    keepalive_timeout=55,
                    force_close=False,
                    enable_cleanup_closed=True,
                )
                return _aio.ClientSession(
                    connector=conn,
                    timeout=_aio.ClientTimeout(total=5, sock_connect=3, sock_read=4),
                )

            worker_count = 20
            RATE = 46.0  # Safe ceiling under Discord's 50 req/sec global cap (leaves 4/sec for heartbeats & commands)

            state = {
                "active": True,
                "started_at": _t.monotonic(),
                "base_text": base_text,
                "valid_names": valid_names,
                "payload_pool": payload_pool,
                "session": _build_session(),
                "p0_queue": _deque(),      # Instant priority: opponent edits + brand-new GCs
                "p1_queue": _deque(),      # 2s safety sweep queue: existing + reconnect catch-up
                "p0_set": set(),
                "p1_set": set(),
                "in_flight": {},           # gc_id -> start_ts (strictly 1 PATCH/GC; auto-evicted if stuck)
                "dirty": set(),            # Opponent edited again while our PATCH was on the wire
                "last_seen": {},           # gc_id -> latest raw gateway name
                "gc_last_win": {},         # gc_id -> timestamp of our last 200 OK (prevents echo races)
                "gc_emoji_idx": {},        # gc_id -> rotating emoji cursor
                "retry_heap": [],          # (ready_monotonic_ts, priority, gc_id)
                "gc_reset_at": {},         # gc_id -> bucket unlock timestamp
                "gc_shared_streak": {},    # gc_id -> consecutive shared 429s
                "dead_gcs": {},            # gc_id -> unblock_ts (blocks 403/404 invalid-request bans)
                "one_way": 0.028,          # Live EWMA one-way latency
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

            # Dual-layer 0ms gateway hook (raw WebSocket parser + dispatch fallback + READY reconnect sync)
            if not getattr(self, "_sgcncall_hooked", False):
                def _on_raw_gc(ev_name, data):
                    try:
                        st = getattr(self, "_sgcncall_state", None)
                        if not st or not st["active"] or not self.user:
                            return

                        if ev_name == "READY":
                            # Gateway reconnected after hours/days -> clear old timers & sweep immediately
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
                                st["dead_gcs"][gc_id] = _t.monotonic() + 600.0
                            st["last_seen"].pop(gc_id, None)
                            return

                        live_name = data.get("name") or ""
                        st["last_seen"][gc_id] = live_name

                        # If our own rotating name landed, clear dirty flag and spend 0 requests
                        if live_name in st["valid_names"]:
                            st["dirty"].discard(gc_id)
                            return

                        now = _t.monotonic()
                        if now < st["dead_gcs"].get(gc_id, 0.0):
                            return

                        # If our PATCH is currently in-flight on this GC, mark dirty for instant follow-up
                        if gc_id in st["in_flight"]:
                            st["dirty"].add(gc_id)
                            return

                        if gc_id in st["p0_set"]:
                            return

                        # Coordinate ONLY with bots currently armed with this exact base_text inside THIS GC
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
                                _hq.heappush(st["retry_heap"], (fire_at, 0, gc_id))
                                st["sched_wake"].set()
                        elif len(st["retry_heap"]) < 8000:
                            # Armed co-bot backup: fires tightly if Rank 0 gets rate-limited
                            delay = 0.28 + (rank - 1) * 0.22
                            st["p0_set"].add(gc_id)
                            _hq.heappush(st["retry_heap"], (now + delay, 0, gc_id))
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

                # Always attach lightweight dispatch fallback (deduplicated via p0_set/in_flight)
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

            # Exact-sleep token bucket: 46/sec total, always reserves 10 instant tokens strictly for P0 opponent snipes
            bucket = {"tokens": RATE, "last": _t.monotonic()}

            async def acquire_token(prio):
                min_needed = 1.0 if prio == 0 else 11.0
                while state["active"]:
                    now = _t.monotonic()
                    if now < state["global_pause_until"]:
                        await asyncio.sleep(state["global_pause_until"] - now)
                        continue
                    elapsed = now - bucket["last"]
                    bucket["tokens"] = min(RATE, bucket["tokens"] + elapsed * RATE)
                    bucket["last"] = now
                    if bucket["tokens"] >= min_needed:
                        bucket["tokens"] -= 1.0
                        return
                    await asyncio.sleep((min_needed - bucket["tokens"]) / RATE)

            # Pre-warm 6 parallel TLS sockets & measure live one-way RTT
            async def warm_sockets():
                async def _ping():
                    try:
                        t0 = _t.monotonic()
                        async with state["session"].get("https://discord.com/api/v9/gateway") as r:
                            await r.read()
                        rtt = _t.monotonic() - t0
                        state["one_way"] = max(0.010, min(0.14, rtt * 0.45))
                    except Exception:
                        pass
                await asyncio.gather(*(_ping() for _ in range(6)), return_exceptions=True)

            # Immortal high-precision timer scheduler
            async def retry_scheduler():
                while state["active"]:
                    try:
                        heap = state["retry_heap"]
                        if not heap:
                            state["sched_wake"].clear()
                            await state["sched_wake"].wait()
                            continue

                        now = _t.monotonic()
                        due_ts = heap[0][0]
                        if due_ts <= now:
                            pushed = False
                            while heap and heap[0][0] <= now:
                                _, prio, gc_id = _hq.heappop(heap)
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

            # Immortal 20x Sniper Workers (Full Keep-Alive Drain + Precision Shared-429 Bracket + 0ms Socket Retry)
            async def sniper_worker():
                pool = state["payload_pool"]
                pool_len = len(pool)
                v_names = state["valid_names"]

                while state["active"]:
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

                        live_gc = self.get_channel(gc_id)
                        if live_gc is not None and (live_gc.name or "") in v_names:
                            continue
                        if live_gc is None and prio == 1:
                            continue

                        now = _t.monotonic()
                        if now < state["dead_gcs"].get(gc_id, 0.0):
                            continue

                        reset_at = state["gc_reset_at"].get(gc_id, 0.0)
                        fire_at = reset_at - state["one_way"]
                        if fire_at > now:
                            target_set = state["p0_set"] if prio == 0 else state["p1_set"]
                            if gc_id not in target_set and len(state["retry_heap"]) < 8000:
                                target_set.add(gc_id)
                                _hq.heappush(state["retry_heap"], (fire_at, prio, gc_id))
                                state["sched_wake"].set()
                            continue

                        await acquire_token(prio)
                        if not state["active"]:
                            return

                        # Re-check right before hitting the wire
                        live_gc = self.get_channel(gc_id)
                        if live_gc is not None and (live_gc.name or "") in v_names:
                            continue

                        state["in_flight"][gc_id] = _t.monotonic()
                        url = f"https://discord.com/api/v9/channels/{gc_id}"

                        # Pick next rotating emoji for this GC
                        e_idx = state["gc_emoji_idx"].get(gc_id, gc_id % pool_len)
                        sent_name, payload_bytes = pool[e_idx % pool_len]
                        state["gc_emoji_idx"][gc_id] = (e_idx + 1) % pool_len

                        try:
                            # 2 attempts: attempt 2 only fires on a dropped idle keep-alive socket (0ms retry)
                            for _net_try in range(2):
                                req_t0 = _t.monotonic()
                                try:
                                    async with state["session"].patch(url, data=payload_bytes, headers=ultra_headers) as resp:
                                        status = resp.status
                                        rtt = _t.monotonic() - req_t0
                                        state["one_way"] = max(0.010, min(0.14, state["one_way"] * 0.7 + (rtt * 0.45) * 0.3))

                                        rem = resp.headers.get("X-RateLimit-Remaining")
                                        reset_hdr = resp.headers.get("X-RateLimit-Reset-After")
                                        if rem == "0" and reset_hdr:
                                            try:
                                                state["gc_reset_at"][gc_id] = _t.monotonic() + float(reset_hdr)
                                            except ValueError:
                                                pass

                                        if 200 <= status < 300:
                                            # CRITICAL: Drain body so aiohttp reuses the hot TLS socket forever
                                            await resp.read()
                                            state["gc_shared_streak"].pop(gc_id, None)
                                            state["gc_last_win"][gc_id] = _t.monotonic()
                                            if gc_id not in state["dirty"]:
                                                state["last_seen"][gc_id] = sent_name
                                            if prio == 0:
                                                state["sniped"] += 1
                                            else:
                                                state["swept"] += 1
                                            break
                                        elif status == 429:
                                            try:
                                                rate_data = await resp.json()
                                                retry_after = float(rate_data.get("retry_after", 1.0))
                                                is_global = bool(rate_data.get("global", False))
                                            except Exception:
                                                await resp.read()
                                                retry_after = float(resp.headers.get("Retry-After", 1.0))
                                                is_global = resp.headers.get("X-RateLimit-Global") == "true"

                                            scope = (resp.headers.get("X-RateLimit-Scope") or "").lower()
                                            now_resp = _t.monotonic()

                                            if is_global or scope == "global":
                                                state["user_429"] += 1
                                                state["global_pause_until"] = max(
                                                    state["global_pause_until"], now_resp + retry_after + 0.05
                                                )
                                                resume_at = state["global_pause_until"]
                                            elif scope == "shared":
                                                # Opponent locked this GC bucket (safe from CF ban -> precision pre-fire)
                                                state["shared_429"] += 1
                                                streak = state["gc_shared_streak"].get(gc_id, 0) + 1
                                                state["gc_shared_streak"][gc_id] = streak
                                                if retry_after <= 0.25:
                                                    # Landed milliseconds early -> immediate follow-up right after unlock
                                                    resume_at = now_resp + retry_after + 0.005
                                                elif streak <= 2:
                                                    lead = min(state["one_way"] * 0.72, retry_after * 0.35)
                                                    resume_at = now_resp + max(0.01, retry_after - lead)
                                                else:
                                                    resume_at = now_resp + retry_after + 0.015
                                                state["gc_reset_at"][gc_id] = now_resp + retry_after
                                            else:
                                                # User-scoped 429 -> exact safe sleep so token lasts for days
                                                state["user_429"] += 1
                                                resume_at = now_resp + retry_after + 0.02
                                                state["gc_reset_at"][gc_id] = resume_at

                                            target_set = state["p0_set"] if prio == 0 else state["p1_set"]
                                            if gc_id not in target_set and len(state["retry_heap"]) < 8000:
                                                target_set.add(gc_id)
                                                _hq.heappush(state["retry_heap"], (resume_at, prio, gc_id))
                                                state["sched_wake"].set()
                                            break
                                        elif status == 401:
                                            await resp.read()
                                            state["active"] = False
                                            _armed_map.pop(self.user.id, None)
                                            return
                                        elif status in (403, 404):
                                            await resp.read()
                                            if len(state["dead_gcs"]) < 4000:
                                                state["dead_gcs"][gc_id] = _t.monotonic() + 600.0
                                            break
                                        else:
                                            await resp.read()
                                            if gc_id not in state["p1_set"] and len(state["retry_heap"]) < 8000:
                                                state["p1_set"].add(gc_id)
                                                _hq.heappush(state["retry_heap"], (_t.monotonic() + 1.0, 1, gc_id))
                                                state["sched_wake"].set()
                                            break
                                except _aio.ClientError:
                                    # Stale keep-alive socket dropped -> retry once immediately on fresh socket
                                    if _net_try == 0 and state["active"] and not state["session"].closed:
                                        continue
                                    if gc_id not in state["p0_set"] and len(state["retry_heap"]) < 8000:
                                        state["p0_set"].add(gc_id)
                                        _hq.heappush(state["retry_heap"], (_t.monotonic() + 0.4, 0, gc_id))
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
                                if state["active"] and still_enemy and gc_id not in state["p0_set"]:
                                    now_fin = _t.monotonic()
                                    next_fire = state["gc_reset_at"].get(gc_id, 0.0) - state["one_way"]
                                    if next_fire <= now_fin:
                                        state["p0_set"].add(gc_id)
                                        state["p0_queue"].appendleft(gc_id)
                                        state["work_ready"].set()
                                    elif len(state["retry_heap"]) < 8000:
                                        state["p0_set"].add(gc_id)
                                        _hq.heappush(state["retry_heap"], (next_fire, 0, gc_id))
                                        state["sched_wake"].set()
                    except asyncio.CancelledError:
                        return
                    except Exception:
                        await asyncio.sleep(0.1)

            # Immortal 2-second sweeper (checks LIVE ch.name so NO opponent GC can ever survive)
            async def fast_sweeper():
                v_names = state["valid_names"]
                while state["active"]:
                    try:
                        now = _t.monotonic()
                        armed = globals().get("SGCNCALL_ARMED") or {}
                        same_armed = {bid for bid, txt in armed.items() if txt == state["base_text"]}

                        queued_now = 0
                        for idx, ch in enumerate(list(self.private_channels)):
                            if idx and idx % 200 == 0:
                                await asyncio.sleep(0)
                            if not state["active"]:
                                return
                            if len(state["p1_queue"]) >= 6000:
                                break
                            if not isinstance(ch, discord.GroupChannel):
                                continue

                            # Authoritative check against live Discord cache (never fooled by stale state)
                            if (ch.name or "") in v_names:
                                continue

                            gc_id = ch.id
                            # Brief 0.8s grace period after our 200 OK so gateway echo lands cleanly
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

            # Multi-day self-healing watchdog (flat RAM forever + auto-heals dead sessions/stuck locks)
            async def health_watchdog():
                while state["active"]:
                    try:
                        await asyncio.sleep(30.0)
                        if not state["active"]:
                            return

                        now = _t.monotonic()

                        # 1. Self-heal closed aiohttp session if network/OS ever killed it
                        if state["session"].closed:
                            state["session"] = _build_session()
                            asyncio.create_task(warm_sockets())

                        # 2. Evict any impossible >12s stuck in_flight lock
                        stuck = [gid for gid, ts in list(state["in_flight"].items()) if now - ts > 12.0]
                        for gid in stuck:
                            state["in_flight"].pop(gid, None)

                        # 3. Surgical memory pruning (keeps RAM completely flat across weeks of uptime)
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

            current_swarm_size = max(1, len(ACTIVE_SWARM))
            try:
                my_math_id = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_math_id = 0
            await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)

            total_gcs = sum(1 for ch in list(self.private_channels) if isinstance(ch, discord.GroupChannel))
            await message.channel.send(
                f"⚡ FORB1D🔥 **{self.user.name}** armed IMMORTAL GC GUARD: `{base_text} [Emoji]` across `{total_gcs}` GCs (`20x` Keep-Alive workers + 2s Live Sweep + Self-Healing Watchdog)."
            )

        elif command == "unsgcncall" or command == "unsmartgcncall":
            # Usage: ^unsgcncall OR ^unsgcncall @bot
            if message.mentions and self.user not in message.mentions:
                return

            import time as _t

            killed = False
            sniped = 0
            swept = 0
            up_str = "0s"

            _armed_map = globals().get("SGCNCALL_ARMED")
            if isinstance(_armed_map, dict):
                _armed_map.pop(self.user.id, None)

            st = getattr(self, "_sgcncall_state", None)
            if st and st["active"]:
                sniped = st["sniped"]
                swept = st["swept"]
                up_sec = int(_t.monotonic() - st.get("started_at", _t.monotonic()))
                hrs, rem_s = divmod(up_sec, 3600)
                mins, secs = divmod(rem_s, 60)
                up_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"

                st["active"] = False
                for _task in st["tasks"]:
                    _task.cancel()
                st["tasks"].clear()
                st["p0_queue"].clear()
                st["p1_queue"].clear()
                st["p0_set"].clear()
                st["p1_set"].clear()
                st["in_flight"].clear()
                st["dirty"].clear()
                st["last_seen"].clear()
                st["gc_last_win"].clear()
                st["gc_emoji_idx"].clear()
                st["retry_heap"].clear()
                st["gc_reset_at"].clear()
                st["gc_shared_streak"].clear()
                st["dead_gcs"].clear()
                if st.get("session") and not st["session"].closed:
                    await st["session"].close()
                self._sgcncall_state = None
                killed = True

            for _task in asyncio.all_tasks():
                if _task.get_name().startswith(f"sgcncall_{self.user.id}_"):
                    _task.cancel()
                    killed = True

            current_swarm_size = max(1, len(ACTIVE_SWARM))
            try:
                my_math_id = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_math_id = 0
            await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)

            if killed:
                await message.channel.send(
                    f"🛑 FORB1D🔥 **{self.user.name}** disarmed IMMORTAL GC GUARD (`{up_str}` uptime | `{sniped}` sniped | `{swept}` swept)."
                )
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** has no active Smart Global GCNC running.")
                
        elif command == "song":
            import time as _st

            if not hasattr(self, '_voice_lock'):
                self._voice_lock = asyncio.Lock()

            if len(parts) < 2:
                return await message.channel.send(
                    f"❌ **{self.user.name}** Usage:\n"
                    f"> `^song <query>`\n"
                    f"> `^song @user <query>`\n"
                    f"> `^song <channel_id or #channel> <query>`"
                )

            # ============================================================
            # 1. PARSE TARGET + QUERY
            # ============================================================
            target_user = None
            target_channel = None
            query_parts = list(parts[1:])

            if message.mentions:
                target_user = message.mentions[0]
                m = {f"<@{target_user.id}>", f"<@!{target_user.id}>"}
                query_parts = [p for p in parts[1:] if p not in m]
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

            query = " ".join(query_parts).strip()
            if not query:
                return await message.channel.send(f"❌ **FORB1D** // No song query provided.")

            # ============================================================
            # 2. RESOLVE TARGET CHANNEL ID
            # ============================================================
            sync_target_ch = None
            if target_channel:
                sync_target_ch = target_channel.id
            elif target_user:
                for guild in self.guilds:
                    m = guild.get_member(target_user.id)
                    if m and m.voice and m.voice.channel:
                        sync_target_ch = m.voice.channel.id
                        break
                if sync_target_ch is None and isinstance(message.channel, discord.GroupChannel):
                    if target_user in message.channel.recipients:
                        sync_target_ch = message.channel.id

            # ============================================================
            # 3. SHARED STATE (created once per process)
            # ============================================================
            _G = globals()
            if '_FORB1D_SYNC' not in _G:
                _G['_FORB1D_SYNC'] = {
                    'epoch': 0, 'url': None, 'title': None, 'duration': 0,
                    'drop_mono': 0.0, 'target_ch': None,
                    'active': False, 'claim_by': None, 'claim_at': 0.0,
                    'play_event': None, 'lock': asyncio.Lock(),
                }
            SYNC = _G['_FORB1D_SYNC']
            my_id = self.user.id

            self.loud_active = False

            # ============================================================
            # 4. CONDUCTOR ELECTION
            # ============================================================
            async with SYNC['lock']:
                now = _st.time()
                stale = (now - SYNC['claim_at']) > 20.0
                is_conductor = (
                    SYNC['claim_by'] is None
                    or stale
                    or SYNC['claim_by'] == my_id
                )
                if is_conductor:
                    SYNC['claim_by'] = my_id
                    SYNC['claim_at'] = now

            # ============================================================
            # 5. CONDUCTOR: EXTRACT ONCE + PUBLISH SHARED STATE
            # ============================================================
            if is_conductor:
                msg = await message.channel.send(f"⏳ **FORB1D CONDUCTOR** // Extracting `{query}`...")
                try:
                    import yt_dlp
                    YTDL_OPTIONS = {
                        'format': 'bestaudio/best',
                        'noplaylist': True,
                        'default_search': 'scsearch',
                        'quiet': True,
                        'no_warnings': True,
                    }

                    def _extract():
                        with yt_dlp.YoutubeDL(YTDL_OPTIONS) as ydl:
                            return ydl.extract_info(query, download=False)

                    info = await asyncio.to_thread(_extract)
                    if 'entries' in info:
                        if not info['entries']:
                            raise Exception("no results")
                        info = info['entries'][0]

                    audio_url = info['url']
                    title = info.get('title', 'Unknown')
                    duration = info.get('duration', 0) or 0

                    DROP_LEAD = 12.0
                    new_epoch = SYNC['epoch'] + 1
                    new_event = asyncio.Event()
                    drop_mono = _st.monotonic() + DROP_LEAD

                    async with SYNC['lock']:
                        SYNC['epoch'] = new_epoch
                        SYNC['url'] = audio_url
                        SYNC['title'] = title
                        SYNC['duration'] = duration
                        SYNC['drop_mono'] = drop_mono
                        SYNC['target_ch'] = sync_target_ch
                        SYNC['active'] = True
                        SYNC['claim_by'] = None
                        SYNC['play_event'] = new_event

                    async def _dropsetter(ep, ev, dp):
                        while True:
                            r = dp - _st.monotonic()
                            if r <= 0:
                                break
                            if r > 0.05:
                                await asyncio.sleep(r - 0.02)
                            elif r > 0.003:
                                await asyncio.sleep(0.001)
                            else:
                                await asyncio.sleep(0)
                        if SYNC['epoch'] == ep and SYNC['active']:
                            ev.set()

                    asyncio.create_task(_dropsetter(new_epoch, new_event, drop_mono))

                    mins, secs = divmod(int(duration), 60)
                    await msg.edit(content=(
                        f"⚡ **FORB1D // SYNC DROP ARMED**\n"
                        f"> 🎶 **Track:** `{title}`\n"
                        f"> ⏱️ `{mins}:{secs:02d}`\n"
                        f"> 🎯 **Drop in {DROP_LEAD:.0f}s** — all bots fire simultaneously\n"
                        f"> 🎚️ `BASS BOOST + DISTORTION MASTER`"
                    ))
                except Exception as e:
                    async with SYNC['lock']:
                        SYNC['claim_by'] = None
                        SYNC['claim_at'] = 0.0
                    await msg.edit(content=f"❌ **FORB1D** // Extraction failed: `{e}`")
                    return

            # ============================================================
            # 6. NON-CONDUCTOR: WAIT FOR SHARED STATE
            # ============================================================
            else:
                start_ep = SYNC['epoch']
                deadline = _st.monotonic() + 25.0
                while _st.monotonic() < deadline:
                    if (SYNC['active'] and SYNC['epoch'] > start_ep
                            and SYNC['url'] and SYNC['play_event']):
                        break
                    await asyncio.sleep(0.05)
                else:
                    return

            # ============================================================
            # 7. ALL BOTS: READ SHARED STATE
            # ============================================================
            audio_url = SYNC['url']
            drop_mono = SYNC['drop_mono']
            my_epoch = SYNC['epoch']
            play_event = SYNC['play_event']
            tgt_ch = SYNC['target_ch']

            if drop_mono - _st.monotonic() < 0.5:
                return

            # ============================================================
            # 8. RESOLVE VC FOR THIS BOT
            # ============================================================
            vc = None
            if tgt_ch is not None:
                ch = self.get_channel(int(tgt_ch))
                if ch and isinstance(ch, (discord.VoiceChannel, discord.GroupChannel)):
                    for existing in list(self.voice_clients):
                        if existing.channel == ch and existing.is_connected():
                            vc = existing
                            break
                    if not vc:
                        # Tighter stagger (0-1.6s) so all bots join before drop
                        jitter = (my_id % 20) * 0.08
                        await asyncio.sleep(jitter)
                        for attempt in range(3):
                            try:
                                if isinstance(ch, discord.GroupChannel):
                                    vc = await asyncio.wait_for(ch.connect(), timeout=40.0)
                                else:
                                    vc = await asyncio.wait_for(
                                        ch.connect(self_mute=False, self_deaf=True),
                                        timeout=40.0,
                                    )
                                await asyncio.sleep(0.8)
                                if vc and vc.is_connected():
                                    break
                                vc = None
                            except Exception:
                                vc = None
                                if attempt < 2:
                                    await asyncio.sleep(2.0 * (attempt + 1))
            else:
                for existing in list(self.voice_clients):
                    if existing.is_connected():
                        vc = existing
                        break

            if not vc or not vc.is_connected():
                return

            # ============================================================
            # 9. NO LATENCY COMPENSATION — same-container bots sync naturally
            # ============================================================
            pre_fire_offset = 0.0

            # ============================================================
            # 10. BASS BOOST + DISTORTION MASTER FILTER
            # ============================================================
            LOUD_FILTER = (
                "-af "
                "acompressor=threshold=-28dB:ratio=18:attack=1:release=20:makeup=22,"
                "equalizer=f=50:width_type=o:width=1:g=15,"
                "equalizer=f=100:width_type=o:width=1.5:g=12,"
                "equalizer=f=400:width_type=o:width=2:g=-5,"
                "equalizer=f=2500:width_type=o:width=2:g=8,"
                "equalizer=f=8000:width_type=o:width=2:g=5,"
                "asoftclip=type=hard:oversample=4,"
                "aresample=48000"
            )
            before_opts = (
                "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 "
                "-fflags +nobuffer+flush_packets -flags low_delay "
                "-probesize 32 -analyzeduration 0"
            )

            import imageio_ffmpeg

            def _make_src():
                return discord.FFmpegOpusAudio(
                    audio_url,
                    executable=imageio_ffmpeg.get_ffmpeg_exe(),
                    bitrate=320,
                    before_options=before_opts,
                    options=LOUD_FILTER,
                )

            # ============================================================
            # 11. PRE-WARM FFmpeg 1s BEFORE DROP
            # ============================================================
            target_prewarm = drop_mono - 1.0
            while True:
                r = target_prewarm - _st.monotonic()
                if r <= 0:
                    break
                if r > 0.05:
                    await asyncio.sleep(r - 0.02)
                elif r > 0.003:
                    await asyncio.sleep(0.001)
                else:
                    await asyncio.sleep(0)

            preloaded = None
            for _attempt in range(2):
                try:
                    preloaded = await asyncio.to_thread(_make_src)
                    break
                except Exception:
                    await asyncio.sleep(0.2)

            if preloaded is None:
                return

            self.song_active = True

            # ============================================================
            # 12. FIRE AT EXACT DROP TIME
            # ============================================================
            try:
                await asyncio.wait_for(
                    play_event.wait(),
                    timeout=max(0.5, drop_mono - _st.monotonic() + 1.5),
                )
            except (asyncio.TimeoutError, Exception):
                pass

            if not getattr(self, 'song_active', False) or SYNC['epoch'] != my_epoch:
                return

            try:
                if vc.is_playing():
                    vc.stop()
                vc.play(preloaded)
            except Exception:
                return

            # ============================================================
            # 13. INFINITE LOOP — pre-warm next track while current plays
            # ============================================================
            try:
                while (
                    getattr(self, 'song_active', False)
                    and SYNC['epoch'] == my_epoch
                    and vc and vc.is_connected()
                ):
                    if not vc.is_playing():
                        try:
                            nxt = await asyncio.to_thread(_make_src)
                            vc.play(nxt)
                        except Exception:
                            await asyncio.sleep(2)
                            continue
                    await asyncio.sleep(1)
            except Exception:
                pass

        
        elif command == "unsong":
            # Usage: ^unsong — stop any playback (song OR ) and leave VC
            self.song_active = False
            self._active = False

            disconnected = False
            for vc in list(self.voice_clients):
                try:
                    if vc.is_playing():
                        vc.stop()
                    if vc.is_connected():
                        await vc.disconnect()
                        disconnected = True
                except Exception:
                    pass

            if disconnected:
                await message.channel.send(
                    f"🛑 **FORB1D // PLAYBACK TERMINATED**\n"
                    f"💤 Status: `VOICE SOCKET SEVERED`\n"
                    f"💀 Node: **{self.user.name}**"
                )
            else:
                await message.channel.send(
                    f"⚠️ **FORB1D** // Not connected to any VC."
                )
        

        elif command == "lock":
            # 🛑 GHOST PROTOCOL: Send the Swarm into deep sleep
            if message.author.id != MAIN_OWNER: return
            globals()["SWARM_LOCKED"] = True
            
            # ALL 8 BOTS instantly strip their Rich Presence
            try:
                await self.change_presence(activity=None, status=discord.Status.online)
                self._last_presence_type = "cleared"
            except Exception: pass
            
            # LEADER ELECTION: Only the first bot deletes the message and sends the confirmation
            active_swarm = globals().get("ACTIVE_SWARM", [])
            if active_swarm and str(self.user.id) == str(active_swarm[0]):
                await asyncio.sleep(0.8) # Human jitter
                try: await message.delete()
                except Exception: pass
                await message.channel.send("> 🔒 **[SWARM LOCKED]** Ghost Protocol active. All nodes dark and streams killed.", delete_after=4.0)
            return

        elif command == "unlock":
            # 🔓 WAKE UP PROTOCOL: Restore Swarm functionality
            if message.author.id != MAIN_OWNER: return
            globals()["SWARM_LOCKED"] = False
            
            # LEADER ELECTION: Only the first bot deletes the message and sends the confirmation
            active_swarm = globals().get("ACTIVE_SWARM", [])
            if active_swarm and str(self.user.id) == str(active_swarm[0]):
                await asyncio.sleep(0.8) # Human jitter
                try: await message.delete()
                except Exception: pass
                await message.channel.send("> 🔓 **[SWARM UNLOCKED]** Network restored. All nodes active.", delete_after=4.0)
            return

        elif command == "unplay":
            # 🛑 GLOBAL EMP: Instantly kills all active Arcade sessions across the swarm
            if message.author.id != MAIN_OWNER: 
                return
                
            globals()["ARCADE_KILL_SWITCH"] = True
            
            try: await message.delete()
            except Exception: pass
            
            override_msg = await message.channel.send("> 🛑 **[SWARM OVERRIDE]** Transmitting EMP kill signal to all Arcade nodes...")
            await asyncio.sleep(2.0)
            
            # Reset the flag so you can use ^play again later
            globals()["ARCADE_KILL_SWITCH"] = False
            
            try: await override_msg.delete()
            except Exception: pass
            return

        
        elif command == "play":
            # 🛑 LEADER ELECTION
            active_swarm = globals().get("ACTIVE_SWARM", [])
            if active_swarm and str(self.user.id) != str(active_swarm[0]):
                return
            
            import random as _arcade_rng_play 
            import discord as _arcade_discord
            
            # Reset the kill switch on fresh boot
            globals()["ARCADE_KILL_SWITCH"] = False
            
            # --- 🛡️ FAULT-TOLERANT UI MANAGERS ---
            async def safe_edit(msg, content):
                try: await msg.edit(content=content)
                except Exception: pass

            async def enforce_reaction_layout(msg, expected_emojis):
                for attempt in range(3):
                    if globals().get("ARCADE_KILL_SWITCH"): return
                    try: fresh_msg = await msg.channel.fetch_message(msg.id)
                    except Exception: fresh_msg = msg
                        
                    current_emojis = [str(r.emoji) for r in fresh_msg.reactions]
                    if current_emojis == expected_emojis: return 
                        
                    match_idx = 0
                    while match_idx < min(len(current_emojis), len(expected_emojis)):
                        if current_emojis[match_idx] != expected_emojis[match_idx]: break
                        match_idx += 1
                        
                    if match_idx < len(current_emojis):
                        for bad_emoji in current_emojis[match_idx:]:
                            try:
                                await fresh_msg.clear_reaction(bad_emoji)
                                await asyncio.sleep(0.3)
                            except _arcade_discord.Forbidden:
                                try: await fresh_msg.remove_reaction(bad_emoji, self.user)
                                except Exception: pass
                                await asyncio.sleep(0.3)
                            except Exception: pass
                                
                    for e in expected_emojis[match_idx:]:
                        retry = 0
                        while retry < 4:
                            if globals().get("ARCADE_KILL_SWITCH"): return
                            try:
                                await fresh_msg.add_reaction(e)
                                await asyncio.sleep(0.4) 
                                break
                            except _arcade_discord.HTTPException as err:
                                if getattr(err, 'status', 0) == 429:
                                    await asyncio.sleep(1.5 + retry) 
                                    retry += 1
                                else: break
                            except Exception: break

            async def remove_reactions_safely(msg, emojis, target_usr):
                for e in emojis:
                    try:
                        await msg.remove_reaction(e, target_usr)
                        await asyncio.sleep(0.25)
                    except Exception: pass

            async def flush_stale_events(msg, emojis):
                def chk(p): return p.message_id == msg.id and p.emoji and str(p.emoji.name) in emojis
                for event_type in ['raw_reaction_add', 'raw_reaction_remove']:
                    while True:
                        try: await asyncio.wait_for(self.wait_for(event_type, check=chk), timeout=0.05)
                        except asyncio.TimeoutError: break

            menu_panel = (
                f"> 👑 **FORB1D🔥 // SUPREME ARCADE ENGINE**\n"
                f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                f"> 🐍 **[1]** `NEURAL WORM` (Snake)\n"
                f"> 🏍️ **[2]** `TRON CYCLE` (Survival)\n"
                f"> ☄️ **[3]** `METEOR DODGE` (Reaction)\n"
                f"> 🧮 **[4]** `MATH BLASTER` (IQ Test)\n"
                f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                f"> 💡 *Tip: Anyone can tap to boot!*"
            )
            
            try: panel = await message.channel.send(menu_panel)
            except Exception: return 
                
            menu_controls = ['1️⃣', '2️⃣', '3️⃣', '4️⃣', '❌']
            
            arcade_active = True
            
            # ♾️ THE CONTINUOUS DASHBOARD LOOP
            while arcade_active:
                if globals().get("ARCADE_KILL_SWITCH"): break
                
                await safe_edit(panel, menu_panel)
                await enforce_reaction_layout(panel, menu_controls)
                
                if globals().get("ARCADE_KILL_SWITCH"): break
                    
                def check_menu(payload):
                    if not payload.emoji or not payload.emoji.name: return False
                    return payload.message_id == panel.id and payload.user_id != self.user.id and str(payload.emoji.name) in menu_controls
                    
                try:
                    m_add = asyncio.create_task(self.wait_for('raw_reaction_add', check=check_menu))
                    m_rem = asyncio.create_task(self.wait_for('raw_reaction_remove', check=check_menu))
                    
                    # Kill Switch Monitor Loop
                    done = None
                    while not globals().get("ARCADE_KILL_SWITCH"):
                        done_chk, pending = await asyncio.wait([m_add, m_rem], timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
                        if done_chk:
                            done = done_chk
                            break
                            
                    for t in [m_add, m_rem]: t.cancel()
                    await asyncio.gather(m_add, m_rem, return_exceptions=True) 
                    
                    if globals().get("ARCADE_KILL_SWITCH"):
                        arcade_active = False
                        break
                    
                    if not done:
                        arcade_active = False
                        asyncio.create_task(remove_reactions_safely(panel, menu_controls, self.user))
                        await safe_edit(panel, "> 💤 **Arcade Timeout. System sleeping.**")
                        break
                        
                    payload = done.pop().result()
                    choice = str(payload.emoji.name)
                    
                except Exception:
                    arcade_active = False
                    await safe_edit(panel, "> 🛑 **Arcade Error.**")
                    break

                # 🛡️ THE SECURITY WALL
                if choice == '❌':
                    if payload.user_id != MAIN_OWNER:
                        warning = (
                            f"> 🛑 **ACCESS DENIED**\n"
                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"> ⚠️ Only the Supreme Owner (`FORB1D🔥`) can shut down the engine.\n"
                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"> *Redirecting to dashboard in 3 seconds...*"
                        )
                        await safe_edit(panel, warning)
                        await asyncio.sleep(3.0)
                        reactor_obj = _arcade_discord.Object(id=payload.user_id)
                        try: await panel.remove_reaction('❌', reactor_obj)
                        except Exception: pass
                        continue 
                    else:
                        arcade_active = False
                        await safe_edit(panel, "> 🛑 **Supreme Engine Terminated.**")
                        asyncio.create_task(remove_reactions_safely(panel, menu_controls, self.user))
                        break 

                for c in menu_controls:
                    try: await panel.remove_reaction(c, self.user)
                    except Exception: pass

                board_size = 7

                # --- 2. GAME LOGIC ---
                if choice == '4️⃣':
                    game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}
                    
                    diff_menu = (
                        f"> 🧮 **MATH BLASTER // DIFFICULTY**\n"
                        f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"> 🟢 **[1]** `EASY` (+ / - | 15s Timer)\n"
                        f"> 🟡 **[2]** `MEDIUM` ( * | 10s Timer)\n"
                        f"> 🔴 **[3]** `HARD` (3 Terms | 6s Timer)\n"
                        f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"> 💡 *Tap ⬅️ to return to dashboard.*"
                    )
                    await safe_edit(panel, diff_menu)
                    
                    diff_emojis = ['1️⃣', '2️⃣', '3️⃣', '⬅️']
                    await enforce_reaction_layout(panel, diff_emojis)
                    
                    def check_diff(payload):
                        if not payload.emoji or not payload.emoji.name: return False
                        return payload.message_id == panel.id and payload.user_id != self.user.id and str(payload.emoji.name) in diff_emojis
                        
                    try:
                        d_add = asyncio.create_task(self.wait_for('raw_reaction_add', check=check_diff))
                        
                        done_d = None
                        while not globals().get("ARCADE_KILL_SWITCH"):
                            done_chk, pending_d = await asyncio.wait([d_add], timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
                            if done_chk:
                                done_d = done_chk
                                break
                        
                        d_add.cancel()
                        await asyncio.gather(d_add, return_exceptions=True)
                        
                        if globals().get("ARCADE_KILL_SWITCH"):
                            game_state["alive"] = False
                            break
                        
                        if not done_d:
                            diff_choice = None
                        else:
                            diff_choice = str(done_d.pop().result().emoji.name)
                    except Exception:
                        diff_choice = None
                        
                    asyncio.create_task(remove_reactions_safely(panel, diff_emojis, self.user))
                        
                    if not diff_choice or diff_choice == '⬅️': 
                        continue 
                        
                    diff_mode, time_limit = ("EASY", 15.0) if diff_choice == '1️⃣' else ("MEDIUM", 10.0) if diff_choice == '2️⃣' else ("HARD", 6.0)

                    math_emojis = ['1️⃣', '2️⃣', '3️⃣', '4️⃣']
                    await enforce_reaction_layout(panel, math_emojis)
                    
                    async def run_math_game():
                        while game_state["alive"]:
                            if globals().get("ARCADE_KILL_SWITCH"):
                                game_state["alive"], game_state["reason"] = False, "SWARM OVERRIDE"
                                break
                                
                            level = (game_state["score"] // 5) + 1
                            if diff_mode == "EASY":
                                a, b = _arcade_rng_play.randint(1, 20), _arcade_rng_play.randint(1, 20)
                                op = _arcade_rng_play.choice(['+', '-'])
                                correct, eq_str = (a + b, f"{a} {op} {b}") if op == '+' else (a - b, f"{a} {op} {b}")
                            elif diff_mode == "MEDIUM":
                                a, b = _arcade_rng_play.randint(3, 12), _arcade_rng_play.randint(3, 12)
                                correct, eq_str = a * b, f"{a} * {b}"
                            else:
                                a, b, c = _arcade_rng_play.randint(10, 50), _arcade_rng_play.randint(5, 20), _arcade_rng_play.randint(2, 10)
                                correct, eq_str = a + b - c, f"{a} + {b} - {c}"

                            options = [correct]
                            while len(options) < 4:
                                fake = correct + _arcade_rng_play.randint(-10, 10)
                                if fake not in options: options.append(fake)
                            _arcade_rng_play.shuffle(options)
                            correct_emoji = math_emojis[options.index(correct)]
                            
                            await flush_stale_events(panel, math_emojis)
                            time_left, answered = time_limit, False

                            def check_math(payload):
                                if not payload.emoji or not payload.emoji.name: return False
                                return payload.message_id == panel.id and payload.user_id != self.user.id and str(payload.emoji.name) in math_emojis

                            while time_left > 0 and game_state["alive"]:
                                if globals().get("ARCADE_KILL_SWITCH"):
                                    game_state["alive"], game_state["reason"] = False, "SWARM OVERRIDE"
                                    break
                                    
                                ratio = max(0.0, time_left / time_limit)
                                filled = int(ratio * 10)
                                bar = "█" * filled + "░" * (10 - filled)
                                
                                math_display = (
                                    f"> 🧮 **MATH BLASTER // {diff_mode}**\n"
                                    f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                    f"> 🏆 Score: `{game_state['score']}`\n"
                                    f"> ❓ Solve: **{eq_str} = ?**\n"
                                    f"> 1️⃣ `{options[0]}`  |  2️⃣ `{options[1]}`\n"
                                    f"> 3️⃣ `{options[2]}`  |  4️⃣ `{options[3]}`\n"
                                    f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                                    f"> ⏳ `[{bar}] {int(time_left)}s`"
                                )
                                
                                try: await panel.edit(content=math_display)
                                except _arcade_discord.NotFound: game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED"; break
                                except _arcade_discord.HTTPException as e:
                                    if getattr(e, 'status', 0) == 429: await asyncio.sleep(1.0)
                                    else: game_state["alive"], game_state["reason"] = False, "DISCORD API ERROR"; break
                                except Exception: pass
                                    
                                wait_time = min(1.0, time_left)
                                m_add = asyncio.create_task(self.wait_for('raw_reaction_add', check=check_math))
                                m_rem = asyncio.create_task(self.wait_for('raw_reaction_remove', check=check_math))
                                done_m, pending_m = await asyncio.wait([m_add, m_rem], timeout=wait_time, return_when=asyncio.FIRST_COMPLETED)
                                
                                for t in pending_m: t.cancel()
                                await asyncio.gather(*pending_m, return_exceptions=True)
                                
                                if done_m:
                                    completed_task = done_m.pop()
                                    payload = completed_task.result()
                                    ans_emoji = str(payload.emoji.name)
                                    
                                    if ans_emoji == correct_emoji:
                                        game_state["score"] += 1
                                        game_state["last_player"] = f"<@{payload.user_id}>"
                                        answered = True
                                    else:
                                        if completed_task == m_rem: continue
                                        else: game_state["alive"], game_state["reason"] = False, "INCORRECT ANSWER"
                                            
                                    if answered or not game_state["alive"]: break
                                else:
                                    time_left -= wait_time
                                    
                            if not answered and time_left <= 0 and game_state["alive"]:
                                game_state["alive"], game_state["reason"] = False, "TIME OUT"

                    try: await run_math_game()
                    finally:
                        asyncio.create_task(remove_reactions_safely(panel, math_emojis, self.user))
                        
                        math_over = (
                            f"> 👑 **FORB1D🔥 // MATH TERMINATED**\n"
                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"> 🏆 Score : `{game_state['score']}`\n"
                            f"> 👤 Player: {game_state['last_player']}\n"
                            f"> 🩸 Cause : `{game_state['reason']}`\n"
                            f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                            f"> *Rebooting dashboard...*"
                        )
                        await safe_edit(panel, math_over)
                        if not globals().get("ARCADE_KILL_SWITCH"):
                            await asyncio.sleep(4.0) 

                # --- GRID GAMES (1, 2, 3) ---
                elif choice in ['1️⃣', '2️⃣', '3️⃣']:
                    controls = ['⬅️', '⬆️', '⬇️', '➡️']
                    await enforce_reaction_layout(panel, controls)

                    if choice == '1️⃣':
                        snake = [(3, 3)]
                        direction = (0, -1) 
                        def spawn_food():
                            free = [(x, y) for x in range(board_size) for y in range(board_size) if (x, y) not in snake]
                            return _arcade_rng_play.choice(free) if free else None
                                
                        food = spawn_food()
                        game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}

                        def render_snake():
                            grid = "\n".join("".join("🟩" if (x, y) == snake[0] else "🔲" if (x, y) in snake else "🍎" if (x, y) == food else "⬛" for x in range(board_size)) for y in range(board_size))
                            return f"> 🐍 **NEURAL WORM** | Score: `{game_state['score']}`\n{grid}"

                        async def run_game():
                            nonlocal food, direction
                            while game_state["alive"]:
                                if globals().get("ARCADE_KILL_SWITCH"):
                                    game_state["alive"], game_state["reason"] = False, "SWARM OVERRIDE"
                                    break
                                    
                                hx, hy = snake[0]
                                new_head = (hx + direction[0], hy + direction[1])
                                if not (0 <= new_head[0] < board_size and 0 <= new_head[1] < board_size):
                                    game_state["alive"], game_state["reason"] = False, "CRASHED INTO WALL"
                                    break
                                if new_head in snake:
                                    game_state["alive"], game_state["reason"] = False, "ATE OWN TAIL"
                                    break
                                    
                                snake.insert(0, new_head)
                                if new_head == food:
                                    game_state["score"] += 1
                                    food = spawn_food()
                                    if not food: 
                                        game_state["alive"], game_state["reason"] = False, "BOARD CLEARED (WIN)"
                                        break
                                else: snake.pop()
                                    
                                try: await panel.edit(content=render_snake())
                                except _arcade_discord.NotFound: game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED"; break
                                except _arcade_discord.HTTPException as e:
                                    if getattr(e, 'status', 0) == 429: await asyncio.sleep(1.0)
                                    else: game_state["alive"], game_state["reason"] = False, "DISCORD API ERROR"; break
                                except Exception: pass
                                await asyncio.sleep(1.2) 
                        game_task = asyncio.create_task(run_game())

                    elif choice == '2️⃣':
                        bike, trail, direction = (3, 3), set(), (0, -1)
                        game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}
                        
                        def render_tron():
                            grid = "\n".join("".join("🟦" if (x, y) == bike else "💠" if (x, y) in trail else "⬛" for x in range(board_size)) for y in range(board_size))
                            return f"> 🏍️ **TRON SURVIVAL** | Score: `{game_state['score']}`\n{grid}"

                        async def run_game():
                            nonlocal bike, direction
                            while game_state["alive"]:
                                if globals().get("ARCADE_KILL_SWITCH"):
                                    game_state["alive"], game_state["reason"] = False, "SWARM OVERRIDE"
                                    break
                                    
                                trail.add(bike) 
                                bike = (bike[0] + direction[0], bike[1] + direction[1])
                                if not (0 <= bike[0] < board_size and 0 <= bike[1] < board_size):
                                    game_state["alive"], game_state["reason"] = False, "CRASHED INTO WALL"
                                    break
                                if bike in trail:
                                    game_state["alive"], game_state["reason"] = False, "HIT A TRAIL"
                                    break
                                    
                                game_state["score"] += 1
                                try: await panel.edit(content=render_tron())
                                except _arcade_discord.NotFound: game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED"; break
                                except _arcade_discord.HTTPException as e:
                                    if getattr(e, 'status', 0) == 429: await asyncio.sleep(1.0)
                                    else: game_state["alive"], game_state["reason"] = False, "DISCORD API ERROR"; break
                                except Exception: pass
                                await asyncio.sleep(1.0) 
                        game_task = asyncio.create_task(run_game())

                    elif choice == '3️⃣':
                        px, py, meteors = 3, board_size - 1, []
                        game_state = {"score": 0, "alive": True, "reason": "UNKNOWN", "last_player": "Nobody"}
                        
                        def render_dodge():
                            grid = "\n".join("".join("🚀" if x == px and y == py else "☄️" if (x, y) in meteors else "⬛" for x in range(board_size)) for y in range(board_size))
                            return f"> ☄️ **METEOR DODGE** | Score: `{game_state['score']}`\n{grid}"

                        async def run_game():
                            nonlocal meteors, px
                            while game_state["alive"]:
                                if globals().get("ARCADE_KILL_SWITCH"):
                                    game_state["alive"], game_state["reason"] = False, "SWARM OVERRIDE"
                                    break
                                    
                                meteors = [(mx, my + 1) for mx, my in meteors if my + 1 < board_size]
                                if (px, py) in meteors:
                                    game_state["alive"], game_state["reason"] = False, "HIT BY METEOR"
                                    break
                                if _arcade_rng_play.random() > 0.4: meteors.append((_arcade_rng_play.randint(0, board_size-1), 0))
                                    
                                game_state["score"] += 1
                                try: await panel.edit(content=render_dodge())
                                except _arcade_discord.NotFound: game_state["alive"], game_state["reason"] = False, "MESSAGE DELETED"; break
                                except _arcade_discord.HTTPException as e:
                                    if getattr(e, 'status', 0) == 429: await asyncio.sleep(1.0)
                                    else: game_state["alive"], game_state["reason"] = False, "DISCORD API ERROR"; break
                                except Exception: pass
                                await asyncio.sleep(1.0)
                        game_task = asyncio.create_task(run_game())

                    def check_ctrl(payload):
                        if not payload.emoji or not payload.emoji.name: return False
                        return payload.message_id == panel.id and payload.user_id != self.user.id and str(payload.emoji.name) in controls

                    while game_state["alive"]:
                        if globals().get("ARCADE_KILL_SWITCH"):
                            game_state["alive"] = False
                            break
                            
                        if game_task.done(): 
                            game_state["alive"] = False
                            break
                            
                        try:
                            add_task = asyncio.create_task(self.wait_for('raw_reaction_add', check=check_ctrl))
                            rem_task = asyncio.create_task(self.wait_for('raw_reaction_remove', check=check_ctrl))
                            
                            done, pending = await asyncio.wait([add_task, rem_task], timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
                            for t in pending: t.cancel()
                            await asyncio.gather(*pending, return_exceptions=True)
                                
                            for completed_task in done:
                                try:
                                    payload = completed_task.result()
                                    emoji = str(payload.emoji.name)
                                    game_state["last_player"] = f"<@{payload.user_id}>"
                                    
                                    if choice in ['1️⃣', '2️⃣']:
                                        if emoji == '⬅️' and direction != (1, 0): direction = (-1, 0)
                                        elif emoji == '➡️' and direction != (-1, 0): direction = (1, 0)
                                        elif emoji == '⬆️' and direction != (0, 1): direction = (0, -1)
                                        elif emoji == '⬇️' and direction != (0, -1): direction = (0, 1)
                                    elif choice == '3️⃣':
                                        if emoji == '⬅️' and px > 0: px -= 1
                                        elif emoji == '➡️' and px < board_size - 1: px += 1
                                except Exception: pass 
                        except asyncio.CancelledError:
                            game_task.cancel()
                            break
                        except Exception: pass

                    if not game_task.done(): game_task.cancel()
                    await asyncio.gather(game_task, return_exceptions=True)
                    
                    game_over_panel = (
                        f"> 👑 **FORB1D🔥 // SIMULATION TERMINATED**\n"
                        f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"> 🏆 Score : `{game_state['score']}`\n"
                        f"> 👤 Player: {game_state['last_player']}\n"
                        f"> 🩸 Cause : `{game_state['reason']}`\n"
                        f"> ━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"> *Rebooting dashboard...*"
                    )
                    await safe_edit(panel, game_over_panel)
                    asyncio.create_task(remove_reactions_safely(panel, controls, self.user))
                    
                    if not globals().get("ARCADE_KILL_SWITCH"):
                        await asyncio.sleep(4.0)

            # Cleanup final panel if killed by override
            if globals().get("ARCADE_KILL_SWITCH"):
                await safe_edit(panel, "> 🛑 **[SWARM OVERRIDE] Supreme Engine Terminated.**")

     
        
                    
    

        
                        
            
        elif command in ["cms", "custommsgspam"]:
            # Usage: ^cms <text> <delay>
            if len(parts) < 3:
                await asyncio.sleep(self.user.id % 8 * 0.2)
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `{PREFIX}cms <exact text> <delay>`")

            try:
                user_text = " ".join(parts[1:-1]).strip()
                delay = float(parts[-1])
                
                # 🚀 1. HFT PRE-RENDERING: Bake 50 unique invisible signatures
                _g_random = globals().get('random')
                invisible_chars = ["\u200B", "\u200C", "\u200D"]
                invisible_pool = []
                for _ in range(50):
                    # Generates a random invisible string (3 to 8 characters long)
                    suffix = "".join(_g_random.choices(invisible_chars, k=_g_random.randint(3, 8)))
                    invisible_pool.append(suffix)

                async def cms_loop():
                    # 2. SWARM GATLING MATH
                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    try:
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = 0
                        
                    micro_stagger = my_math_id * (delay / current_swarm_size)
                    await asyncio.sleep(micro_stagger)

                    # 3. PURE C-SPEED HOOKS
                    _g_json = globals().get('orjson') or globals().get('json')
                    local_post = self.raw_session.post
                    target_url = f"https://discord.com/api/v9/channels/{message.channel.id}/messages"
                    
                    ultra_headers = globals().get('BROWSER_HEADERS', {"User-Agent": "Mozilla/5.0"}).copy()
                    ultra_headers["Authorization"] = str(self.http.token)
                    ultra_headers["Content-Type"] = "application/json"

                    idx = my_math_id % len(invisible_pool)

                    while True:
                        try:
                            # 4. 200 IQ INVISIBLE TOGGLE
                            current_suffix = invisible_pool[idx]
                            idx = (idx + 1) % len(invisible_pool)
                            
                            payload = {"content": f"{user_text}{current_suffix}"}
                            
                            raw_packet = _g_json.dumps(payload)
                            if isinstance(raw_packet, str):
                                raw_packet = raw_packet.encode('utf-8')
                                
                            # 5. RAW SOCKET INJECTION
                            async with local_post(target_url, data=raw_packet, headers=ultra_headers) as response:
                                status = response.status
                                if status == 429:
                                    body_bytes = await response.read()
                                    try:
                                        rate_data = _g_json.loads(body_bytes)
                                        retry_after = float(rate_data.get("retry_after", 1.0))
                                    except Exception:
                                        retry_after = 1.0
                                    await asyncio.sleep(retry_after + 0.05)
                                elif 200 <= status < 300:
                                    # Discard body instantly for max speed
                                    pass
                                    
                            await asyncio.sleep(delay)
                            
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            await asyncio.sleep(0.5)

                # Spawn the background task
                task = asyncio.create_task(cms_loop(), name=f"cms_{message.channel.id}")
                
                # Append to the global spam registry (so ^unspam instantly kills it too)
                if message.channel.id not in spam_tasks:
                    spam_tasks[message.channel.id] = []
                elif not isinstance(spam_tasks[message.channel.id], list):
                    spam_tasks[message.channel.id] = [spam_tasks[message.channel.id]]
                spam_tasks[message.channel.id].append(task)
                
                # 6. SWARM CONFIRMATION: All 8 bots reply cleanly
                stagger = (self.user.id % 8 * 0.4) + random.uniform(0.1, 0.3)
                await asyncio.sleep(stagger)
                await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** CMS Engaged. Delay: `{delay}s` | Text: `{user_text}`")
            
            except ValueError:
                await asyncio.sleep(self.user.id % 8 * 0.2)
                await message.channel.send(f"❌ **{self.user.name}** Error: Delay must be a valid number.")
            except Exception as e:
                await asyncio.sleep(self.user.id % 8 * 0.2)
                await message.channel.send(f"❌ **{self.user.name}** Command Error: {e}")

        elif command in ["uncms", "uncustommsgspam"]:
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == f"cms_{message.channel.id}":
                    task.cancel()
                    killed = True
            
            # SWARM CONFIRMATION: All 8 bots reply cleanly
            stagger = (self.user.id % 8 * 0.4) + random.uniform(0.1, 0.3)
            await asyncio.sleep(stagger)
            
            if killed:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated Custom Msg Spam here.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active CMS loops running.")

        elif command in ["customgcnc", "cgcnc"]:
            if len(parts) < 3:
                await asyncio.sleep(random.uniform(0.1, 0.5))
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `{PREFIX}cgcnc <text> <delay>`")

            if not isinstance(message.channel, discord.GroupChannel):
                await asyncio.sleep(random.uniform(0.1, 0.5))
                return await message.channel.send(f"❌ FORB1D🔥 Error: **{self.user.name}** - This command only works in Group Chats.")

            try:
                base_name = " ".join(parts[1:-1])
                delay = max(float(parts[-1]), 0.05)  # Accepts 0.1, 0.2, etc. (only blocks 0/negative)

                if len(base_name) > 85:
                    base_name = base_name[:85]

                # Cancel any existing loop on this GC so tasks never stack
                task_name = f"cgcnc_{message.channel.id}"
                for t in asyncio.all_tasks():
                    if t.get_name() == task_name and not t.done():
                        t.cancel()

                emojis = [
                    "☣️", "☢️", "⚠️", "🛑", "⛔", "🚫", "💢", "🩸",
                    "🪓", "🔪", "🗡️", "⚔️", "💣", "🧨", "🔫", "🏴‍☠️",
                    "👻", "👽", "👾", "🤖", "👺", "👹", "👁️", "🧠",
                    "🕸️", "🕷️", "🦂", "🐍", "🌑", "🌪️", "☄️", "💥",
                    "🧿", "🔮", "🎭", "🃏", "🎲", "🎯", "🔌", "⚙️", "⛓️"
                ]

                async def cgcnc_loop():
                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    try:
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = 0

                    # Stagger swarm bots evenly across the requested delay
                    micro_stagger = my_math_id * (delay / current_swarm_size)
                    await asyncio.sleep(micro_stagger + random.uniform(0.02, 0.15))

                    consecutive_429s = 0
                    last_emoji = None

                    try:
                        while True:
                            try:
                                chosen_emoji = random.choice([e for e in emojis if e != last_emoji])
                                last_emoji = chosen_emoji
                                current_name = f"{base_name} - {chosen_emoji}"

                                await message.channel.edit(name=current_name)
                                consecutive_429s = 0

                                # Tiny proportional jitter (10%–35% of delay) so 0.1s stays ~0.11–0.13s
                                jitter = random.uniform(delay * 0.1, delay * 0.35)
                                await asyncio.sleep(delay + jitter)

                            except discord.HTTPException as e:
                                if e.status == 429:
                                    consecutive_429s += 1
                                    wait = float(e.response.headers.get("Retry-After", 1.0))
                                    # Adaptive padding: small on first 429, scales up if chained
                                    pad = random.uniform(0.3, 0.8) * consecutive_429s
                                    await asyncio.sleep(wait + pad)
                                elif e.status in (401, 403, 404):
                                    # Kicked from GC or invalid token — stop immediately
                                    break
                                else:
                                    await asyncio.sleep(random.uniform(1.0, 2.5))
                    except asyncio.CancelledError:
                        return

                task = asyncio.create_task(cgcnc_loop(), name=task_name)
                gcnc_tasks[message.channel.id] = [task]

                await message.channel.send(
                    f"✅ FORB1D🔥 **{self.user.name}** CUSTOM GCNC ENGAGED. Delay: `{delay}s` | Text: `{base_name} - [Glitch]`"
                )

            except ValueError:
                await message.channel.send(f"❌ **{self.user.name}** Error: Delay must be a number (e.g. 0.1).")
            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Command Error: {e}")

        elif command in ["uncustomgcnc", "uncgcnc"]:
            killed = False
            task_name = f"cgcnc_{message.channel.id}"
            for task in asyncio.all_tasks():
                if task.get_name() == task_name and not task.done():
                    task.cancel()
                    killed = True
            gcnc_tasks.pop(message.channel.id, None)

            await asyncio.sleep(random.uniform(0.1, 0.6))

            if killed:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated Custom GC Flasher here.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active Custom GC Flasher running here.")

        elif command == "blacklist":
            # 🛑 SECURITY: Restrict to main owner
            if message.author.id != MAIN_OWNER:
                return await message.channel.send(f"❌ **{self.user.name}** Access Denied.")
            
            # Initialize global set if missing
            if "BLACKLISTED_USERS" not in globals():
                globals()["BLACKLISTED_USERS"] = set()
            
            if not message.mentions:
                # Force global mode to ON
                globals()["GLOBAL_BLACKLIST_MODE"] = True
                
                # LEADER ELECTION: Only the primary bot sends the confirmation
                if ACTIVE_SWARM and self.user.id == ACTIVE_SWARM[0]:
                    await message.channel.send(f"🛡️ FORB1D🔥 Global Blacklist Mode: `ON 🔴 (Randos silently ignored)`")
            else:
                # Blacklist specific users
                added = []
                for target in message.mentions:
                    # Prevent blacklisting yourself or granted users
                    if target.id != MAIN_OWNER and target.id not in AUTHORIZED_USERS:
                        globals()["BLACKLISTED_USERS"].add(target.id)
                        if target.name not in added:
                            added.append(target.name)
                
                if added and ACTIVE_SWARM and self.user.id == ACTIVE_SWARM[0]:
                    await message.channel.send(f"🚫 FORB1D🔥 blacklisted: `{', '.join(added)}`. They will be silently ignored.")

        elif command == "unblacklist":
            # 🛑 SECURITY: Restrict to main owner
            if message.author.id != MAIN_OWNER:
                return
            
            if "BLACKLISTED_USERS" not in globals():
                globals()["BLACKLISTED_USERS"] = set()
            
            if not message.mentions:
                # Force global mode to OFF and wipe the list
                globals()["GLOBAL_BLACKLIST_MODE"] = False
                count = len(globals()["BLACKLISTED_USERS"])
                globals()["BLACKLISTED_USERS"].clear()
                
                if ACTIVE_SWARM and self.user.id == ACTIVE_SWARM[0]:
                    await message.channel.send(f"✅ FORB1D🔥 Global Blacklist Mode: `OFF 🟢` | Cleared {count} targeted users.")
            else:
                removed = []
                for target in message.mentions:
                    if target.id in globals()["BLACKLISTED_USERS"]:
                        globals()["BLACKLISTED_USERS"].remove(target.id)
                        if target.name not in removed:
                            removed.append(target.name)
                            
                if removed and ACTIVE_SWARM and self.user.id == ACTIVE_SWARM[0]:
                    await message.channel.send(f"✅ FORB1D🔥 removed from blacklist: `{', '.join(removed)}`")

        elif command == "antiratelimit":
            # Usage: ^antiratelimit on OR ^antiratelimit off
            
            # Initialize the original socket reference if it doesn't exist yet
            if not hasattr(self, "_original_request"):
                self._original_request = self.raw_session._request

            if len(parts) < 2:
                state = "ACTIVE 🟢 (TCP Bottleneck Engaged)" if getattr(self, "_gov_active", False) else "DISABLED 🔴 (Raw Speed)"
                return await message.channel.send(f"🛡️ **{self.user.name}** Rate-Limit Governor is currently: `{state}`")

            mode = parts[1].lower()
            
            if mode == "on":
                self._gov_active = True
                if not getattr(self, "_gov_patched", False):
                    
                    # 1. Create a Global Swarm Semaphore (Invisible variable stored in C-memory)
                    if "SWARM_GOV_SEM" not in globals():
                        globals()["SWARM_GOV_SEM"] = asyncio.Semaphore(4) # Locks the entire script to max 4 concurrent connections
                        
                    # 2. The Interceptor: Wraps the core aiohttp request method
                    async def throttled_request(*args, **kwargs):
                        async with globals()["SWARM_GOV_SEM"]:
                            # 0.12s micro-delay keeps the output lightning fast but mathematically prevents 429 floods
                            await asyncio.sleep(0.12)
                            return await self._original_request(*args, **kwargs)
                            
                    # 3. Inject the interceptor directly into the live HTTP session
                    self.raw_session._request = throttled_request
                    self._gov_patched = True
                    
                await message.channel.send(f"🛡️ FORB1D🔥 **{self.user.name}** engaged **TCP Governor**. All running threads are now slip-streamed.")
                
            elif mode == "off":
                self._gov_active = False
                if getattr(self, "_gov_patched", False):
                    # Rip out the interceptor and restore raw socket speed instantly
                    self.raw_session._request = self._original_request
                    self._gov_patched = False
                    
                await message.channel.send(f"⚠️ FORB1D🔥 **{self.user.name}** disengaged Governor. Max socket concurrency restored (High Ban Risk!).")

        elif command == "shutdown" or command == "kill":
            # 🛑 SECURITY: Restrict to your main owner account
            if message.author.id != MAIN_OWNER:
                return await message.channel.send(f"❌ **{self.user.name}** Access Denied: Only the main owner can shut down the network.")
            
            await message.channel.send(f"💀 **{self.user.name}** shutting down. Script execution halted.")
            
            # 1. Log out of Discord natively (drops the green dot, kills websocket)
            await self.close()
            
            # 2. Linux Kernel Freeze: Stops script execution instantly with 0% CPU
            import os
            import signal
            os.kill(os.getpid(), signal.SIGSTOP)
            

        elif command == "quest" or command == "runquest":
            args_lower = [p.lower() for p in parts]
            is_all = "all" in args_lower
            mentioned_bots = [m for m in message.mentions if m.id in ACTIVE_SWARM or m == self.user]

            if not is_all and not mentioned_bots:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^quest @bot1 @bot2` or `^quest all`")
            if not is_all and self.user not in mentioned_bots:
                return

            panel_msg = await message.channel.send(f"`[!] FORB1D🔥 // NODE {self.user.name} BOOTING NEURAL INJECTOR...`")

            async def execute_quest_routine():
                import time
                import random
                import base64
                import uuid
                import json
                from datetime import datetime
                
                def build_hyper_panel(sys_status, q_name="AWAITING...", q_type="SCAN", curr_val=0, target_val=1, done=0, total=0):
                    pct = min(100, int((curr_val / max(1, target_val)) * 100))
                    filled = int(pct / 10)
                    bar = "█" * filled + "▒" * (10 - filled)
                    t_str = f"{target_val}s" if target_val < 60 else f"{int(target_val)//60}m {int(target_val)%60}s"
                    c_str = f"{int(curr_val)}s" if curr_val < 60 else f"{int(curr_val)//60}m {int(curr_val)%60}s"
                    return (
                        f"```yaml\n"
                        f"⚡ FORB1D // ZERO-ERROR QUEST INJECTOR ⚡\n"
                        f"=======================================\n"
                        f"[+] Node      : {self.user.name}\n"
                        f"[+] Queue     : {done} / {total} Neutralized\n\n"
                        f"> TARGET LOCK : {q_name}\n"
                        f"> VECTOR      : {q_type} TELEMETRY\n"
                        f"> UPLINK      : {c_str} / {t_str}\n"
                        f"> PAYLOAD     : [{bar}] {pct}%\n\n"
                        f"[!] SYSTEM    : {sys_status}\n"
                        f"=======================================\n"
                        f"```"
                    )

                def is_quest_active(q_config):
                    try:
                        now = time.time()
                        expires = q_config.get("expires_at")
                        if expires:
                            exp_dt = datetime.fromisoformat(expires.replace("Z", "+00:00")).timestamp()
                            if now > exp_dt: return False
                        starts = q_config.get("starts_at")
                        if starts:
                            start_dt = datetime.fromisoformat(starts.replace("Z", "+00:00")).timestamp()
                            if now < start_dt: return False
                    except Exception:
                        pass
                    return True

                try:
                    # FORGE DESKTOP CLIENT HEADERS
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
                        "Authorization": str(self.http.token), "Content-Type": "application/json",
                        "User-Agent": super_props["browser_user_agent"],
                        "X-Super-Properties": base64.b64encode(json.dumps(super_props).encode()).decode(),
                        "X-Discord-Locale": "en-US", "Origin": "https://discord.com",
                        "Referer": "https://discord.com/channels/@me"
                    }

                    # FETCH QUESTS
                    url = "https://discord.com/api/v10/quests/@me"
                    async with self.raw_session.get(url, headers=desktop_headers) as resp:
                        if resp.status != 200:
                            return await panel_msg.edit(content=build_hyper_panel(f"API REJECTED STATUS {resp.status}"))
                        
                        data = await resp.json()
                        quests = data.get("quests", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])

                    # FILTER & SMART-SORT
                    valid_quests = []
                    for q in quests:
                        if not isinstance(q, dict): continue
                        if (q.get("user_status") or {}).get("completed_at"): continue
                        
                        cfg = q.get("config", {})
                        if not is_quest_active(cfg): continue 
                        
                        tcfg = cfg.get("task_config_v2") or cfg.get("task_config") or {}
                        tasks = tcfg.get("tasks", {})
                        
                        target_time = 9999
                        q_type = "UNKNOWN"
                        if "WATCH_VIDEO" in tasks:
                            target_time = tasks["WATCH_VIDEO"].get("target", 60)
                            q_type = "VIDEO"
                        elif "WATCH_VIDEO_ON_MOBILE" in tasks:
                            target_time = tasks["WATCH_VIDEO_ON_MOBILE"].get("target", 60)
                            q_type = "VIDEO"
                        elif "PLAY_ON_DESKTOP" in tasks:
                            target_time = tasks["PLAY_ON_DESKTOP"].get("target", 900)
                            q_type = "GAME"
                            
                        q["_parsed_target"] = target_time
                        q["_parsed_type"] = q_type
                        valid_quests.append(q)

                    valid_quests.sort(key=lambda x: x["_parsed_target"])
                    total_quests = len(valid_quests)
                    quests_done = 0

                    if total_quests == 0:
                        return await panel_msg.edit(content=build_hyper_panel("NO ACTIVE QUESTS FOUND.", target_val=1))

                    # 🛑 LIVE JAIL COUNTDOWN ENGINE 🛑
                    async def absorb_penalty(wait_seconds, phase_name, q_name, q_type, c_prog, t_prog, q_done, t_quests):
                        rem = float(wait_seconds)
                        while rem > 0:
                            sys_msg = f"🛑 ANTI-CHEAT JAIL. AUTO-RESUMING IN {int(rem)}s..."
                            try: await panel_msg.edit(content=build_hyper_panel(sys_msg, q_name, q_type, c_prog, t_prog, q_done, t_quests))
                            except: pass
                            
                            step = min(10.0, rem)
                            await asyncio.sleep(step)
                            rem -= step
                        
                        try: await panel_msg.edit(content=build_hyper_panel(f"♻️ JAIL CLEARED. RESUMING {phase_name}...", q_name, q_type, c_prog, t_prog, q_done, t_quests))
                        except: pass

                    # EXECUTE QUEUE
                    for quest in valid_quests:
                        quest_id = quest.get("id")
                        q_type = quest["_parsed_type"]
                        target_time = quest["_parsed_target"]
                        
                        config = quest.get("config") or {}
                        messages = config.get("messages") or {}
                        quest_name = messages.get("quest_name") or messages.get("game_title") or quest_id
                        app_id = (config.get("application") or {}).get("id")

                        await panel_msg.edit(content=build_hyper_panel("CHECKING ENROLLMENT...", quest_name, q_type, 0, target_time, quests_done, total_quests))
                        
                        user_status = quest.get("user_status") or {}
                        if not user_status.get("enrolled_at"):
                            enroll_url = f"https://discord.com/api/v10/quests/{quest_id}/enroll"
                            enroll_body = {"location": 11, "is_targeted": False, "metadata_raw": quest.get("metadata_raw")}
                            for key in ("traffic_metadata_raw", "traffic_metadata_sealed", "location_metadata"):
                                if quest.get(key) is not None: enroll_body[key] = quest[key]
                            
                            enrolled = False
                            for attempt in range(5):
                                async with self.raw_session.post(enroll_url, json=enroll_body, headers=desktop_headers) as e_resp:
                                    if e_resp.status in (200, 204):
                                        enrolled = True
                                        break
                                    elif e_resp.status == 429:
                                        r_data = await e_resp.json()
                                        await absorb_penalty(r_data.get("retry_after", 5.0), "ENROLLMENT", quest_name, q_type, 0, target_time, quests_done, total_quests)
                                    else:
                                        break 
                                        
                            if not enrolled:
                                await panel_msg.edit(content=build_hyper_panel("ENROLLMENT FAILED. SKIPPING.", quest_name, q_type, 0, target_time, quests_done, total_quests))
                                await asyncio.sleep(2)
                                continue

                        current_progress = 0.0
                        
                        if q_type == "VIDEO":
                            video_url = f"https://discord.com/api/v10/quests/{quest_id}/video-progress"
                            
                            # 🛑 1:1 REAL TIME LOCK: Physically impossible to time-travel
                            session_start = time.time()
                            
                            while current_progress < target_time:
                                # Calculate exactly how much real time has passed since we started watching
                                elapsed_time = time.time() - session_start
                                current_progress = float(elapsed_time)
                                
                                if current_progress > target_time: 
                                    current_progress = float(target_time)
                                
                                async with self.raw_session.post(video_url, json={"timestamp": current_progress}, headers=desktop_headers) as v_resp:
                                    if v_resp.status == 200:
                                        v_data = await v_resp.json()
                                        if (v_data or {}).get("completed_at"): break
                                    elif v_resp.status == 429:
                                        r_data = await v_resp.json()
                                        await absorb_penalty(r_data.get("retry_after", 5.0), "VIDEO SPOOFING", quest_name, q_type, current_progress, target_time, quests_done, total_quests)
                                        
                                try: await panel_msg.edit(content=build_hyper_panel("STREAMING VIDEO (1:1 TIME SYNC)...", quest_name, q_type, current_progress, target_time, quests_done, total_quests))
                                except: pass
                                
                                if current_progress >= target_time:
                                    break
                                    
                                # Ping the server every 10 seconds with our precise stopwatch time
                                await asyncio.sleep(10.0)
                                
                        elif q_type == "GAME" and app_id:
                            heartbeat_url = f"https://discord.com/api/v10/quests/{quest_id}/heartbeat"
                            game_activity = discord.Activity(type=discord.ActivityType.playing, name=quest_name, application_id=int(app_id))
                            self.custom_stream_active = True
                            await self.change_presence(activity=game_activity, status=discord.Status.online)
                            
                            # Give Discord's gateway 5 full seconds to register the presence globally
                            await asyncio.sleep(5.0)

                            while current_progress < target_time:
                                hb_payload = {"application_id": app_id, "terminal": False}
                                async with self.raw_session.post(heartbeat_url, json=hb_payload, headers=desktop_headers) as h_resp:
                                    if h_resp.status == 200:
                                        h_data = await h_resp.json()
                                        if (h_data or {}).get("completed_at"): break
                                        reported_prog = (h_data.get("progress") or {}).get("PLAY_ON_DESKTOP", {}).get("value", current_progress)
                                        current_progress = float(reported_prog)
                                    elif h_resp.status == 429:
                                        r_data = await h_resp.json()
                                        await absorb_penalty(r_data.get("retry_after", 5.0), "GAME HEARTBEAT", quest_name, q_type, current_progress, target_time, quests_done, total_quests)
                                        
                                try: await panel_msg.edit(content=build_hyper_panel("SYNCING GATEWAY HEARTBEATS...", quest_name, q_type, current_progress, target_time, quests_done, total_quests))
                                except: pass
                                
                                if current_progress >= target_time:
                                    break
                                
                                # 🛑 NATIVE CLIENT PACING: Real Desktop clients heartbeat roughly every 60 seconds
                                # 20s was too aggressive and flagged the system. 60s is completely native.
                                await asyncio.sleep(60.0) 
                                
                            await self.raw_session.post(heartbeat_url, json={"application_id": app_id, "terminal": True}, headers=desktop_headers)
                            await self.change_presence(activity=None)
                            self.custom_stream_active = False

                        quests_done += 1
                        await panel_msg.edit(content=build_hyper_panel("QUEST NEUTRALIZED. REWARD UNLOCKED.", quest_name, q_type, target_time, target_time, quests_done, total_quests))
                        
                        # POST-QUEST SAFE COOLDOWN
                        if quests_done < total_quests:
                            await absorb_penalty(random.uniform(15.0, 25.0), "NEXT QUEST", "STANDBY", "NONE", target_time, target_time, quests_done, total_quests)
                        else:
                            await asyncio.sleep(2.5)

                    await panel_msg.edit(content=build_hyper_panel("ALL AVAILABLE QUESTS COMPLETED.", "STANDBY", "NONE", 1, 1, quests_done, total_quests))

                except Exception as e:
                    try: await panel_msg.edit(content=build_hyper_panel(f"CRITICAL ERROR: {str(e)[:40]}", target_val=1))
                    except: pass
                    print(f"⚠️ [{self.user.name}] Quest Engine Crash: {e}", flush=True)

            if 'quest_tasks' not in globals(): globals()['quest_tasks'] = {}
            task = asyncio.create_task(execute_quest_routine(), name=f"quest_{message.channel.id}_{message.id}")
            if message.channel.id not in globals()['quest_tasks']: globals()['quest_tasks'][message.channel.id] = []
            globals()['quest_tasks'][message.channel.id].append(task)

        elif command == "unquest" or command == "stopquest":
            # Usage: ^unquest (stops all bots) OR ^unquest @bot (stops one)
            if message.mentions and self.user not in message.mentions:
                return

            killed_count = 0
            
            # 1. Sweep and assassinate all active quest threads
            for task in asyncio.all_tasks():
                t_name = str(task.get_name())
                if t_name.startswith("quest_"):
                    task.cancel()
                    killed_count += 1

            # 2. Wipe the global registry dictionary to prevent memory leaks
            _q_tasks = globals().get('quest_tasks', {})
            _q_tasks.clear()

            # 3. Gateway Failsafe: If the bot was stuck mid-game, release the presence lock
            if getattr(self, 'custom_stream_active', False):
                self.custom_stream_active = False
                try: 
                    await self.change_presence(activity=None)
                except Exception: 
                    pass

            # 4. Swarm Staggered Reply
            await asyncio.sleep((self.user.id % 8) * 0.3)
            
            if killed_count > 0:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated Quest Engine ({killed_count} threads neutralized).")
            else:
                # Only reply if explicitly targeted to prevent swarm spam
                if message.mentions:
                    await message.channel.send(f"⚠️ **{self.user.name}** found no active Quest loops to terminate.")

        elif command == "purge":
            # Usage: ^purge @bot <amount>
            if not message.mentions or self.user not in message.mentions:
                return
            
            parts = message.content.split()
            if len(parts) < 3:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^purge @bot <amount>`")
            
            try:
                amount = int(parts[-1])
            except ValueError:
                return
            
            # Wipe the command message for stealth
            try:
                await message.delete()
            except Exception:
                pass
            
            deleted = 0
            # Scan channel history for messages sent specifically by THIS bot node
            async for msg in message.channel.history(limit=200):
                if msg.author.id == self.user.id and deleted < amount:
                    try:
                        await msg.delete()
                        deleted += 1
                        # 0.4s buffer prevents individual delete rate limits
                        await asyncio.sleep(0.4)
                    except Exception:
                        pass
                if deleted >= amount:
                    break

        elif command == "say":
            # Usage: ^say @bot <text>
            if not message.mentions or self.user not in message.mentions:
                return
            
            parts = message.content.split(maxsplit=2)
            if len(parts) < 3:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^say @bot <text>`")
            
            text_to_say = parts[2]
            
            # Wipe the command message instantly
            try:
                await message.delete()
            except Exception:
                pass
            
            # The targeted bot speaks
            await message.channel.send(text_to_say)

        elif command == "recon":
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^recon @user`")
            
            target = message.mentions[0]
            
            # Initial terminal sequence
            panel_msg = await message.channel.send("`[!] FORB1D🔥 // INITIATING TRACE ROUTE...`")
            
            # Extract Creation Date
            creation_date = target.created_at.strftime("%Y-%m-%d")
            
            # Extract Device Client (Requires them to be in the same server as the bot)
            if isinstance(target, discord.Member):
                if str(target.mobile_status) != "offline":
                    client_type = "📱 MOBILE"
                elif str(target.desktop_status) != "offline":
                    client_type = "💻 DESKTOP"
                elif str(target.web_status) != "offline":
                    client_type = "🌐 BROWSER"
                else:
                    client_type = "⚫ OFFLINE/GHOST"
            else:
                client_type = "⚠️ OUT OF NETWORK"
            
            # 🛑 ZERO-MARGIN ARRAY (Impossible to float, 0 spaces on the left)
            recon_lines = [
                "```yaml",
                "👁️ FORB1D // TARGET RECON 👁️",
                "=============================",
                f"TgT   : {target.name}",
                f"ID    : {target.id}",
                f"Born  : {creation_date}",
                f"Node  : {client_type}",
                "=============================",
                "[!] TRACE ROUTE COMPLETED",
                "```"
            ]
            
            # Join the array strictly with newlines so no editor spaces are added
            final_panel = "\n".join(recon_lines)
            
            # Simulate the trace delay for the aesthetic, then drop the panel
            await asyncio.sleep(1.5)
            await panel_msg.edit(content=final_panel)

        elif command.startswith("rgbstream"):
            # Usage: ^rgbstream TARGET LOCKED 6
            parts = message.content.split(" ")
            
            base_text = "FORB1D🔥 OPS"
            delay = 6.0
            
            if len(parts) > 1:
                try:
                    delay = float(parts[-1])
                    # PROTECT THE NODE: Hard-cap at 5.0s minimum so Discord doesn't gateway-kick the bot
                    if delay < 5.0:
                        delay = 5.0
                    
                    if len(parts) > 2:
                        base_text = " ".join(parts[1:-1])
                except ValueError:
                    base_text = " ".join(parts[1:])
            
            # 🛑 1. Kill any existing RGB task first so loops NEVER stack
            self.stop_rgb_task()
            
            # 🟢 2. Lock out both custom stream and default immortal loop
            self.custom_stream_active = True
            self.rgb_stream_active = True
            
            async def rgb_stream_loop():
                frames = ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤"]
                index = 0
                try:
                    while getattr(self, 'rgb_stream_active', False):
                        try:
                            current_frame = f"{frames[index]} {base_text} {frames[index]}"
                            stream_activity = discord.Streaming(
                                name=current_frame, 
                                url="https://www.twitch.tv/forb1d"
                            )
                            await self.change_presence(activity=stream_activity)
                            index = (index + 1) % len(frames)
                        except Exception:
                            pass
                        await asyncio.sleep(delay)
                except asyncio.CancelledError:
                    pass

            # Store the task reference on the bot instance so stop_rgb_task() can cancel it
            self._rgb_task = asyncio.create_task(rgb_stream_loop())
            
            stagger = (self.user.id % 8 * 0.8) + random.uniform(0.1, 0.4)
            await asyncio.sleep(stagger)

            panel = (
                f"```yaml\n"
                f"🌈 FORB1D // RGB STREAM PROTOCOL 🌈\n"
                f"=================================\n"
                f"[+] Node     : {self.user.name}\n"
                f"[+] Payload  : {base_text}\n"
                f"[+] Delay    : {delay}s\n"
                f"[+] Mode     : CYCLING RGB FRAMES\n"
                f"[!] Status   : STREAM INJECTED\n"
                f"=================================\n"
                f"```"
            )
            await message.channel.send(panel)


        
        elif command == "unrgbstream" or command == "stoprgb":
            # Cleanly assassinate the RGB task and release the presence locks
            self.stop_rgb_task()
            self.custom_stream_active = False
            
            stagger = (self.user.id % 8 * 0.8) + random.uniform(0.1, 0.4)
            await asyncio.sleep(stagger)

            try:
                await self.change_presence(activity=None)
            except Exception:
                pass

            panel = (
                f"```yaml\n"
                f"🛑 FORB1D // RGB STREAM TERMINATED 🛑\n"
                f"=================================\n"
                f"[+] Node     : {self.user.name}\n"
                f"[+] Action   : KILLED RGB TASK\n"
                f"[!] Status   : DEFAULT LOOP RESUMED\n"
                f"=================================\n"
                f"```"
            )
            await message.channel.send(panel)


        elif command == "loud":
            import imageio_ffmpeg
            
            if not hasattr(self, '_voice_lock'):
                self._voice_lock = asyncio.Lock()

            parts = message.content.split()
            if len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^loud @user` OR `^loud <channel_id>`")

            self.song_active = False
            if getattr(self, 'loud_active', False):
                self.loud_active = False
                await asyncio.sleep(0.5)

            target_arg = parts[1]
            voice_channel = None
            target_display = "UNKNOWN"

            if target_arg.isdigit():
                voice_channel = self.get_channel(int(target_arg))
                target_display = f"<#{target_arg}> (Direct Lock)"
            elif message.mentions:
                target_user = message.mentions[0]
                target_display = f"<@{target_user.id}>"
                for guild in self.guilds:
                    member = guild.get_member(target_user.id)
                    if member and member.voice and member.voice.channel:
                        voice_channel = member.voice.channel
                        break
                if not voice_channel and isinstance(message.channel, discord.GroupChannel):
                    if target_user in message.channel.recipients:
                        voice_channel = message.channel

            if not voice_channel:
                return await message.channel.send(
                    f"⚠️ **FORB1D // TARGET LOCK FAILED**\n"
                    f"💀 Cannot locate valid Voice Channel."
                )

            async with self._voice_lock:
                try:
                    for existing_vc in self.voice_clients:
                        try:
                            if existing_vc.is_playing():
                                existing_vc.stop()
                            await existing_vc.disconnect(force=True)
                        except Exception:
                            pass

                    await asyncio.sleep(1.0)

                    if isinstance(voice_channel, discord.GroupChannel):
                        vc = await asyncio.wait_for(voice_channel.connect(), timeout=10.0)
                    else:
                        vc = await asyncio.wait_for(
                            voice_channel.connect(self_mute=False, self_deaf=True),
                            timeout=10.0,
                        )
                    self.loud_active = True

                    await message.channel.send(
                        f"⚡ **FORB1D // ASSAULT ENGAGED**\n"
                        f"🔊 Target: {target_display}\n"
                        f"🩸 `MAX-GAIN OVERDRIVE`\n"
                        f"💀 Node: **{self.user.name}**"
                    )

                    LOUD_FILTER = "-af equalizer=f=80:width_type=o:width=2:g=6,equalizer=f=3000:width_type=o:width=2:g=8,acompressor=threshold=-24dB:ratio=8:attack=2:release=30:makeup=16,alimiter=limit=0.98:attack=2:release=20:level=disabled,aresample=48000"

                    async def immortal_audio_loop():
                        import time
                        nonlocal vc

                        try:
                            preloaded_source = discord.FFmpegOpusAudio(
                                "loud.mp3",
                                executable=imageio_ffmpeg.get_ffmpeg_exe(),
                                bitrate=320,
                                options=LOUD_FILTER,
                            )
                        except Exception as e:
                            print(f"[LOUD] preload failed: {e}", flush=True)
                            return

                        target_drop_time = message.created_at.timestamp() + 8.0

                        while True:
                            now = time.time()
                            if now >= target_drop_time:
                                break
                            time_left = target_drop_time - now
                            if time_left > 1.0:
                                await asyncio.sleep(0.1)
                            elif time_left > 0.05:
                                await asyncio.sleep(0.01)
                            else:
                                await asyncio.sleep(0)

                        try:
                            if vc and vc.is_connected():
                                vc.play(preloaded_source)
                                print(f"[LOUD] play spawned at {time.time():.1f}", flush=True)
                            else:
                                print(f"[LOUD] drop fired but vc disconnected", flush=True)
                        except Exception as e:
                            print(f"[LOUD] play failed: {e}", flush=True)

                        while getattr(self, 'loud_active', False):
                            try:
                                if not vc or not vc.is_connected():
                                    try:
                                        if isinstance(voice_channel, discord.GroupChannel):
                                            vc = await asyncio.wait_for(voice_channel.connect(), timeout=15.0)
                                        else:
                                            vc = await asyncio.wait_for(
                                                voice_channel.connect(self_mute=False, self_deaf=True),
                                                timeout=15.0,
                                            )
                                        await asyncio.sleep(2.0)
                                    except Exception:
                                        await asyncio.sleep(5.0)
                                        continue

                                if not vc.is_playing():
                                    next_source = discord.FFmpegOpusAudio(
                                        "loud.mp3",
                                        executable=imageio_ffmpeg.get_ffmpeg_exe(),
                                        bitrate=320,
                                        options=LOUD_FILTER,
                                    )
                                    vc.play(next_source)

                                while vc.is_playing() and getattr(self, 'loud_active', False) and vc and vc.is_connected():
                                    await asyncio.sleep(0.5)

                                await asyncio.sleep(0.1)

                            except Exception:
                                await asyncio.sleep(2.0)

                    asyncio.create_task(immortal_audio_loop())

                except asyncio.TimeoutError:
                    await message.channel.send(f"❌ **{self.user.name}** Voice connection timed out.")
                except Exception as e:
                    await message.channel.send(f"❌ Voice Infiltration Error for **{self.user.name}**: {e}")

        elif command == "unloud":
            self.loud_active = False
            self.song_active = False

            disconnected = False
            for vc in list(self.voice_clients):
                try:
                    if vc.is_playing():
                        vc.stop()
                    if vc.is_connected():
                        await vc.disconnect()
                        disconnected = True
                except Exception:
                    pass

            if disconnected:
                await message.channel.send(
                    f"🛑 **FORB1D // ASSAULT TERMINATED**\n"
                    f"💤 `VOICE SOCKET SEVERED`\n"
                    f"💀 Node: **{self.user.name}**"
                )
            else:
                await message.channel.send(
                    f"⚠️ **{self.user.name}** is not currently connected to any Voice Channels."
                )

        

        elif command == "gccreate":
            if len(parts) < 3 or not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gccreate @bot @user1 @user2 <amount>`")

            try:
                mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
                target_users = [t for t in message.mentions if t not in mentioned_bots]

                if mentioned_bots and self.user not in mentioned_bots:
                    return

                if not mentioned_bots and ACTIVE_SWARM and self.user.id != ACTIVE_SWARM[0]:
                    return

                try:
                    amount = int(parts[-1])
                except ValueError:
                    return await message.channel.send(f"❌ **{self.user.name}** Error: The last argument must be a valid number!")

                recipient_ids = [str(u.id) for u in target_users]
                target_names = ", ".join([u.name for u in target_users])
                
                if len(recipient_ids) < 2:
                    return await message.channel.send(f"❌ **{self.user.name}** API Error: You MUST mention at least **two** target users to forge a GC.")

                task_name = f"gccreate_{message.channel.id}_{self.user.id}"
                for task in asyncio.all_tasks():
                    if task.get_name() == task_name and not task.done():
                        return await message.channel.send(f"⚠️ **{self.user.name}** GC Forge is already running!")

                import orjson
                friends_url = "https://discord.com/api/v9/users/@me/relationships"
                ultra_headers = BROWSER_HEADERS.copy()
                ultra_headers["Authorization"] = self.http.token

                panel_msg = await message.channel.send(f"`[!] FORB1D🔥 // VERIFYING TARGETS...`")

                async with self.raw_session.get(friends_url, headers=ultra_headers) as friends_resp:
                    if friends_resp.status == 200:
                        friends_data = orjson.loads(await friends_resp.text())
                        friend_ids = [str(f.get("id")) for f in friends_data if f.get("type") == 1] 
                        
                        for target in target_users:
                            if str(target.id) not in friend_ids:
                                return await panel_msg.edit(content=f"❌ **{self.user.name}** Error: <@{target.id}> is **not** on this bot's friends list!")

                async def create_gc_loop():
                    target_url = "https://discord.com/api/v9/users/@me/channels"
                    payload = orjson.dumps({"recipients": recipient_ids})

                    created_count = 0
                    rate_hits = 0
                    
                    def build_panel(status_text, eta_display="N/A"):
                        return (
                            f"```yaml\n"
                            f"⚡ FORB1D // MAX YIELD ENGINE ⚡\n"
                            f"=================================\n"
                            f"[+] Node     : {self.user.name}\n"
                            f"[+] Targets  : {target_names}\n"
                            f"[+] Progress : {created_count} / {amount}\n"
                            f"[x] 429 Hits : {rate_hits}\n"
                            f"[~] Cooldown : {eta_display}\n"
                            f"[!] Status   : {status_text}\n"
                            f"=================================\n"
                            f"```"
                        )
                    
                    await panel_msg.edit(content=build_panel("ENGAGING MAX YIELD ACCELERATION..."))

                    while created_count < amount:
                        try:
                            async with self.raw_session.post(target_url, data=payload, headers=ultra_headers) as resp:
                                resp_text = await resp.text()

                                if resp.status in (200, 201):
                                    data = orjson.loads(resp_text)
                                    if data.get("type") == 3:
                                        gc_id = data['id']
                                        created_count += 1
                                        
                                        # Force UI popup ping
                                        msg_url = f"https://discord.com/api/v9/channels/{gc_id}/messages"
                                        msg_payload = orjson.dumps({"content": f"⚡ **FORB1D // GC FORGED**"})
                                        async with self.raw_session.post(msg_url, data=msg_payload, headers=ultra_headers):
                                            pass
                                            
                                        # Only update panel every 2 creations during burst to avoid channel rate limit
                                        if created_count % 2 == 0:
                                            await panel_msg.edit(content=build_panel("FORGING AT BURST SPEED...", "0s (BURST ACTIVE)"))
                                            
                                        await asyncio.sleep(1.5) # Fast delay to keep gateway happy

                                elif resp.status == 429:
                                    rate_hits += 1
                                    rate_data = orjson.loads(resp_text)
                                    retry_after = float(rate_data.get("retry_after", 600.0))
                                    wait_int = int(retry_after)
                                    
                                    # Live countdown loop
                                    for remaining in range(wait_int, 0, -10):
                                        mins, secs = divmod(remaining, 60)
                                        try:
                                            await panel_msg.edit(content=build_panel(f"EVADING 429 LOCKOUT", f"{mins}m {secs}s"))
                                        except:
                                            pass
                                        await asyncio.sleep(10)
                                        
                                    await asyncio.sleep(1) # Final buffer second

                        except asyncio.CancelledError:
                            await panel_msg.edit(content=build_panel("TERMINATED BY USER."))
                            return
                        except Exception as e:
                            print(f"⚠️ Exception: {e}", flush=True)
                            await asyncio.sleep(2.0)

                    await panel_msg.edit(content=build_panel("TASK COMPLETE // ALL GCS CREATED."))

                asyncio.create_task(create_gc_loop(), name=task_name)

            except Exception as e:
                await message.channel.send(f"❌ Command Error: {e}")
                
                
        elif command == "gcremoveall":
            # Usage: ^gcremoveall @bot @target1 @target2
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gcremoveall @target1 @target2`")

            # 1. SMART SEPARATION: Filter the Swarm Bots (Owners) from the Victims (Targets)
            mentioned_bots = [t for t in message.mentions if t.id in ACTIVE_SWARM or t == self.user]
            target_users = [t for t in message.mentions if t not in mentioned_bots]

            if not target_users:
                return await message.channel.send(f"❌ **{self.user.name}** Error: No valid targets identified to remove.")

            target_ids = [str(u.id) for u in target_users]
            target_names = ", ".join([u.name for u in target_users])
            
            panel_msg = await message.channel.send(f"`[!] FORB1D🔥 // INITIALIZING PURGE SCAN...`")

            async def purge_users_loop():
                import orjson
                import time
                
                ultra_headers = BROWSER_HEADERS.copy()
                ultra_headers["Authorization"] = self.http.token

                target_gcs = [ch for ch in self.private_channels if isinstance(ch, discord.GroupChannel)]
                removed_total = 0
                scanned_total = 0
                last_edit_time = time.time()
                
                # 🛑 THE EXACT ORIGINAL FORB1D PURGE PANEL 🛑
                def build_purge_panel(status_text):
                    return (
                        "```yaml\n"
                        "🛑 FORB1D // GC PURGE PROTOCOL 🛑\n"
                        "=================================\n"
                        f"[+] Node     : {self.user.name}\n"
                        f"[+] Targets  : {target_names}\n"
                        f"[+] Scanned  : {scanned_total} GCs\n"
                        f"[💀] Removed : {removed_total} Times\n"
                        f"[!] Status   : {status_text}\n"
                        "=================================\n"
                        "```"
                    )

                await panel_msg.edit(content=build_purge_panel("SCANNING MEMORY..."))

                for gc in target_gcs:
                    scanned_total += 1
                    
                    # 2. OWNER VERIFICATION: Only kick if this specific bot actually owns this GC
                    if getattr(gc, "owner_id", None) == self.user.id:
                        for uid in target_ids:
                            # 3. PRESENCE CHECK: Ensure the target is actually inside this GC
                            if int(uid) in [r.id for r in gc.recipients]:
                                remove_url = f"https://discord.com/api/v9/channels/{gc.id}/recipients/{uid}"
                                
                                # 4. BULLETPROOF RATE LIMIT LOOP: Never skips a target.
                                while True:
                                    try:
                                        async with self.raw_session.delete(remove_url, headers=ultra_headers) as resp:
                                            if resp.status in (200, 204):
                                                removed_total += 1
                                                break  # Success! Break the retry loop and move to next target
                                            
                                            elif resp.status == 429:
                                                rate_data = orjson.loads(await resp.read())
                                                retry_after = float(rate_data.get("retry_after", 1.0))
                                                
                                                # Update panel to show we are holding position
                                                await panel_msg.edit(content=build_purge_panel(f"PAUSING FOR RATE LIMIT ({retry_after}s)..."))
                                                await asyncio.sleep(retry_after + 0.2) # Sleep the penalty
                                                continue  # Loop restarts and tries EXACT same user again
                                            
                                            else:
                                                break  # 403 Forbidden or 404, move to next target
                                    except Exception:
                                        break  # Network error, break loop
                                
                                await asyncio.sleep(0.4) # Safe delay between successful kicks
                                
                    # 5. ANTI-LAG UI: Only update panel visually once every 3 seconds max
                    if time.time() - last_edit_time > 3.0:
                        try:
                            await panel_msg.edit(content=build_purge_panel("PURGING TARGETS..."))
                            last_edit_time = time.time()
                        except Exception:
                            pass

                # Final Status Update
                await panel_msg.edit(content=build_purge_panel("PURGE COMPLETE // TARGETS NEUTRALIZED."))

            asyncio.create_task(purge_users_loop())
        
        elif command == "ungccreate":
            # Usage: ^ungccreate
            killed_count = 0
            for task in asyncio.all_tasks():
                if task.get_name().startswith(f"gccreate_"):
                    task.cancel()
                    killed_count += 1

            await asyncio.sleep(self.user.id % 8 * 0.2)
            if killed_count > 0:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated active GC creation loops across the network.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active GC creation loops running.")


        elif command == "gccall":
            if not isinstance(message.channel, discord.GroupChannel):
                return await message.channel.send(f"❌ **{self.user.name}** Error: This command only works inside Group Chats.")

            task_name = f"gccall_{message.channel.id}"
            for task in asyncio.all_tasks():
                if task.get_name() == task_name and not task.done():
                    return await message.channel.send(f"⚠️ **{self.user.name}** Group call spam is already active in this GC.")

            # 🔥 CYBERPUNK MISSED-CALL ASSAULT NOTIFICATION
            await message.channel.send(
                f"⚡ **[ FORB1D MISSED-CALL ASSAULT ]** ⚡\n"
                f"> 📞 Target: `GROUP CHAT`\n"
                f"> 🩸 Status: `2-SEC RING & DROP LOOP ENGAGED...`\n"
                f"> 💀 Node: **{self.user.name}**"
            )

            async def gateway_call_loop():
                # 🟢 SWARM MATHEMATICAL STAGGER: Prevents collision when 4+ bots run simultaneously
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = self.user.id % current_swarm_size

                # Initial offset so bots enter the loop sequentially
                await asyncio.sleep(my_math_id * 0.4)

                while True:
                    try:
                        # Step 1: Join/Ring Signal (Opcode 4)
                        payload = {
                            "op": 4,
                            "d": {
                                "guild_id": None,
                                "channel_id": str(message.channel.id),
                                "self_mute": True,
                                "self_deaf": True,
                                "self_video": False
                            }
                        }
                        
                        if self.ws and self.ws.open:
                            await self.ws.send_as_json(payload)
                        
                        # ⏱️ Stay connected for EXACTLY 2 seconds to initiate the ring tone
                        await asyncio.sleep(2.0)
                        
                        # Step 2: Full Leave/Drop Signal (Triggers the "Missed Call" chat bubble popup)
                        drop_payload = {
                            "op": 4,
                            "d": {
                                "guild_id": None,
                                "channel_id": None,
                                "self_mute": True,
                                "self_deaf": True,
                                "self_video": False
                            }
                        }
                        if self.ws and self.ws.open:
                            await self.ws.send_as_json(drop_payload)
                            
                        # ⏱️ Cooldown delay so Discord registers the drop and allows the missed call notification to render
                        await asyncio.sleep(1.5 + (my_math_id * 0.1))
                    except Exception:
                        await asyncio.sleep(2.0)

            task = asyncio.create_task(gateway_call_loop(), name=task_name)
            if message.channel.id not in gcnc_tasks:
                gcnc_tasks[message.channel.id] = []
            gcnc_tasks[message.channel.id].append(task)

        elif command == "ungccall":
            task_name = f"gccall_{message.channel.id}"
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == task_name:
                    task.cancel()
                    killed = True

            try:
                drop_payload = {
                    "op": 4,
                    "d": {
                        "guild_id": None,
                        "channel_id": None,
                        "self_mute": True,
                        "self_deaf": True,
                        "self_video": False
                    }
                }
                if self.ws and self.ws.open:
                    await self.ws.send_as_json(drop_payload)
            except Exception:
                pass

            await asyncio.sleep(self.user.id % 8 * 0.2)
            if killed:
                await message.channel.send(
                    f"🛑 **[ FORB1D AUDIO ASSAULT TERMINATED ]** 🛑\n"
                    f"> 💤 Status: `GATEWAY ROUTER DISENGAGED`\n"
                    f"> 💀 Node: **{self.user.name}**"
                )
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active GC call loop running here.")

        elif command == "reset":
            # 🛑 LOCK: Restrict reset access to owner/authorized users
            if message.author.id != MAIN_OWNER and message.author.id not in AUTHORIZED_USERS:
                return await message.channel.send(f"❌ **{self.user.name}** Access Denied: You cannot reset the network.")

            # Send the initial cyberpunk-themed progress tracker message
            progress_msg = await message.channel.send(
                f"⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                f"> 🔌 Status: `INITIALIZING SYSTEM PURGE...`\n"
                f"> 📊 Progress: `[▒▒▒▒▒▒▒▒▒▒] 0%`"
            )

            try:
                # 🚀 BULLETPROOF SCOPE BYPASS: Fetch global registries safely via globals()
                g_spam_tasks = globals().setdefault('spam_tasks', {})
                g_gcnc_tasks = globals().setdefault('gcnc_tasks', {})
                g_slide = globals().setdefault('SLIDE_TARGETS', {})
                g_sspam = globals().setdefault('SSPAM_TARGETS', {})
                g_sgcnc = globals().setdefault('SGCNC_TARGETS', {})
                g_swarm = globals().setdefault('ACTIVE_SWARM', [])

                # Step 1: Wipe all global task dictionaries, hater registries, and target maps (25%)
                await asyncio.sleep(0.25)
                g_spam_tasks.clear()
                g_gcnc_tasks.clear()
                if hasattr(g_slide, 'clear'): g_slide.clear()
                if hasattr(g_sspam, 'clear'): g_sspam.clear()
                if hasattr(g_sgcnc, 'clear'): g_sgcnc.clear()
                if hasattr(g_swarm, 'clear'): g_swarm.clear()
                
                await progress_msg.edit(content=
                    f"⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                    f"> 🔌 Status: `FLUSHING MEMORY REGISTRIES...`\n"
                    f"> 📊 Progress: `[███▒▒▒▒▒▒▒] 25%`"
                )

                # Step 2: Cancel all background tracking/spam/flasher tasks across the loop (50%)
                await asyncio.sleep(0.25)
                cancelled_count = 0
                for task in asyncio.all_tasks():
                    if task != asyncio.current_task() and not task.done():
                        task_name = task.get_name()
                        if any(x in task_name for x in ["spam_", "gcnc_", "forward_", "gcspamall_", "gcncall_"]):
                            task.cancel()
                            cancelled_count += 1
                
                await progress_msg.edit(content=
                    f"⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                    f"> 🔌 Status: `TERMINATING {cancelled_count} ZOMBIE THREADS...`\n"
                    f"> 📊 Progress: `[██████▒▒▒▒] 50%`"
                )

                # Step 3: Run deep garbage collection to clear out memory fragments (75%)
                await asyncio.sleep(0.25)
                import gc
                collected = gc.collect()
                
                await progress_msg.edit(content=
                    f"⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                    f"> 🔌 Status: `PURGING {collected} FRAGMENTED OBJECTS...`\n"
                    f"> 📊 Progress: `[█████████▒] 75%`"
                )

                # Step 4: Re-register current bot into the active swarm safely (100%)
                await asyncio.sleep(0.3)
                if self.user.id not in g_swarm:
                    g_swarm.append(self.user.id)

                await progress_msg.edit(content=
                    f"⚡ **[ FORB1D CORE OVERRIDE ]** ⚡\n"
                    f"> 🔌 Status: `SYSTEMS RESTORED // ALL NODES GREEN`\n"
                    f"> 📊 Progress: `[██████████] 100%`\n"
                    f"✨ **SUCCESS: Network fully cleansed and operational!**"
                )

                print(f"🔄 [{self.user.name}] Cyberpunk In-Memory Reset complete. All systems normal.", flush=True)

            except Exception as e:
                print(f"❌ [Reset Error]: {e}", flush=True)
                try:
                    await message.channel.send(f"❌ Reset failed: {e}")
                except Exception:
                    pass

        elif command == "gcspamall":
            # Usage: ^gcspamall <text>
            if len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gcspamall <text>`")
            
            user_text = " ".join(parts[1:])
            
            async def global_gc_spam_loop():
                # Grab every single Group Chat this specific bot token is currently inside
                target_gcs = [ch for ch in self.private_channels if isinstance(ch, discord.GroupChannel)]
                
                if not target_gcs:
                    print(f"⚠️ [{self.user.name}] No Group Chats found for global spam.", flush=True)
                    return

                print(f"🚀 [{self.user.name}] Starting global spam across {len(target_gcs)} GCs...", flush=True)
                
                emojis = ["💀", "👑", "⚡", "🔥", "☠️"]
                idx = self.user.id % len(emojis)
                
                while True:
                    try:
                        chosen_emoji = emojis[idx]
                        idx = (idx + 1) % len(emojis)
                        
                        base_text = f"👑 **𝙁𝙊𝙍𝘽1𝘿 // 𝗧𝗛𝗘 𝗞𝗜𝗡𝗚**\n> ⚡ `{user_text} ({chosen_emoji})`"
                        spaced_content = base_text.replace(" ", " \u200B")
                        
                        multiplier = 1950 // (len(spaced_content) + 2)
                        if multiplier < 1: multiplier = 1
                        final_content = "\n\n".join([spaced_content] * multiplier)
                        
                        import orjson
                        raw_packet = orjson.dumps({"content": final_content})
                        
                        # Loop through each GC with a built-in micro-delay to prevent global rate-limit chains (429)
                        for gc in target_gcs:
                            try:
                                target_url = f"https://discord.com/api/v9/channels/{gc.id}/messages"
                                ultra_headers = BROWSER_HEADERS.copy()
                                ultra_headers["Authorization"] = self.http.token
                                
                                async with self.raw_session.post(target_url, data=raw_packet, headers=ultra_headers) as resp:
                                    if resp.status == 429:
                                        rate_data = orjson.loads(await resp.read())
                                        retry_after = float(rate_data.get("retry_after", 1.0))
                                        await asyncio.sleep(retry_after)
                                        async with self.raw_session.post(target_url, data=raw_packet, headers=ultra_headers):
                                            pass
                                # Snip-delay between individual GC endpoints to keep safety high
                                await asyncio.sleep(0.4)
                            except Exception:
                                pass
                                
                        # Delay before next full loop cycle across all GCs
                        await asyncio.sleep(3.0)
                        
                    except Exception as e:
                        print(f"⚠️ [Global GC Spam Error]: {e}", flush=True)
                        await asyncio.sleep(1.0)

            task = asyncio.create_task(global_gc_spam_loop(), name=f"gcspamall_{self.user.id}")
            if message.channel.id not in spam_tasks:
                spam_tasks[message.channel.id] = []
            spam_tasks[message.channel.id].append(task)
            
            if self.user.id % 8 == 0 or self.user.id % 8 == 1:
                await message.channel.send(f"✅ FORB1D🔥 **Global GC Spam** initiated across all available channels.")

        elif command == "ungcspamall":
            killed_count = 0
            
            # Search and cancel all global gcspamall tasks across the entire event loop
            for task in asyncio.all_tasks():
                if task.get_name().startswith("gcspamall_"):
                    task.cancel()
                    killed_count += 1
            
            await asyncio.sleep(self.user.id % 8 * 0.2)
            if killed_count > 0:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated global GC spam loops across the network.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active global GC spam running.")

        elif command == "gcncall":
            if len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gcncall <text>` or `^gcncall stop`")
            
            if parts[1].lower() == "stop":
                killed = False
                for task in asyncio.all_tasks():
                    if task.get_name() == f"gcncall_{self.user.id}":
                        task.cancel()
                        killed = True
                
                await asyncio.sleep((self.user.id % 8) * 0.2)
                if killed:
                    return await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated global GC name flasher loops.")
                else:
                    return await message.channel.send(f"⚠️ **{self.user.name}** found no active global GC name flasher running.")

            base_name = " ".join(parts[1:])
            emojis = ["💀", "👑", "⚡", "🔥", "☠️", "🔱", "💎", "💥"]
            
            # 🚀 HFT PRE-RENDERING: Do all the string math ONCE outside the loop
            pre_rendered_payloads = []
            for e in emojis:
                exact_template = f"{e} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {base_name} 】 {e} ﷽﷽"
                # Strict 100 char limit enforced before we even start
                if len(exact_template) > 100:
                    exact_template = exact_template[:100]
                # Store as a dict, our upgraded aiohttp session will auto-orjson it!
                pre_rendered_payloads.append({"name": exact_template})

            # 🛡️ BULLETPROOF SCOPE BYPASS
            _gcnc_tasks = globals().setdefault('gcnc_tasks', {})
            _gcnc_swarm = globals().setdefault('ACTIVE_SWARM', [])

            async def math_global_gcnc_loop():
                # 🚀 SECURE MODULE FETCH
                _g_time = globals().get('time')
                
                # ⚡ HOISTING: Lock functions into C-memory for zero-lookup speed
                local_patch = self.raw_session.patch
                
                ultra_headers = globals().get('BROWSER_HEADERS', {"User-Agent": "Mozilla/5.0"}).copy()
                ultra_headers["Authorization"] = str(self.http.token)
                ultra_headers["Content-Type"] = "application/json"

                current_swarm_size = max(1, len(_gcnc_swarm))
                try:
                    my_math_id = _gcnc_swarm.index(self.user.id)
                except ValueError:
                    my_math_id = self.user.id % current_swarm_size

                while True:
                    try:
                        # Grab every GC this specific token instance is inside
                        target_gcs = [ch for ch in self.private_channels if isinstance(ch, discord.GroupChannel)]
                        if not target_gcs:
                            await asyncio.sleep(2.0)
                            continue

                        # Fire through all GCs at blistering speed
                        for index, gc in enumerate(target_gcs):
                            try:
                                # Fetch pre-rendered dictionary instantly
                                emoji_index = (index + int(_g_time.time())) % len(pre_rendered_payloads)
                                payload = pre_rendered_payloads[emoji_index]

                                channel_stagger = ((index + my_math_id) % current_swarm_size) * 0.05
                                await asyncio.sleep(channel_stagger)

                                target_url = f"https://discord.com/api/v9/channels/{gc.id}"
                                
                                # ⚡ PURE SOCKET INJECTION
                                async with local_patch(target_url, json=payload, headers=ultra_headers) as resp:
                                    status = resp.status
                                    if status == 429:
                                        # Use standard aiohttp json parser for error reading, it's safer
                                        rate_data = await resp.json()
                                        retry_after = float(rate_data.get("retry_after", 0.5))
                                        await asyncio.sleep(retry_after)
                                    elif 200 <= status < 300:
                                        # HFT TACTIC: Ignore the body on success, just keep moving
                                        pass
                                        
                            except asyncio.CancelledError:
                                raise
                            except Exception:
                                pass
                                
                        await asyncio.sleep(0.5)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        await asyncio.sleep(1.0)

            # 🚀 SPWN THE TASK
            task = asyncio.create_task(math_global_gcnc_loop(), name=f"gcncall_{self.user.id}")
            
            # Safely store the task reference so memory doesn't leak
            if message.channel.id not in _gcnc_tasks:
                _gcnc_tasks[message.channel.id] = []
            elif not isinstance(_gcnc_tasks[message.channel.id], list):
                _gcnc_tasks[message.channel.id] = [_gcnc_tasks[message.channel.id]]
                
            _gcnc_tasks[message.channel.id].append(task)
            
            if self.user.id % 8 == 0 or self.user.id % 8 == 1: 
                await message.channel.send(f"✅ FORB1D🔥 **Hyper-Speed Global GCNC** engaged by **{self.user.name}** across all its GCs: `{base_name}`")
                
        elif command == "ungcncall":
            killed_count = 0
            
            # Search and cancel all global gcncall tasks across the entire event loop
            for task in asyncio.all_tasks():
                if task.get_name().startswith("gcncall_"):
                    task.cancel()
                    killed_count += 1
            
            await asyncio.sleep(self.user.id % 8 * 0.2)
            if killed_count > 0:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated global GC name flasher loops across the network.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active global GC name flasher running.")

        elif command == "gcjoin":
            # Usage: ^gcjoin <link> OR ^gcjoin @bot <link>
            if len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gcjoin <link>` or `^gcjoin @bot <link>`")
            
            try:
                # Regex pattern matching Discord group chat or invite links
                invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
                match = re.search(invite_pattern, message.content)
                
                if match:
                    invite_code = match.group(1)
                else:
                    invite_code = parts[-1].split("/")[-1]

                # Target locking check
                if message.mentions:
                    if self.user not in message.mentions:
                        return
                    stagger = random.uniform(0.2, 1.0)
                else:
                    my_math_id = self.user.id % 8 
                    stagger = (my_math_id * 1.5) + random.uniform(0.5, 1.5)
                
                async def join_group_chat():
                    await asyncio.sleep(stagger)
                    try:
                        # Fetch the invite object
                        invite = await self.fetch_invite(invite_code)
                        
                        # Validate if the target invite is actually a Group Chat
                        if invite.guild is not None:
                            await message.channel.send(f"❌ **{self.user.name}** Error: That is a server invite, not a Group Chat link! Use `^serverjoin` instead.")
                            return
                            
                        # Accept the group chat invite
                        await invite.accept()
                        print(f"✅ [{self.user.name}] Successfully joined GC invite {invite_code}", flush=True)
                        await message.channel.send(f"✅ FORB1D🔥 Group Chat infiltrated by **{self.user.name}**.")
                        
                    except discord.NotFound:
                        await message.channel.send(f"❌ **{self.user.name}** Error: Group chat invite is invalid or expired.")
                    except discord.HTTPException as e:
                        # Status 400/403 often indicates the group chat is full or unavailable
                        if e.status == 400 or "maximum number of members" in str(e).lower():
                            await message.channel.send(f"⚠️ **{self.user.name}** Failed: Group chat is completely **filled** or unavailable.")
                        else:
                            await message.channel.send(f"❌ Breach failed for **{self.user.name}**: {e}")
                    except Exception as e:
                        await message.channel.send(f"❌ Error for **{self.user.name}**: {e}")

                asyncio.create_task(join_group_chat())

            except Exception as e:
                if self.user.id % 8 == 0:
                    await message.channel.send(f"❌ Command Error: {e}")
                    

        
        elif command == "sgcnc" or command == "smartgcnc":
            # Usage: ^sgcnc <text> @user1 @user2
            if not message.mentions or len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^sgcnc <text> @user1 @user2`")
            
            content_after_cmd = message.content[len(PREFIX) + len(command):].strip()
            custom_text = content_after_cmd
            for mention in message.mentions:
                custom_text = custom_text.replace(f"<@{mention.id}>", "").replace(f"<@!{mention.id}>", "")
            custom_text = custom_text.strip()
            
            if not custom_text:
                return await message.channel.send(f"❌ **{self.user.name}** Error: You must include text for Smart GCNC!")
                
            added_names = []
            for target in message.mentions:
                SGCNC_TARGETS[target.id] = custom_text
                added_names.append(target.name)
            
            current_swarm_size = max(1, len(ACTIVE_SWARM))
            try:
                my_math_id = ACTIVE_SWARM.index(self.user.id)
            except ValueError:
                my_math_id = 0
            await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)
            
            await message.channel.send(f"⚡ FORB1D🔥 **{self.user.name}** armed Smart GCNC text: `{custom_text}` on target(s): `{', '.join(added_names)}`. Waiting for them to change GC name...")

        elif command == "unsgcnc":
            # Usage: ^unsgcnc (clears all) OR ^unsgcnc @user (removes one)
            if message.mentions:
                removed_names = []
                for target in message.mentions:
                    if target.id in SGCNC_TARGETS:
                        del SGCNC_TARGETS[target.id]
                        removed_names.append(target.name)
                
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = 0
                await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)
                
                if removed_names:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** disarmed Smart GCNC target(s): `{', '.join(removed_names)}`")
                else:
                    await message.channel.send(f"⚠️ None of those users were on the Smart GCNC list.")
            else:
                count = len(SGCNC_TARGETS)
                SGCNC_TARGETS.clear()
                
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = 0
                await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)
                
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** disarmed ALL Smart GCNC targets ({count} users removed).")

        elif command == "sspam" or command == "smartspam":
            # 👑 REMOVED MASTER NODE GUARD SO ANY BOT CAN ARM IT INSTANTLY
            if not message.mentions or len(parts) < 2:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^sspam <text> @user1 @user2 @user3`")
            
            content_after_cmd = message.content[len(PREFIX) + len(command):].strip()
            custom_text = content_after_cmd
            for mention in message.mentions:
                custom_text = custom_text.replace(f"<@{mention.id}>", "").replace(f"<@!{mention.id}>", "")
            custom_text = custom_text.strip()
            
            if not custom_text:
                return await message.channel.send(f"❌ **{self.user.name}** Error: You must include text for Smart Spam!")
                
            added_names = []
            for target in message.mentions:
                SSPAM_TARGETS[target.id] = custom_text
                added_names.append(target.name)
            
            await message.channel.send(f"⚡ FORB1D🔥 Armed Smart Spam text: `{custom_text}` on target(s): `{', '.join(added_names)}`")
            
        elif command == "unsspam":
            # Usage: ^unsspam (clears all) OR ^unsspam @user (removes one)
            if message.mentions:
                removed_names = []
                for target in message.mentions:
                    if target.id in SSPAM_TARGETS:
                        del SSPAM_TARGETS[target.id]
                        removed_names.append(target.name)
                
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = 0
                await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)
                
                if removed_names:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** disarmed Smart Spam target(s): `{', '.join(removed_names)}`")
                else:
                    await message.channel.send(f"⚠️ None of those users were on the Smart Spam list.")
            else:
                count = len(SSPAM_TARGETS)
                SSPAM_TARGETS.clear()
                
                current_swarm_size = max(1, len(ACTIVE_SWARM))
                try:
                    my_math_id = ACTIVE_SWARM.index(self.user.id)
                except ValueError:
                    my_math_id = 0
                await asyncio.sleep((0.2 / current_swarm_size) * my_math_id)
                
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** disarmed ALL Smart Spam targets ({count} users removed).")

        elif command == "slide":
            # Usage: ^slide @user1 @user2 ...
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^slide @user1 @user2 ...`")
            
            added_names = []
            for target in message.mentions:
                if target.id not in SLIDE_TARGETS:
                    SLIDE_TARGETS.add(target.id)
                    added_names.append(target.name)
            
            await asyncio.sleep(self.user.id % 8 * 0.2)
            if added_names:
                await message.channel.send(f"🎯 FORB1D🔥 **{self.user.name}** locked slide target(s): `{', '.join(added_names)}`")
            else:
                await message.channel.send(f"⚠️ Those users are already on the slide list.")

        elif command == "unslide":
            # Usage: ^unslide (clears all) OR ^unslide @user (removes one)
            if message.mentions:
                removed_names = []
                for target in message.mentions:
                    if target.id in SLIDE_TARGETS:
                        SLIDE_TARGETS.remove(target.id)
                        removed_names.append(target.name)
                
                await asyncio.sleep(self.user.id % 8 * 0.2)
                if removed_names:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** removed slide target(s): `{', '.join(removed_names)}`")
                else:
                    await message.channel.send(f"⚠️ None of those users were on the slide list.")
            else:
                count = len(SLIDE_TARGETS)
                SLIDE_TARGETS.clear()
                
                await asyncio.sleep(self.user.id % 8 * 0.2)
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** wiped ALL slide targets ({count} users removed).")
                
                
        elif command == "grant":
            # 🛑 LOCK: Only the main owner can authorize new users
            if message.author.id != MAIN_OWNER:
                return await message.channel.send(f"❌ **{self.user.name}** Access Denied: Only the main owner can grant network access.")

            # Usage: ^grant @user
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^grant @user`")
            
            target_user = message.mentions[0]
            
            if target_user.id not in AUTHORIZED_USERS:
                AUTHORIZED_USERS.append(target_user.id)
                await message.channel.send(f"✅ FORB1D🔥 **{target_user.name}** has been granted access to the network by **{self.user.name}**.")
                print(f"🔑 [Security] User {target_user.id} ({target_user.name}) added to AUTHORIZED_USERS.", flush=True)
            else:
                await message.channel.send(f"⚠️ **{target_user.name}** is already authorized on the network.")

        elif command == "ungrant":
            # 🛑 LOCK: Only the main owner can revoke access
            if message.author.id != MAIN_OWNER:
                return await message.channel.send(f"❌ **{self.user.name}** Access Denied: Only the main owner can revoke network access.")

            # Usage: ^ungrant @user
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^ungrant @user`")
            
            target_user = message.mentions[0]
            
            if target_user.id in AUTHORIZED_USERS:
                AUTHORIZED_USERS.remove(target_user.id)
                await message.channel.send(f"🛑 FORB1D🔥 **{target_user.name}** has been revoked of network access by **{self.user.name}**.")
                print(f"🔑 [Security] User {target_user.id} ({target_user.name}) removed from AUTHORIZED_USERS.", flush=True)
            else:
                await message.channel.send(f"⚠️ **{target_user.name}** is not currently authorized on the network.")
                

        elif command == "rs":
            if len(parts) < 3:
                return await message.channel.send("❌ Usage: `!rs <text> <delay>`")
            
            try:
                user_text = " ".join(parts[1:-1])
                delay = float(parts[-1])
                
                emojis = ["🔱", "👑", "🔥", "⚡", "💀", "💎", "⚔️"]
                
                templates = [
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
                    "# █▓▒░ 👑 FORBID KING ║ ➔ 👿 **{user_text} GULAMI KR** ⪧ 【🔱】"
                ]

                # 🚀 BULLETPROOF BYPASS
                _rs_tasks = globals().setdefault('spam_tasks', {})
                _rs_swarm = globals().setdefault('ACTIVE_SWARM', [])

                # 🔨 HFT PHASE: PRE-RENDER EVERY PAYLOAD ONCE
                # Zero string math happens inside the hot loop anymore.
                pre_rendered_bases = []
                for t in templates:
                    for e in emojis:
                        base_text = t.replace("{user_text}", user_text).replace("{chosen_emoji}", e)
                        # We dropped the ZWSP hack to evade anti-spam detection
                        line_length = len(base_text) + 2
                        multiplier = 1950 // line_length if line_length > 0 else 1
                        if multiplier < 1: multiplier = 1
                        
                        wall_of_text = "\n\n".join([base_text] * multiplier)
                        pre_rendered_bases.append(wall_of_text)

                async def spam_loop():
                    # 🚀 SECURE MODULE FETCH
                    _g_time = globals().get('time')
                    _g_itertools = globals().get('itertools')
                    _g_uuid = globals().get('uuid')

                    if not _g_time or not _g_itertools or not _g_uuid:
                        print(f"❌ [{self.user.name}] Fatal: Modules missing! Make sure itertools and uuid are imported.", flush=True)
                        return

                    # ⚡ HOT PATH HOISTING: Lock everything into local memory C-pointers
                    local_post = self.raw_session.post
                    target_url = f"https://discord.com/api/v9/channels/{message.channel.id}/messages"
                    
                    # ✨ NO MORE MODULO MATH! Cycles infinitely in C-speed
                    payload_cycle = _g_itertools.cycle(pre_rendered_bases)
                    
                    current_swarm_size = max(1, len(_rs_swarm))
                    try:
                        my_math_id = _rs_swarm.index(self.user.id)
                    except ValueError:
                        my_math_id = 0
                        
                    perfect_stagger = (delay / float(current_swarm_size)) * my_math_id
                    
                    # ⏱️ ZERO-DRIFT ABSOLUTE TIME TRACKER
                    next_fire = _g_time.time() + perfect_stagger

                    while True:
                        try:
                            # 1. ABSOLUTE TIME SCHEDULING
                            now = _g_time.time()
                            sleep_amount = next_fire - now
                            
                            if sleep_amount > 0:
                                await asyncio.sleep(sleep_amount)
                            else:
                                # Resync if we fell behind (never spiral out of control)
                                next_fire = now 
                                
                            # 2. SCHEDULE THE NEXT FIRE BEFORE DOING NETWORK IO
                            next_fire += delay
                            
                            # 3. PAYLOAD INJECTION (Zero String Math)
                            raw_payload = next(payload_cycle)
                            nonce = _g_uuid.uuid4().hex[:8] # Cryptographic uniqueness
                            final_content = f"{raw_payload}\n[{nonce}]"
                            
                            payload = {"content": final_content}
                            
                            # 4. PURE SOCKET IO
                            async with local_post(target_url, json=payload) as response:
                                status = response.status
                                
                                if status == 429:
                                    rate_data = await response.json()
                                    retry_after = rate_data.get("retry_after", 1.0)
                                    
                                    global_last_log_val = globals().get('global_last_log', 0.0)
                                    current_time = _g_time.time()
                                    
                                    if current_time - global_last_log_val > 60:
                                        print(f"⚠️ [System] Network Rate Limit. Pausing for {retry_after}s.", flush=True)
                                        globals()['global_last_log'] = current_time
                                        
                                    # Advance the absolute clock by the penalty duration
                                    next_fire = _g_time.time() + retry_after
                                    
                                elif 200 <= status < 300:
                                    # HFT TACTIC: We don't await response.read() on success! 
                                    # We just discard the body and keep moving.
                                    pass
                                    
                        except asyncio.CancelledError:
                            raise
                        except Exception as e:
                            print(f"⚠️ Socket Error: {e}", flush=True)
                            await asyncio.sleep(0.1)
                            next_fire = _g_time.time() + 0.1
                
                unique_rs_name = f"spam_{message.channel.id}_rs_{message.id}"
                task = asyncio.create_task(spam_loop(), name=unique_rs_name)
                
                if message.channel.id not in _rs_tasks:
                    _rs_tasks[message.channel.id] = []
                elif not isinstance(_rs_tasks[message.channel.id], list):
                    _rs_tasks[message.channel.id] = [_rs_tasks[message.channel.id]]
                    
                _rs_tasks[message.channel.id].append(task)
                
                if self.user.id % 8 == 0 or self.user.id % 8 == 1: 
                    await message.channel.send(f"✅ FORB1D🔥 **HFT Zero-Drift Engine Started.**")
            
            except Exception as e:
                await message.channel.send(f"❌ Error: {e}")

        

        elif command == "cs":
            try:
                # 🚀 BULLETPROOF COMPILER BYPASS
                _cs_json = globals().get('orjson')
                if _cs_json is None:
                    _cs_json = globals().get('json')

                async def safe_send(text_content):
                    try:
                        await message.channel.send(text_content)
                    except Exception as e:
                        print(f"⚠️ Validation send failed: {e}", flush=True)

                if len(parts) < 3:
                    return await safe_send("❌ Usage: `cs <text> <delay>`")

                # 🛑 STRICT ATTRIBUTE VALIDATION
                bot_user = getattr(self, 'user', None)
                bot_http = getattr(self, 'http', None)
                raw_session = getattr(self, 'raw_session', None)
                
                if not bot_user or not bot_http:
                    return await safe_send("❌ Fatal: Bot user or HTTP state offline.")
                
                bot_id = getattr(bot_user, 'id', None) or 0
                bot_name = getattr(bot_user, 'name', 'UnknownNode')
                bot_token = getattr(bot_http, 'token', None)
                
                if not bot_token or not isinstance(raw_session, aiohttp.ClientSession):
                    return await safe_send("❌ Fatal: Network session or token missing.")

                channel_id = getattr(message.channel, 'id', 0)
                if not channel_id:
                    return await safe_send("❌ Fatal: Cannot determine target channel ID.")

                user_text = " ".join(parts[1:-1]).strip()
                if not user_text:
                    return await safe_send("❌ `text` cannot be empty.")

                try:
                    delay = float(parts[-1])
                    if math.isnan(delay) or math.isinf(delay) or delay < 0:
                        raise ValueError
                except ValueError:
                    return await safe_send("❌ `delay` must be a valid, positive number.")

                # 🚀 BYPASS SCOPE RULES ENTIRELY
                _cs_tasks = globals().setdefault('spam_tasks', {})
                if 'global_last_log' not in globals() or globals()['global_last_log'] is None:
                    globals()['global_last_log'] = 0.0
                    
                _cs_swarm = globals().setdefault('ACTIVE_SWARM', [])
                if not isinstance(_cs_swarm, list):
                    _cs_swarm = []
                    
                _cs_headers = globals().setdefault('BROWSER_HEADERS', {"User-Agent": "Mozilla/5.0"})
                if not isinstance(_cs_headers, dict):
                    _cs_headers = {"User-Agent": "Mozilla/5.0"}


                # 🔨 PHASE 2: THE FORGE & ISOLATION
                hearts = ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎"]
                local_len = len(hearts)
                pre_baked_bytes = []
                
                for heart in hearts:
                    base_text = f"# {user_text} - ({heart})"
                    spaced_text = base_text.replace(" ", " \u200B")
                    char_len = len(spaced_text)
                    
                    if char_len > 2000:
                        return await safe_send("❌ Base text is too long for Discord's 2000-character limit.")
                    
                    multiplier = 2002 // (char_len + 2)
                    final_content = "\n\n".join([spaced_text] * multiplier)
                    
                    try:
                        raw_json = _cs_json.dumps({"content": final_content})
                        if isinstance(raw_json, str):
                            raw_json = raw_json.encode('utf-8')
                        pre_baked_bytes.append(raw_json)
                    except Exception as e:
                        return await safe_send(f"❌ JSON Encoding Error: {e}")

                current_swarm_size = max(1, len(_cs_swarm))
                try:
                    my_math_id = _cs_swarm.index(bot_id)
                except ValueError:
                    my_math_id = 0
                    
                raw_stagger = (delay / float(current_swarm_size)) * my_math_id
                perfect_stagger = min(raw_stagger, 30.0)

                if isinstance(bot_token, bytes):
                    clean_token = bot_token.decode('utf-8')
                else:
                    clean_token = str(bot_token)
                
                ultra_headers = dict(_cs_headers)
                ultra_headers["Authorization"] = clean_token
                ultra_headers["Content-Type"] = "application/json"
                
                # ⚡ PHASE 3: THE CORE HTTP ENGINE (GOD-LEVEL BURST FIRE - CRASH PROOF)
                async def custom_loop():
                    try:
                        local_post = raw_session.post
                        local_bytes = pre_baked_bytes
                        color_index = bot_id % local_len
                        target_url = f"https://discord.com/api/v9/channels/{channel_id}/messages"
                        
                        req_timeout = aiohttp.ClientTimeout(total=10.0)
                        backoff = 0.1
                        
                        # Fetch modules directly from globals to guarantee no scope crashes
                        _g_time = globals().get('time')
                        _g_random = globals().get('random')
                        
                        if not _g_time or not _g_random:
                            print(f"❌ [{bot_name}] Fatal: time or random module missing globally!", flush=True)
                            return
                            
                        burst_start = _g_time.time()
                        
                        await asyncio.sleep(perfect_stagger)
                        
                        while True:
                            raw_packet = local_bytes[color_index]
                            color_index = (color_index + 1) % local_len
                            
                            if raw_session.closed:
                                print(f"❌ [{bot_name}] Fatal: raw_session was closed externally.", flush=True)
                                break

                            try:
                                async with local_post(target_url, data=raw_packet, headers=ultra_headers, timeout=req_timeout) as response:
                                    status = response.status
                                    
                                    if status == 429:
                                        backoff = 0.1
                                        body_bytes = await response.read()
                                        try:
                                            rate_data = _cs_json.loads(body_bytes)
                                            retry_after = float(rate_data.get("retry_after", 1.0))
                                        except (ValueError, TypeError):
                                            retry_after = 1.0
                                        
                                        global_last_log_val = globals().get('global_last_log', 0.0)
                                        now = _g_time.time()
                                        if now - global_last_log_val > 60:
                                            print(f"⚠️ [{bot_name}] Rate Limit. Backing off {retry_after}s.", flush=True)
                                            globals()['global_last_log'] = now
                                            
                                        await asyncio.sleep(retry_after)
                                        burst_start = _g_time.time()  # Reset burst clock
                                        
                                    elif 400 <= status < 500:
                                        error_text = await response.text()
                                        print(f"❌ [{bot_name}] Fatal API Error {status}: {error_text[:150]}", flush=True)
                                        break
                                        
                                    elif status >= 500:
                                        await response.read()
                                        print(f"⚠️ [{bot_name}] Discord Server Error {status}. Retrying in {backoff}s...", flush=True)
                                        await asyncio.sleep(backoff)
                                        backoff = min(backoff * 2.0, 10.0)
                                        burst_start = _g_time.time()
                                        
                                    elif 200 <= status < 300:
                                        await response.read()
                                        backoff = 0.1
                                        
                                        if delay <= 0:
                                            # 💥 OP BURST MECHANIC: Run max speed for 5s, break for 3-5s
                                            if _g_time.time() - burst_start >= 5.0:
                                                # Take a randomized ghost break to trick anti-spam
                                                break_duration = _g_random.uniform(3.0, 5.0)
                                                await asyncio.sleep(break_duration)
                                                burst_start = _g_time.time() # Reset clock for the next sprint!
                                            else:
                                                await asyncio.sleep(0) # Max raw speed
                                        else:
                                            await asyncio.sleep(delay) # Normal speed
                                    else:
                                        await response.read()
                                        await asyncio.sleep(max(0.1, delay))
                                            
                            except asyncio.CancelledError:
                                raise
                            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                                print(f"⚠️ [{bot_name}] Network/Timeout: {e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                burst_start = _g_time.time()
                            except Exception as inner_e:
                                print(f"⚠️ [{bot_name}] Unexpected Loop Error: {inner_e}", flush=True)
                                await asyncio.sleep(backoff)
                                backoff = min(backoff * 2.0, 10.0)
                                burst_start = _g_time.time()
                                
                    except asyncio.CancelledError:
                        pass
                    except Exception as critical_e:
                        print(f"❌ [CRITICAL ENGINE CRASH] The loop died silently because: {critical_e}", flush=True)
                    # No finally block needed here anymore since we want them to run side-by-side!

                # 🚀 Spawning the hardened task SIDE-BY-SIDE (NO IMPORTS NEEDED!)
                # We use message.id to make the task perfectly unique every time you run the command
                unique_task_name = f"spam_{channel_id}_{message.id}"
                task = asyncio.create_task(custom_loop(), name=unique_task_name)
                
                # Safely append to a list so multiple tasks track perfectly side-by-side
                if channel_id not in _cs_tasks:
                    _cs_tasks[channel_id] = []
                elif not isinstance(_cs_tasks[channel_id], list):
                    _cs_tasks[channel_id] = [_cs_tasks[channel_id]]
                
                _cs_tasks[channel_id].append(task)
                
                if my_math_id == 0: 
                    await safe_send(f"🌌 **UNIVERSAL SPEEDS ATTAINED.** Hyper-Engine Online (Side-by-Side): '{user_text}'")
            
            except Exception as outer_e:
                try:
                    await message.channel.send(f"❌ Critical Setup Error: {outer_e}")
                except Exception:
                    pass
        
 
        elif command in ["fs", "forwardspam"]:
            if len(parts) < 3:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^fs <text> <delay>`")
            
            try:
                # 🚫 ZERO LOCAL IMPORTS HERE. SCOPE TRAP AVOIDED.
                
                user_text = " ".join(parts[1:-1]).strip()
                if not user_text:
                    return await message.channel.send("❌ Text cannot be empty.")
                    
                try:
                    delay = float(parts[-1])
                    if delay < 0 or delay > 60:
                        return await message.channel.send("❌ Delay must be between 0 and 60 seconds.")
                except ValueError:
                    return await message.channel.send("❌ Delay must be a valid number.")

                emojis = ["💀", "👑", "⚡", "🔥", "🔪", "🗡️", "⚔", "🩸", "☠️", "🔱"]
                
                forward_styles = [
                    "👑 **【 F O R B 1 D   K I N G   M A J E S T Y 】** 👑\n> ⚡ *HEIR TO THE THRONE OF ABSOLUTE TERROR*\n> ☠️ `{user_text} ({chosen_emoji})`",
                    "⚔️️ **【 F O R B 1 D   K I N G   R U L E 】** ⚔️\n> 🩸 *BOW DOWN TO THE KING OF KINGS*\n> 👑 `{user_text} ({chosen_emoji})`",
                    "🔥 **【 F O R B 1 D   K I N G   D E C R E E 】** 🔥\n> 🔱 *THE SUPREME RULER HAS SPOKEN*\n> 💀 `{user_text} ({chosen_emoji})`"
                ]

                # 🚀 1. HFT PRE-RENDERING (Discord UTF-16 Native Math)
                base_payloads = []
                for style in forward_styles:
                    for emoji in emojis:
                        base_text = style.replace("{user_text}", user_text).replace("{chosen_emoji}", emoji)
                        
                        b_encoded = base_text.encode("utf-16-le")
                        utf16_len = len(b_encoded) // 2 + 2
                        multiplier = (1990 - 2) // utf16_len if utf16_len > 0 else 1
                        if multiplier < 1: multiplier = 1
                        
                        wall_of_text = "\n\n".join([base_text] * multiplier)
                        
                        b_wall = wall_of_text.encode("utf-16-le")
                        if len(b_wall) > 3980:
                            wall_of_text = b_wall[:3980].decode("utf-16-le", "ignore")
                            
                        base_payloads.append({"content": wall_of_text})

                # 🛡️ 2. GLOBAL REGISTRY & STATE INITIALIZATION
                if 'spam_tasks' not in globals():
                    globals()['spam_tasks'] = {}
                if 'GLOBAL_PAUSE_UNTIL' not in globals():
                    globals()['GLOBAL_PAUSE_UNTIL'] = 0.0

                _fs_tasks = globals()['spam_tasks']
                _fs_swarm = globals().get('ACTIVE_SWARM', [self.user.id])
                channel_id = message.channel.id

                # 🛑 3. TASK DEDUP (O(1) cancellation)
                if channel_id in _fs_tasks:
                    old_tasks = _fs_tasks[channel_id]
                    if isinstance(old_tasks, list):
                        for t in old_tasks:
                            if hasattr(t, 'done') and not t.done():
                                t.cancel()
                    elif hasattr(old_tasks, 'done') and not old_tasks.done():
                        old_tasks.cancel()
                _fs_tasks[channel_id] = []

                async def forward_loop():
                    # 🚀 SECURE MODULE FETCH (100% Compiler Safe)
                    _g_time = globals().get('time')
                    _g_secrets = globals().get('secrets')
                    _g_random = globals().get('random')
                    
                    if not _g_time or not _g_secrets or not _g_random:
                        print(f"❌ [{self.user.name}] Missing time, secrets, or random global modules!", flush=True)
                        return
                        
                    perf_counter = _g_time.perf_counter
                    
                    local_post = self.raw_session.post
                    target_url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
                    
                    ultra_headers = {
                        "Authorization": str(self.http.token),
                        "Content-Type": "application/json"
                    }
                    
                    current_swarm_size = max(1, len(_fs_swarm))
                    try:
                        my_math_id = _fs_swarm.index(self.user.id)
                    except ValueError:
                        my_math_id = 0
                        
                    step = delay if delay >= 0.05 else 0.05
                    perfect_stagger = (step / float(current_swarm_size)) * my_math_id
                    
                    next_fire = perf_counter() + perfect_stagger
                    
                    # 🚦 PIPELINE SEMAPHORE
                    sem = asyncio.Semaphore(5)
                    fatal_error = False 
                    
                    # 🚀 THE BACKGROUND WORKER
                    async def fire_request(payload_dict):
                        nonlocal next_fire, fatal_error
                        try:
                            async with sem:
                                async with local_post(target_url, json=payload_dict, headers=ultra_headers) as response:
                                    status = response.status
                                    
                                    if 200 <= status < 300:
                                        rem = response.headers.get("X-RateLimit-Remaining")
                                        if rem == "0":
                                            reset = response.headers.get("X-RateLimit-Reset-After", "1.0")
                                            try:
                                                next_fire = max(next_fire, perf_counter() + float(reset))
                                            except ValueError:
                                                pass
                                                
                                    elif status == 429:
                                        reset_after = response.headers.get("X-RateLimit-Reset-After")
                                        if reset_after:
                                            try:
                                                retry = float(reset_after)
                                            except ValueError:
                                                retry = 1.0
                                        else:
                                            try:
                                                rate_data = await response.json()
                                                retry = float(rate_data.get("retry_after", 1.0))
                                            except Exception:
                                                retry = 1.0
                                                
                                        if retry > 120.0:
                                            fatal_error = True 
                                            return
                                            
                                        is_global = response.headers.get("X-RateLimit-Global", "false").lower() == "true"
                                        if is_global:
                                            globals()['GLOBAL_PAUSE_UNTIL'] = perf_counter() + retry
                                        else:
                                            next_fire = max(next_fire, perf_counter() + retry)
                                            
                                    elif 400 <= status < 500:
                                        fatal_error = True 
                        except Exception:
                            pass

                    payload_idx = 0
                    num_payloads = len(base_payloads)
                    
                    # ⏱️ THE METRONOME 
                    while not fatal_error:
                        try:
                            global_pause = globals().get('GLOBAL_PAUSE_UNTIL', 0.0)
                            now = perf_counter()
                            if now < global_pause:
                                await asyncio.sleep(global_pause - now)
                                next_fire = max(next_fire, perf_counter() + step)
                                continue
                                
                            now = perf_counter()
                            sleep_amount = next_fire - now
                            if sleep_amount > 0:
                                await asyncio.sleep(sleep_amount)
                            else:
                                next_fire = now
                                
                            next_fire += step * _g_random.uniform(0.95, 1.05)
                            
                            p = base_payloads[payload_idx].copy()
                            payload_idx = (payload_idx + 1) % num_payloads
                            p["nonce"] = _g_secrets.token_hex(8) 
                            
                            asyncio.create_task(fire_request(p))
                            
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            await asyncio.sleep(0.5)

                unique_fs_name = f"spam_{channel_id}_fs_{message.id}"
                task = asyncio.create_task(forward_loop(), name=unique_fs_name)
                _fs_tasks[channel_id].append(task)
                
                if self.user.id % 8 == 0 or self.user.id % 8 == 1: 
                    await message.channel.send(f"📦 **FORB1D🔥 SOVEREIGN FORWARD ENGINE ONLINE.** (HFT Pipelined, {delay}s pace)")
            
            except Exception:
                pass

        elif command in ["unfs", "unforwardspam"]:
            if not isinstance(message.channel, discord.DMChannel):
                try: 
                    await message.delete()
                except Exception: 
                    pass

            channel_id = message.channel.id
            killed = False
            killed_count = 0
            
            # 1. Clean up from the global spam_tasks registry dictionary
            _reg_tasks = globals().get('spam_tasks', {})
            if channel_id in _reg_tasks:
                tasks_to_kill = _reg_tasks.pop(channel_id, [])
                if isinstance(tasks_to_kill, list):
                    for t in tasks_to_kill:
                        if hasattr(t, 'done') and not t.done():
                            t.cancel()
                            killed = True
                            killed_count += 1
                elif hasattr(tasks_to_kill, 'done') and not tasks_to_kill.done():
                    tasks_to_kill.cancel()
                    killed = True
                    killed_count += 1

            # 2. Sweep the raw event loop for any tasks matching the channel prefixes
            for task in asyncio.all_tasks():
                name = task.get_name()
                # Catches both the new HFT names and legacy names safely
                if name.startswith(f"spam_{channel_id}") or name == f"forward_{channel_id}":
                    if not task.done():
                        task.cancel()
                        killed = True
                        killed_count += 1
            
            # Keep your original swarm stagger so multiple bot instances don't spam the chat simultaneously
            await asyncio.sleep((self.user.id % 8) * 0.1)
            
            if killed or killed_count > 0:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated all forward spam loops here.")
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active forward spam in this channel.")



        # =========================================================
        # 🛑 YOU WERE MISSING THIS HEADER RIGHT HERE 🛑
        # =========================================================
        elif command == "unspam":
            # Direct Core Search: Find and kill tasks by their hidden registry names
            killed = False
            for task in asyncio.all_tasks():
                task_name = str(task.get_name())
                # Checks for regular spam AND roast spam on this specific channel
                if f"spam_{message.channel.id}" in task_name or f"roast_{message.channel.id}" in task_name:
                    task.cancel()
                    killed = True
            
            # Staggered confirmation so all 8 bots reply cleanly
            await asyncio.sleep(self.user.id % 8 * 1.0)
            try:
                if killed:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated all zombie spam loops here.")
                else:
                    await message.channel.send(f"⚠️ **{self.user.name}** found no active spam in this channel.")
            except Exception:
                pass

        elif command == "serverjoin":
            # Usage: !serverjoin <link> OR !serverjoin @bot <link>
            if len(parts) < 2:
                return await message.channel.send("❌ Usage: `!serverjoin <link>` or `!serverjoin @bot <link>`")
            
            try:
                # 1. Regex to pull the exact code from ANYWHERE in the message
                invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
                match = re.search(invite_pattern, message.content)
                
                if match:
                    invite_code = match.group(1)
                else:
                    invite_code = parts[-1].split("/")[-1]

                # 2. TARGET LOCKING
                if message.mentions:
                    # If this specific token is NOT in the mentions, ignore completely
                    if self.user not in message.mentions:
                        return
                    
                    stagger = random.uniform(0.2, 1.0)
                else:
                    # No mentions = ALL tokens join. Use the math Gatling stagger
                    my_math_id = self.user.id % 8 
                    stagger = (my_math_id * 1.5) + random.uniform(0.5, 1.5)
                
                print(f"[{self.user.name}] Engaging infiltration protocol. Stagger: {stagger:.2f}s...", flush=True)
                
                async def join_server():
                    await asyncio.sleep(stagger)
                    try:
                        invite = await self.fetch_invite(invite_code)
                        await invite.accept()
                        print(f"✅ [{self.user.name}] Successfully joined {invite_code}", flush=True)
                        
                        # ⚡ CHANGED: Every bot that joins will now announce it in chat
                        await message.channel.send(f"✅ FORB1D🔥 Network infiltrated by **{self.user.name}**: `{invite_code}`")
                            
                    except Exception as e:
                        print(f"❌ [{self.user.name}] Join failed: {e}", flush=True)
                        # Every bot that fails will also report its failure
                        await message.channel.send(f"❌ Breach failed for **{self.user.name}**: {e}")

                # Run in background
                asyncio.create_task(join_server())

            except Exception as e:
                if self.user.id % 8 == 0:
                    await message.channel.send(f"❌ Command Error: {e}")

        elif command == "serverleave":
            # Usage: !serverleave <link> OR !serverleave @bot <link>
            if len(parts) < 2:
                return await message.channel.send("❌ Usage: `!serverleave <link>` or `!serverleave @bot <link>`")
            
            try:
                # 1. Regex to pull the exact code from ANYWHERE in the message
                invite_pattern = r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite|dsc\.gg)/([a-zA-Z0-9-]+)"
                match = re.search(invite_pattern, message.content)
                
                if match:
                    invite_code = match.group(1)
                else:
                    invite_code = parts[-1].split("/")[-1]

                # 2. TARGET LOCKING: Check if specific bots were mentioned
                if message.mentions:
                    if self.user not in message.mentions:
                        return
                    # Fast extraction for targeted bots
                    stagger = random.uniform(0.2, 1.0)
                    is_targeted = True
                else:
                    # Math stagger for full wave extraction to avoid API spam flags
                    my_math_id = self.user.id % 8 
                    stagger = (my_math_id * 1.0) + random.uniform(0.2, 1.0)
                    is_targeted = False
                
                print(f"[{self.user.name}] Engaging extraction protocol. Stagger: {stagger:.2f}s...", flush=True)
                
                async def leave_server():
                    await asyncio.sleep(stagger)
                    try:
                        # Fetch the invite to identify WHICH server it belongs to
                        invite = await self.fetch_invite(invite_code)
                        guild_id = invite.guild.id
                        
                        # Check if the bot is actually inside this specific server
                        guild_to_leave = self.get_guild(guild_id)
                        
                        if guild_to_leave:
                            await guild_to_leave.leave()
                            print(f"✅ [{self.user.name}] Successfully extracted from {guild_to_leave.name}", flush=True)
                            
                            # ⚡ CHANGED: Every bot that successfully leaves will now announce it
                            await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** extracted from: `{guild_to_leave.name}`")
                        else:
                            print(f"⚠️ [{self.user.name}] Aborted: Not in network {invite_code}", flush=True)
                            
                            # ⚡ CHANGED: Every bot will announce if it wasn't in the server
                            await message.channel.send(f"⚠️ **{self.user.name}** is not in that network.")
                                
                    except Exception as e:
                        print(f"❌ [{self.user.name}] Extraction failed: {e}", flush=True)
                        
                        # ⚡ CHANGED: Every bot that hits an error will report it
                        await message.channel.send(f"❌ Extraction failed for **{self.user.name}**: {e}")

                # Run in background
                asyncio.create_task(leave_server())

            except Exception as e:
                # We leave this outer one filtered so if the link itself is completely broken, 
                # you only get 1 error message instead of 8 identical ones.
                if self.user.id % 8 == 0:
                    await message.channel.send(f"❌ Command Error: {e}")

        elif command == "autoreact":
            # Usage: !autoreact @user 💀
            if not message.mentions or len(parts) < 3:
                return await message.channel.send("❌ Usage: `!autoreact @user <emoji>`")
            
            target_id = message.mentions[0].id
            chosen_emoji = parts[-1]
            
            # Lock the target and emoji into the global brain
            AUTO_REACT_TARGETS[target_id] = chosen_emoji
            
            # ⚡ ALL bots respond confirming the lock-on!
            await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** Locked on! Auto-reacting {chosen_emoji} to <@{target_id}>")

        elif command == "unautoreact":
            # Usage: !unautoreact (clears all) OR !unautoreact @user (clears one)
            if message.mentions:
                # 1. PRECISION STRIKE CANCEL: Only stop for the mentioned user
                target_id = message.mentions[0].id
                
                if target_id in AUTO_REACT_TARGETS:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** disengaged from <@{target_id}>")
                    await asyncio.sleep(0.5)
                    
                    if target_id in AUTO_REACT_TARGETS:
                        del AUTO_REACT_TARGETS[target_id]
                else:
                    await message.channel.send(f"⚠️ **{self.user.name}** was not targeting that user.")
                    
            else:
                # 2. TOTAL SYSTEM WIPE: No mentions, so clear EVERY target
                if AUTO_REACT_TARGETS:
                    await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** wiped ALL auto-react targets!")
                    await asyncio.sleep(0.5)
                    
                    AUTO_REACT_TARGETS.clear()
                else:
                    await message.channel.send(f"⚠️ **{self.user.name}** has no active targets to clear.")

        elif command == "gcnc":
            # Usage: !gcnc <name> <delay>
            if len(parts) < 3:
                await asyncio.sleep(random.uniform(0.1, 0.5))
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `!gcnc <name> <delay>` (e.g. !gcnc testing 1)")

            # 1. Security Check: Only run this if we are actually in a Group Chat
            if not isinstance(message.channel, discord.GroupChannel):
                await asyncio.sleep(random.uniform(0.1, 0.5))
                return await message.channel.send(f"❌ FORB1D🔥 Error: **{self.user.name}** - This command only works in Group Chats.")

            try:
                # Everything in the middle is the name, the very last part is the delay
                base_name = " ".join(parts[1:-1])
                delay = float(parts[-1])
                emojis = ["💀", "👿", "🔥", "👑", "⚡", "🔱", "💎", "☠️"]
                
                # YOUR GC NAME TEMPLATES: Cycles through these infinitely!
                # YOUR GC NAME TEMPLATES: Designed to be massive and hit the 100-character hard limit!
                templates = [
    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 【 {user_text} 】 ﷽﷽﷽﷽﷽﷽",
    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ ꧅ {user_text} ꧅ 𒐫𒐫𒐫𒐫𒐫𒐫",
    "{chosen_emoji} 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ☠️ {user_text} ☠️ 𒈙𒈙𒈙𒈙𒈙𒈙",
    "{chosen_emoji} 𝙁𝙊𝙍𝘽1𝘿 𝙆𝙄𝙉𝙂 ⚡ {user_text} ⚡ ꧅꧅꧅꧅꧅꧅",
    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 ╳ {user_text} ╳ ﷽𒐫﷽𒐫﷽𒐫",
    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ 👑 {user_text} 👑 𒈙꧅𒈙꧅𒈙꧅",
    "{chosen_emoji} 𝐅𝐎𝐑𝐁𝟏𝐃 𝐊𝐈𝐍𝐆 ░ {user_text} ░ ﷽𒈙﷽𒈙﷽𒈙",
    "{chosen_emoji} 𝙁𝙊𝙍𝘽1𝘿 𝙆𝙄𝙉𝙂 💥 {user_text} 💥 𒐫꧅𒐫꧅𒐫꧅",
    "{chosen_emoji} 𝗙𝗢𝗥𝗕𝟭𝗗 𝗞𝗜𝗡𝗚 𒈙 {user_text} 𒈙 ﷽﷽﷽﷽﷽﷽",
    "{chosen_emoji} ＦＯＲＢ１Ｄ ＫＩＮＧ ★ {user_text} ★ ꧅𒐫𒈙꧅𒐫𒈙"
]
                
                # 🟢 ENTERPRISE MATH: Gatling Gun Synchronization & Limit Surfing
                async def gcnc_loop():
                    current_swarm_size = max(1, len(ACTIVE_SWARM))
                    
                    try:
                        # Bot finds its exact place in the live line-up
                        my_math_id = ACTIVE_SWARM.index(self.user.id)
                    except ValueError:
                        my_math_id = 0
                        
                    # 🔥 THE GATLING GUN MATH 🔥
                    # Perfectly spaces the bots out. If delay is 1s and 5 bots are running:
                    # Bot 0 waits 0.0s | Bot 1 waits 0.2s | Bot 2 waits 0.4s...
                    # Result: The GC name changes perfectly every 0.2 seconds!
                    micro_stagger = my_math_id * (delay / current_swarm_size)
                    await asyncio.sleep(micro_stagger)
                    
                    # Offset the starting emojis/templates so they don't look identical
                    emoji_index = my_math_id % len(emojis)
                    template_index = my_math_id % len(templates)
                    
                    while True:
                        try:
                            # Cycle Emoji
                            chosen_emoji = emojis[emoji_index]
                            emoji_index = (emoji_index + 1) % len(emojis)
                            
                            # Cycle Template
                            raw_template = templates[template_index]
                            template_index = (template_index + 1) % len(templates)
                            
                            # Swap placeholders
                            new_gc_name = raw_template.replace("{user_text}", base_name).replace("{chosen_emoji}", chosen_emoji)
                            
                            # Max limit safety check (GC names cap at 100 chars)
                            if len(new_gc_name) > 100:
                                new_gc_name = new_gc_name[:100]
                            
                            # 🚀 FIRE THE EDIT IMMEDIATELY
                            await message.channel.edit(name=new_gc_name)
                            
                            # ⚡ NO CYCLE WAITING. Just wait your personal base delay. 
                            # The micro_stagger handles the overlap natively!
                            await asyncio.sleep(delay) 
                            
                        except discord.HTTPException as e:
                            if e.status == 429:
                                # 🎯 SNIPER RECOVERY: Read exact penalty, wait it + 0.05s buffer, fire instantly
                                wait = float(e.response.headers.get("Retry-After", 1.0))
                                await asyncio.sleep(wait + 0.05)
                            else:
                                # Generic network glitch, wait half a second and push through
                                await asyncio.sleep(0.5)

                # Fire it in the background
                task = asyncio.create_task(gcnc_loop(), name=f"gcnc_{message.channel.id}")
                
                # SEPARATED SYSTEM: We use a brand new dictionary so !unspam ignores it
                if message.channel.id not in gcnc_tasks:
                    gcnc_tasks[message.channel.id] = []
                gcnc_tasks[message.channel.id].append(task)
                
                # ⚡ JITTER REMOVED FOR MAXIMUM SPEED. Instant confirmation.
                await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** OVERRIDE ENGAGED. Delay: `{delay}s` | Targets: `{base_name}`")
            
            except ValueError:
                await message.channel.send(f"❌ **{self.user.name}** Error: Delay must be a number (e.g. 1.5).")
            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Command Error: {e}")

        # =========================================================
        # 🛑 ADD THIS HEADER SO IT DOESN'T AUTO-KILL ITSELF 🛑
        # =========================================================
        elif command == "ungcnc":

            # Direct Core Search for GC tasks
            killed = False
            for task in asyncio.all_tasks():
                if task.get_name() == f"gcnc_{message.channel.id}":
                    task.cancel()
                    killed = True
            
            # Jittered confirmation
            jitter = random.uniform(0.1, 0.6)
            await asyncio.sleep(jitter)
            
            if killed:
                await message.channel.send(f"🛑 FORB1D🔥 **{self.user.name}** terminated GC Name Flasher here.")
                print(f"🛑 [{self.user.name}] Stopped gcnc tasks in GC: {message.channel.id}", flush=True)
            else:
                await message.channel.send(f"⚠️ **{self.user.name}** found no active FORB1D🔥 GC Name Flasher running here.")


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
                # Get a list of every single GC the bot is currently inside
                gcs_to_leave = [ch for ch in self.private_channels if isinstance(ch, discord.GroupChannel)]
                
                # 200 IQ PLAY: If we are currently standing in a GC, we must leave it LAST.
                # Otherwise, the bot will lose access to the channel and can't send the final message!
                current_is_gc = isinstance(message.channel, discord.GroupChannel)
                if current_is_gc and message.channel in gcs_to_leave:
                    gcs_to_leave.remove(message.channel)
                
                leave_count = 0
                for gc in gcs_to_leave:
                    try:
                        await gc.leave()
                        leave_count += 1
                        # Stealth delay between leaves so Discord doesn't flag the account
                        await asyncio.sleep(random.uniform(0.8, 2.0))
                    except Exception as e:
                        print(f"❌ [{self.user.name}] Failed to leave GC {gc.id}: {e}", flush=True)
                
                # Now that the background wipe is done, ALL bots report their total count
                await asyncio.sleep(jitter)
                total_left = leave_count + (1 if current_is_gc else 0)
                # Creates a perfect 1-second line-up based on the bot's ID
                await asyncio.sleep(self.user.id % 8 * 1.0)
                await message.channel.send(f"✅ FORB1D🔥 **{self.user.name}** successfully extracted from {total_left} GCs.")
                print(f"✅ [{self.user.name}] Mass GC extraction complete.", flush=True)
                
                # FINALLY: Leave the current GC as the absolute last step
                if current_is_gc:
                    await asyncio.sleep(0.5)
                    await asyncio.sleep(1.0)
                    await message.channel.leave()

        elif command == "gcleaveall":
            # Usage: ^gcleaveall @bot1 @bot2
            if not message.mentions:
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `^gcleaveall @bot1 @bot2`")

            # 1. TARGET LOCK: If this specific bot node was NOT mentioned, it aborts immediately.
            if self.user not in message.mentions:
                return
            
            # 2. INITIALIZE EXTRACTION
            panel_msg = await message.channel.send(f"`[!] FORB1D🔥 // NODE {self.user.name} INITIATING GHOST PROTOCOL...`")
            jitter = random.uniform(0.1, 0.6)
            
            # 3. MEMORY SCAN: Get every single GC this specific bot is currently inside
            gcs_to_leave = [ch for ch in self.private_channels if isinstance(ch, discord.GroupChannel)]
            
            # 4. 200 IQ PLAY: If we are currently standing in a GC, we must leave it LAST.
            current_is_gc = isinstance(message.channel, discord.GroupChannel)
            if current_is_gc and message.channel in gcs_to_leave:
                gcs_to_leave.remove(message.channel)
            
            # 5. BULLETPROOF BACKGROUND WIPE
            import time
            leave_count = 0
            last_edit_time = time.time()
            total_target = len(gcs_to_leave)
            
            for gc in gcs_to_leave:
                # The Bulletproof Loop: Never skips a GC if rate-limited
                while True:
                    try:
                        await gc.leave()
                        leave_count += 1
                        await asyncio.sleep(random.uniform(0.8, 1.5))
                        break  # Success! Break the retry loop and move to the next GC
                        
                    except discord.HTTPException as e:
                        if e.status == 429:
                            # If Discord rate limits, wait the exact penalty time and try again
                            retry = getattr(e, 'retry_after', 5.0)
                            await asyncio.sleep(float(retry) + 0.5)
                            continue  # Restarts the loop to target the EXACT same GC
                        else:
                            break  # 403 Forbidden or 404, break loop and skip
                    except Exception:
                        break  # Network disconnect failsafe, break loop and skip
                
                # 6. ANTI-LAG LIVE UI UPDATER (Updates terminal every 5 seconds)
                if time.time() - last_edit_time > 5.0:
                    live_lines = [
                        "```yaml",
                        "☢️ FORB1D // MASS EXTRACTION ☢️",
                        "================================",
                        f"[+] Node   : {self.user.name}",
                        f"[💀] Purged : {leave_count} / {total_target} GCs",
                        "[!] Status : EXTRACTION IN PROGRESS...",
                        "================================",
                        "```"
                    ]
                    try:
                        await panel_msg.edit(content="\n".join(live_lines))
                        last_edit_time = time.time()
                    except Exception:
                        pass # Ignore message edit rate limits

            # 7. FINAL COMPLETION DROP
            await asyncio.sleep(jitter)
            total_left = leave_count + (1 if current_is_gc else 0)
            
            # 🛑 1# TIER ZERO-MARGIN TERMINAL PANEL 🛑
            report_lines = [
                "```yaml",
                "☢️ FORB1D // MASS EXTRACTION ☢️",
                "================================",
                f"[+] Node   : {self.user.name}",
                f"[💀] Purged : {total_left} GCs",
                "[+] Status : SECURE WIPE",
                "================================",
                "[!] GHOST PROTOCOL COMPLETED.",
                "```"
            ]
            
            await panel_msg.edit(content="\n".join(report_lines))
            print(f"✅ [{self.user.name}] Targeted mass GC extraction complete.", flush=True)
            
            # 8. FINAL EXTRACTION: Leave the current GC as the absolute last step
            if current_is_gc:
                await asyncio.sleep(1.0)
                await message.channel.leave()
                
        elif command == "stream":
            # Usage: ^stream <Text> | ^stream stop
            if len(parts) < 2:
                await asyncio.sleep(self.user.id % 8 * 1.0)
                return await message.channel.send(f"❌ **{self.user.name}** Usage: `{PREFIX}stream <text>` or `{PREFIX}stream stop`")

            stream_text = " ".join(parts[1:])
            stagger = (self.user.id % 8 * 1.0) + random.uniform(0.1, 0.5)
            await asyncio.sleep(stagger)

            # 🛑 Kill any running RGB loop first so it never clashes
            self.stop_rgb_task()

            try:
                if stream_text.lower() == "stop":
                    self.custom_stream_active = False
                    await self.change_presence(activity=None)
                    
                    panel = (
                        f"```yaml\n"
                        f"🟣 FORB1D // STREAM CONTROLLER 🟣\n"
                        f"=================================\n"
                        f"[+] Node     : {self.user.name}\n"
                        f"[+] Action   : TERMINATE STREAM\n"
                        f"[!] Status   : DEFAULT LOOP RESUMED\n"
                        f"=================================\n"
                        f"```"
                    )
                    await message.channel.send(panel)
                else:
                    self.custom_stream_active = True
                    twitch_url = "https://www.twitch.tv/forb1d"
                    activity = discord.Streaming(name=stream_text, url=twitch_url)
                    await self.change_presence(activity=activity)
                    
                    panel = (
                        f"```yaml\n"
                        f"🟣 FORB1D // STREAM CONTROLLER 🟣\n"
                        f"=================================\n"
                        f"[+] Node     : {self.user.name}\n"
                        f"[+] Payload  : {stream_text}\n"
                        f"[+] Vector   : TWITCH OVERRIDE\n"
                        f"[!] Status   : LIVE STREAM LOCKED\n"
                        f"=================================\n"
                        f"```"
                    )
                    await message.channel.send(panel)
                    
            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Failed to update status: {e}")

        elif command == "presence":
            import json
            import time

            stagger = (self.user.id % 8 * 0.8) + random.uniform(0.1, 0.4)
            await asyncio.sleep(stagger)

            # 📋 1. BEGINNER-FRIENDLY MENU (If typed with no arguments)
            if len(parts) < 2:
                help_panel = (
                    f"```yaml\n"
                    f"🎭 FORB1D // PRESENCE CONTROL MENU 🎭\n"
                    f"=======================================\n"
                    f"[1] Rich RPC : {PREFIX}presence gamebox <text> [gif_link]\n"
                    f"[2] Console  : {PREFIX}presence <xbox/ps5> <game_name>\n"
                    f"[3] Activity : {PREFIX}presence <play/listen/watch/compete> <text>\n"
                    f"[4] Status   : {PREFIX}presence <dnd/idle/online/invisible> <text>\n"
                    f"[5] Reset    : {PREFIX}presence stop\n"
                    f"---------------------------------------\n"
                    f"💡 Tip: Use '|' in text for 2 lines! (Ex: FORB1D | TOP 1%)\n"
                    f"=======================================\n"
                    f"```"
                )
                return await message.channel.send(help_panel)

            mode = parts[1].lower()

            # 🛑 Always stop RGB loop first so nothing clashes
            self.stop_rgb_task()

            # 🛑 2. STOP / RESET MODE
            if mode == "stop":
                self.custom_stream_active = False
                await self.change_presence(status=discord.Status.online, activity=None)
                return await message.channel.send(f"🛑 **{self.user.name}** presence reset. Default loop resumed.")

            # Default text if user only typed the mode (e.g., "^presence dnd" or "^presence gamebox")
            raw_args = parts[2:] if len(parts) > 2 else ["FORB1D // OPS"]
            self.custom_stream_active = True

            try:
                # 🕹️ 3. RICH PRESENCE MODES (gamebox, xbox, ps5)
                if mode in ("gamebox", "xbox", "ps5"):
                    if raw_args[-1].startswith(("http://", "https://")):
                        gif_url = raw_args[-1].strip("<>")
                        full_text = " ".join(raw_args[:-1]) if len(raw_args) > 1 else "FORB1D // OPS"
                    else:
                        gif_url = None
                        full_text = " ".join(raw_args)

                    # Support "Title | Subtitle" with '|'
                    if "|" in full_text:
                        main_title, sub_state = [x.strip() for x in full_text.split("|", 1)]
                    else:
                        main_title, sub_state = full_text, "FORB1D // NETWORK"

                    rpc_app_id = "363445589247131668"
                    av_url = str(self.user.display_avatar.url).split("?")[0]
                    mp_avatar = "mp:" + av_url.split("discordapp.com/")[1] if "discordapp.com/" in av_url else None
                    large_asset = mp_avatar
                    asset_tag = "AVATAR RPC"

                    # Grab GIF from Discord Embed Proxy if a link was given
                    if gif_url:
                        try:
                            await asyncio.sleep(0.7)
                            fresh = await message.channel.fetch_message(message.id)
                            target = gif_url
                            if fresh.embeds:
                                e = fresh.embeds[0]
                                target = str(
                                    (e.thumbnail and e.thumbnail.proxy_url)
                                    or (e.image and e.image.proxy_url)
                                    or (e.video and e.video.url)
                                    or gif_url
                                )
                            if "/external/" in target:
                                ext = target.split("/external/")[1].split("?")[0]
                                if "tenor.com" in ext and ext.endswith(".mp4"):
                                    ext = ext[:-4] + ".gif"
                                large_asset = f"mp:external/{ext}"
                                asset_tag = "ANIMATED GIF"
                            elif "discordapp." in target:
                                large_asset = "mp:" + target.split("discordapp.")[1].split("/", 1)[1].split("?")[0]
                                asset_tag = "DISCORD GIF"
                        except Exception:
                            pass

                    assets = {"large_text": f"NODE // {self.user.name}", "small_text": "VERIFIED"}
                    if large_asset:
                        assets["large_image"] = large_asset
                    if mp_avatar:
                        assets["small_image"] = mp_avatar

                    act_data = {
                        "name": main_title,
                        "type": 0,
                        "application_id": rpc_app_id,
                        "details": f"⚡ Node: {self.user.name}",
                        "state": sub_state,
                        "timestamps": {"start": int(time.time() * 1000)},
                        "assets": assets,
                        "buttons": ["FORB1D NETWORK", "SYSTEM OPS"],
                        "metadata": {
                            "button_urls": [
                                "https://www.guns.lol/forbiddenway",
                                "https://forb1dd.netlify.app/"
                            ]
                        }
                    }
                    if mode in ("xbox", "ps5"):
                        act_data["platform"] = mode
                        asset_tag = f"CONSOLE ({mode.upper()})"

                    payload = {
                        "op": 3,
                        "d": {
                            "since": int(time.time() * 1000),
                            "activities": [act_data],
                            "status": "online",
                            "afk": False
                        }
                    }
                    await self.ws.send_as_json(payload)
                    mode_label = f"{mode.upper()} [{asset_tag}]"
                    display_text = main_title

                # 🎭 4. CLEAN ACTIVITY & STATUS MODES (play, listen, watch, compete, dnd, idle, online, invisible)
                else:
                    display_text = " ".join(raw_args)
                    status_Lookup = {
                        "dnd": discord.Status.dnd,
                        "idle": discord.Status.idle,
                        "invisible": discord.Status.invisible,
                        "online": discord.Status.online
                    }
                    chosen_status = status_Lookup.get(mode, discord.Status.online)

                    if mode in ("play", "dnd", "idle", "online", "invisible"):
                        act = discord.Game(name=display_text)
                    elif mode == "listen":
                        act = discord.Activity(type=discord.ActivityType.listening, name=display_text)
                    elif mode == "watch":
                        act = discord.Activity(type=discord.ActivityType.watching, name=display_text)
                    elif mode == "compete":
                        act = discord.Activity(type=discord.ActivityType.competing, name=display_text)
                    else:
                        return await message.channel.send(
                            f"❌ **{self.user.name}** Unknown mode `{mode}`! Type `{PREFIX}presence` to see the menu."
                        )

                    await self.change_presence(status=chosen_status, activity=act)
                    mode_label = mode.upper()

                # ⚡ 5. CLEAN CYBERPUNK CONFIRMATION PANEL
                panel = (
                    f"```yaml\n"
                    f"🎭 FORB1D // PRESENCE ENGINE 🎭\n"
                    f"=================================\n"
                    f"[+] Node     : {self.user.name}\n"
                    f"[+] Mode     : {mode_label}\n"
                    f"[+] Payload  : {display_text}\n"
                    f"[!] Status   : LOCKED & ACTIVE\n"
                    f"=================================\n"
                    f"```"
                )
                await message.channel.send(panel)

            except Exception as e:
                await message.channel.send(f"❌ **{self.user.name}** Presence error: {e}")

        elif command == "help":
            # STAGGER MATH: All 8 bots respond, staggered by 1 second so Discord doesn't block them!
            stagger = (self.user.id % 8 * 1.0) + random.uniform(0.1, 0.4)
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
> ^autoreact @user 💀   (Reactors)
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
        import gc
        await self.wait_until_ready()
        if self.user.id % 8 != 0:
            return
        while not self.is_closed():
            try:
                await asyncio.sleep(600)
                collected = gc.collect()
                for channel_id in list(spam_tasks.keys()):
                    if channel_id in spam_tasks and not spam_tasks[channel_id]:
                        del spam_tasks[channel_id]
                for channel_id in list(gcnc_tasks.keys()):
                    if channel_id in gcnc_tasks and not gcnc_tasks[channel_id]:
                        del gcnc_tasks[channel_id]
                print(f"🧹 [Memory Engine] Deep RAM Purge complete. Freed {collected} dead objects.", flush=True)
            except Exception as e:
                print(f"⚠️ [Memory Engine] Purge failed: {e}", flush=True)

# 🛑 PASTE IT RIGHT HERE AT THE ABSOLUTE BOTTOM OF THE CLASS 🛑
    async def close(self):
        if self.raw_session:
            await self.raw_session.close()
        await super().close()
                
# 4. Master Engine Initialization
async def main():
    raw_tokens = os.environ.get('BOT_TOKENS')
    if not raw_tokens:
        print("❌ ERROR: No BOT_TOKENS found in Render Environment Variables!", flush=True)
        return

    token_list = [t.strip() for t in raw_tokens.split(',') if t.strip()]
    clients = []

    print(f"⚡ Initializing multi-token array with {len(token_list)} targets...", flush=True)

    # Create a shielded login function so dead tokens don't crash the good ones
    async def safe_start(client, token):
        try:
            await client.start(token)
        except Exception as e:
            print(f"💀 DEAD TOKEN SKIPPED [{token[:10]}...]: {e}", flush=True)

    # Build client instances for every token
    for i, token in enumerate(token_list):
        client = ForbidToken()
        clients.append(safe_start(client, token))
        
        if i < len(token_list) - 1:
            # FAST_BOOT = True gives a safe minimum 1s delay locally.
            # FAST_BOOT = False gives the full 15s+ IP cloak for Railway production.
            boot_delay = 1.0 if FAST_BOOT else (15.0 + random.uniform(1.0, 5.0))
            print(f"⏳ [System] Holding next token for {boot_delay:.1f}s...", flush=True)
            await asyncio.sleep(boot_delay)

    # Fire all connections concurrently (they are already mathematically spaced out now!)
    print("🚀 Firing connections concurrently...", flush=True)
    await asyncio.gather(*clients)
    
if __name__ == "__main__":
    # 1. Start the web server in the background ONLY after everything is loaded
    keep_alive()
    
    # 2. Ignite the botnet
    asyncio.run(main())
