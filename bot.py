import asyncio
import base64
from datetime import datetime
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request


def ensure_dependencies(packages: list[str]) -> None:
    """Automatically installs missing Python packages on first run."""
    missing = []
    for pkg in packages:
        mod_name = "telethon" if pkg == "telethon" else pkg.split("[")[0].replace("-", "_")
        if importlib.util.find_spec(mod_name) is None:
            missing.append(pkg)

    if not missing:
        return

    print(f"[AUTO-INSTALL] Installing missing packages: {', '.join(missing)}")
    cmds = [
        [sys.executable, "-m", "pip", "install", "--upgrade", "pip", "--break-system-packages"],
        [sys.executable, "-m", "pip", "install", "--break-system-packages", *missing],
        [sys.executable, "-m", "pip", "install", *missing],
    ]
    for idx, cmd in enumerate(cmds):
        try:
            res = subprocess.run(cmd, check=False)
            if idx >= 1 and res.returncode == 0:
                break
        except Exception as e:
            print(f"[AUTO-INSTALL] Warning: {e}")


ensure_dependencies(["telethon", "SpeechRecognition"])

from telethon import TelegramClient, events, Button, functions, types  # noqa: E402
from telethon.sessions import StringSession  # noqa: E402
from telethon.errors import FloodWaitError  # noqa: E402


def _parse_int_env(var_name: str, default_val: int) -> int:
    raw = os.getenv(var_name, "").strip()
    if not raw:
        return default_val
    try:
        return int(raw)
    except ValueError:
        return default_val


def _parse_bool_env(var_name: str, default_val: bool) -> bool:
    raw = os.getenv(var_name, "").strip().lower()
    if not raw:
        return default_val
    return raw in ("1", "true", "yes", "on")


def _hash_secret(secret_val: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{secret_val}".encode("utf-8")).hexdigest()


# ==================== CONFIGURATION ====================
API_ID = _parse_int_env("API_ID", 36301513)
API_HASH = os.getenv("API_HASH", "60c4109b703f6f3bce1fb2efe94f34c2").strip()
SESSION_STRING = os.getenv(
    "SESSION_STRING",
    "1BVtsOJ0Buyh3DErheUH-Zj2E-ruUE4cgZd-qNzrMxVkX9fm0vdDDKy9uQ5B8_C1fXpwkePut1aoenRLJu8_4fq6ccc49WHp2fhSOIpPmBcQCnj-uPiSQ8EZyClshjZbSFFu7ZpZaqF2ddQXe8jsHoyxYEYeEVplxzdLf9FZe3SbXSrKHxi0rejSsRfC-rBAjMD5zv0dCveph4Zg9WC6Egmr2QSGhG6XQLeecrzaldQXaSVTnFqoF-6UzcU6gdusvGsYby0HhZkycYlhtxO29aVuysAxVQxA8qRcc-OIFm00hAzR40CQCJ5RxgR4tw_yIW0CKnbSobTrWwLX452PGqeHUALmOu2E=",
).strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "8407462745:AAEhP_2NButqY6TfwQMxwStQN34WTuatpEs").strip()

OWNER_ID = _parse_int_env("OWNER_ID", 8128747719)
PERSONAL_BOT_CHAT_ID = _parse_int_env("PERSONAL_BOT_CHAT_ID", 8128747719)

REQUIRE_OWNER_PIN = _parse_bool_env("REQUIRE_OWNER_PIN", True)
INITIAL_OWNER_PIN = os.getenv("OWNER_PIN", "2026").strip()
MAX_PIN_ATTEMPTS = 3
PIN_LOCK_SECONDS = 600
OWNER_AUTO_LOCK_SECONDS = _parse_int_env("OWNER_AUTO_LOCK_SECONDS", 900)

MAX_WELCOME_PER_USER = 2
MAX_WRONG_PASS_ATTEMPTS = 3
PASS_LOCK_SECONDS = 300

RATE_LIMIT_WINDOW_SEC = 5
RATE_LIMIT_MAX_MSGS = 5

CONFIG_FILE = "bot_panel_state.json"
BACKUP_CONFIG_FILE = "bot_panel_state.json.bak"
AUDIT_LOG_FILE = "security_audit.log"
EXPORT_DIR = "exported_reports"

_save_dirty = False
_save_task: asyncio.Task | None = None
_me_id_cache: int | None = None
_moderation_cache: dict[str, tuple[bool, str, float]] = {}
# =======================================================

SWITCH_KEYS = (
    "voice_enabled",
    "text_enabled",
    "photo_enabled",
    "file_enabled",
    "auto_delete_enabled",
    "auto_forward_files",
    "offline_mode",
    "name_rotate_enabled",
    "bio_rotate_enabled",
    "photo_rotate_enabled",
    "welcome_enabled",
    "anti_link_enabled",
    "anti_spam_guard",
    "auto_reply_enabled",
    "stealth_mode",
    "auto_typing_enabled",
    "auto_read_enabled",
    "pm_guard_enabled",
    "live_clock_bio_enabled",
    "auto_react_enabled",
    "deleted_msg_log_enabled",
    "edited_msg_log_enabled",
    "watchword_alert_enabled",
    "call_guard_enabled",
    "call_auto_block_enabled",
    "sticker_nsfw_block_enabled",
    "bad_video_block_enabled",
)

DEFAULT_CONFIG = {
    "dashboard_enabled": True,
    "panic_lockdown": False,
    "active_menu_page": "main",
    "saved_switches_snapshot": None,
    "pin_salt": "",
    "pin_hash": "",
    "voice_enabled": True,
    "text_enabled": True,
    "photo_enabled": True,
    "file_enabled": True,
    "auto_delete_enabled": True,
    "auto_delete_seconds": 600,
    "auto_forward_files": True,
    "vault_chat_id": PERSONAL_BOT_CHAT_ID,
    "welcome_enabled": True,
    "welcome_message": "Welcome! Send a valid keyword or File Name + Password to access protected items.",
    "welcome_sent_counts": {},
    "offline_mode": False,
    "offline_return_time": "05:10 PM",
    "offline_minutes_left": 10,
    "name_rotate_enabled": False,
    "name_rotate_seconds": 120,
    "name_list": [],
    "name_index": 0,
    "bio_rotate_enabled": False,
    "bio_rotate_seconds": 180,
    "bio_list": [],
    "bio_index": 0,
    "current_bio": "",
    "photo_rotate_enabled": False,
    "photo_rotate_seconds": 300,
    "photo_list": [],
    "photo_index": 0,
    "live_clock_bio_enabled": False,
    "live_clock_prefix": "Active",
    "current_username": "",
    "username_list": [],
    "blocked_users": [],
    "trusted_users": [],
    "approved_pm_users": [],
    "anti_link_enabled": True,
    "anti_spam_guard": True,
    "auto_reply_enabled": True,
    "ai_enabled": False,
    "ai_api_url": "https://api.openai.com/v1/chat/completions",
    "ai_api_key": "",
    "ai_model_id": "gpt-4o-mini",
    "ai_system_prompt": (
        "You are the personal account assistant of MD SujonHossan (admin). "
        "Only answer messages related to the admin's personal status, availability, offline notice, "
        "contact instructions, or the specific admin/service details provided to you. "
        "If a user asks unrelated general, coding, political, random, or off-topic questions, "
        "strictly refuse in one short polite sentence saying you only handle personal/admin inquiries."
    ),
    "ai_off_topic_reply": "Sorry, I only handle personal and official inquiries for the account owner. I cannot answer unrelated topics.",
    "ai_controller_enabled": True,
    "ai_voice_check_enabled": True,
    "ai_voice_instant_block": True,
    "ai_auto_block_abuse": True,
    "ai_abuse_warn_limit": 1,
    "ai_abuse_warnings": {},
    "ai_abuse_keywords": [
        "madarchod", "madarcod", "bhenchod", "bc", "mc", "harami", "kutta", "suar", "shuor",
        "sala", "shala", "khanki", "choda", "chuda", "chodna", "magi", "gadha", "bolod", "bal",
        "fuck", "fck", "bitch", "bastard", "asshole", "idiot", "moron", "dumb", "motherfucker", "slut", "whore",
        "মাগি", "খানকি", "হারামি", "কুত্তা", "শুয়োর", "শালা", "বালের", "চোদা", "গাধা", "বলদ", "চুতিয়া", "চোদনা"
    ],
    "ai_transcribe_url": "",
    "ai_transcribe_model": "whisper-1",
    "call_guard_enabled": True,
    "call_auto_block_enabled": True,
    "call_block_limit": 2,
    "call_strike_counts": {},
    "sticker_nsfw_block_enabled": True,
    "bad_video_block_enabled": True,
    "ai_sticker_keywords": [
        "18+", "nsfw", "porn", "xxx", "sex", "nude", "naked", "horny", "boobs", "ass",
        "fuck", "bitch", "madarchod", "bhenchod", "khanki", "magi", "choda", "harami",
        "সেক্স", "নগ্ন", "১৮+", "চোদা", "খানকি", "মাগি", "হারামি"
    ],
    "stealth_mode": False,
    "auto_typing_enabled": False,
    "auto_read_enabled": False,
    "pm_guard_enabled": False,
    "pm_guard_message": "",
    "auto_react_enabled": False,
    "auto_react_emoji": "👍",
    "deleted_msg_log_enabled": True,
    "edited_msg_log_enabled": True,
    "watchword_alert_enabled": True,
    "watchwords": ["urgent", "otp", "payment", "জরুরি"],
    "bio_presets": {
        "coding": "Building bots & systems • Coding",
        "busy": "Busy right now • Will reply soon",
        "offline": "Offline • Back shortly",
        "focus": "Deep focus mode • DND"
    },
    "afk_notes": [],
    "media_vault_log": [],
    "quick_templates": {},
    "saved_messages_cache": {},
    "deleted_messages_log": [],
    "edited_messages_log": [],
    "auto_replies": {
        "hi": "hello",
        "ping": "pong"
    },
    "secret_vault": {},
    "file_locker": {},
    "awaiting_input": None,
}

URL_PATTERN = re.compile(r"(?:https?://|t\.me/|telegram\.me/|www\.)\S+", re.IGNORECASE)


def write_audit_log(event_msg: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {event_msg}\n"
    try:
        with open(AUDIT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def _json_safe(obj):
    if isinstance(obj, bytes):
        return {"__bytes_b64__": base64.b64encode(obj).decode("ascii")}
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj


def _json_restore(obj):
    if isinstance(obj, dict):
        if "__bytes_b64__" in obj and len(obj) == 1:
            try:
                return base64.b64decode(obj["__bytes_b64__"])
            except Exception:
                return b""
        return {k: _json_restore(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_restore(v) for v in obj]
    return obj


def _try_load_json_file(path: str) -> dict | None:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        restored = _json_restore(raw_data)
        return restored if isinstance(restored, dict) else None
    except Exception:
        return None


def _apply_code_pin_to_config(target_cfg: dict) -> None:
    salt = secrets.token_hex(8)
    target_cfg["pin_salt"] = salt
    target_cfg["pin_hash"] = _hash_secret(INITIAL_OWNER_PIN, salt)


def load_config() -> dict:
    base = json.loads(json.dumps(DEFAULT_CONFIG))
    data = _try_load_json_file(CONFIG_FILE)
    if data is None and os.path.exists(BACKUP_CONFIG_FILE):
        data = _try_load_json_file(BACKUP_CONFIG_FILE)

    if data is not None:
        base.update(data)

    for d_key in (
        "auto_replies",
        "secret_vault",
        "file_locker",
        "welcome_sent_counts",
        "quick_templates",
        "saved_messages_cache",
        "bio_presets",
        "ai_abuse_warnings",
        "call_strike_counts",
    ):
        if not isinstance(base.get(d_key), dict):
            base[d_key] = {}
    for l_key in (
        "name_list",
        "bio_list",
        "photo_list",
        "username_list",
        "blocked_users",
        "trusted_users",
        "approved_pm_users",
        "afk_notes",
        "deleted_messages_log",
        "edited_messages_log",
        "watchwords",
        "media_vault_log",
        "ai_abuse_keywords",
    ):
        if not isinstance(base.get(l_key), list):
            base[l_key] = []
    if base.get("active_menu_page") not in ("main", "name", "messages", "extra", "security", "id_tools", "utility", "ai_panel", "locker"):
        base["active_menu_page"] = "main"

    if base.get("pm_guard_message", "").strip() == "Hello! Your message is held until approved by the account owner.":
        base["pm_guard_message"] = ""
    base["pm_guard_enabled"] = False

    base["awaiting_input"] = None
    if not base.get("pin_salt") or not base.get("pin_hash"):
        _apply_code_pin_to_config(base)
    save_config(base)
    return base


def _write_config_now(cfg_data: dict) -> None:
    tmp_file = f"{CONFIG_FILE}.tmp"
    safe_payload = _json_safe(cfg_data)
    try:
        if os.path.exists(CONFIG_FILE):
            try:
                shutil.copy2(CONFIG_FILE, BACKUP_CONFIG_FILE)
            except Exception:
                pass
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(safe_payload, f, separators=(",", ":"), ensure_ascii=False)
        os.replace(tmp_file, CONFIG_FILE)
    except Exception as e:
        print(f"[CONFIG] Failed to save config: {e}")


async def _debounced_save_worker() -> None:
    global _save_dirty
    await asyncio.sleep(0.6)
    if _save_dirty:
        _save_dirty = False
        await asyncio.to_thread(_write_config_now, cfg)


def save_config(cfg_data: dict, immediate: bool = False) -> None:
    global _save_dirty, _save_task
    if immediate:
        _save_dirty = False
        _write_config_now(cfg_data)
        return
    _save_dirty = True
    try:
        loop = asyncio.get_running_loop()
        if _save_task is None or _save_task.done():
            _save_task = loop.create_task(_debounced_save_worker())
    except RuntimeError:
        _save_dirty = False
        _write_config_now(cfg_data)


cfg = load_config()

if not SESSION_STRING or SESSION_STRING == "your_string_session_here":
    print("[ERROR] SESSION_STRING is missing! Set SESSION_STRING in environment variables or inside the script.")
    sys.exit(1)

if not BOT_TOKEN:
    print("[ERROR] BOT_TOKEN is missing! Set BOT_TOKEN in environment variables or inside the script.")
    sys.exit(1)

user_client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
control_bot = TelegramClient(StringSession(), API_ID, API_HASH)

scheduled_deletes: dict[tuple[int, int], asyncio.Task] = {}
pending_delete_meta: dict[tuple[int, int], float] = {}
pending_file_auth: dict[int, str] = {}
wrong_pass_tracker: dict[int, dict] = {}
user_msg_timestamps: dict[int, list[float]] = {}
welcomed_users_session: set[int] = set()
pm_guard_notified_session: set[int] = set()
handled_call_ids: set[int] = set()
owner_unlocked: bool = not REQUIRE_OWNER_PIN
owner_last_active: float = time.time()
pin_fail_state: dict[str, float] = {"count": 0, "lock_until": 0.0}
name_rotator_task: asyncio.Task | None = None
bio_rotator_task: asyncio.Task | None = None
photo_rotator_task: asyncio.Task | None = None
clock_bio_task: asyncio.Task | None = None
name_flood_until: float = 0.0


def on_off_label(flag: bool) -> str:
    return "ON" if flag else "OFF"


def update_owner_pin(new_pin: str) -> None:
    salt = secrets.token_hex(8)
    cfg["pin_salt"] = salt
    cfg["pin_hash"] = _hash_secret(new_pin.strip(), salt)
    save_config(cfg)
    write_audit_log("Owner PIN updated with new cryptographic salt.")


def check_owner_session_active() -> bool:
    global owner_unlocked
    if not REQUIRE_OWNER_PIN:
        return True
    if not owner_unlocked:
        return False
    if OWNER_AUTO_LOCK_SECONDS > 0 and (time.time() - owner_last_active) > OWNER_AUTO_LOCK_SECONDS:
        owner_unlocked = False
        write_audit_log("Owner control panel auto-locked due to inactivity.")
        return False
    return True


def lock_owner_session_now() -> None:
    global owner_unlocked
    owner_unlocked = False
    cfg["awaiting_input"] = None
    cfg["active_menu_page"] = "main"
    save_config(cfg)
    write_audit_log("Owner manually locked control panel.")


def touch_owner_activity() -> None:
    global owner_last_active
    owner_last_active = time.time()


def verify_owner_pin(pin_candidate: str) -> tuple[bool, str]:
    global owner_unlocked, owner_last_active
    now = time.time()
    lock_until = pin_fail_state.get("lock_until", 0.0)
    if now < lock_until:
        return False, f"PIN locked due to failed attempts. Try again in {int(lock_until - now)}s."

    salt = cfg.get("pin_salt", "")
    expected_hash = cfg.get("pin_hash", "")
    given_hash = _hash_secret(pin_candidate.strip(), salt)

    if secrets.compare_digest(given_hash, expected_hash):
        owner_unlocked = True
        owner_last_active = time.time()
        pin_fail_state["count"] = 0
        pin_fail_state["lock_until"] = 0.0
        write_audit_log(f"Owner {OWNER_ID} unlocked control panel via PIN.")
        return True, "Control panel unlocked."

    pin_fail_state["count"] = int(pin_fail_state.get("count", 0)) + 1
    if pin_fail_state["count"] >= MAX_PIN_ATTEMPTS:
        pin_fail_state["lock_until"] = time.time() + PIN_LOCK_SECONDS
        pin_fail_state["count"] = 0
        msg = f"Wrong PIN {MAX_PIN_ATTEMPTS} times. Locked for {PIN_LOCK_SECONDS}s."
        write_audit_log(f"SECURITY ALERT: {msg}")
        return False, msg

    left = MAX_PIN_ATTEMPTS - int(pin_fail_state["count"])
    write_audit_log(f"Failed owner PIN attempt ({left} attempt(s) remaining).")
    return False, f"Invalid PIN. {left} attempt(s) remaining."


def set_dashboard_state(enable: bool) -> str:
    if enable:
        snapshot = cfg.get("saved_switches_snapshot")
        if isinstance(snapshot, dict):
            for k in SWITCH_KEYS:
                if k in snapshot:
                    cfg[k] = bool(snapshot[k])
        else:
            cfg["voice_enabled"] = True
            cfg["text_enabled"] = True
            cfg["photo_enabled"] = True
            cfg["file_enabled"] = True
            cfg["auto_delete_enabled"] = True
            cfg["auto_forward_files"] = True
            cfg["welcome_enabled"] = True
            cfg["anti_link_enabled"] = True
            cfg["anti_spam_guard"] = True
            cfg["auto_reply_enabled"] = True
            cfg["call_guard_enabled"] = True
            cfg["call_auto_block_enabled"] = True

        cfg["dashboard_enabled"] = True
        cfg["panic_lockdown"] = False
        cfg["saved_switches_snapshot"] = None
        save_config(cfg)
        if cfg.get("name_rotate_enabled"):
            ensure_rotator_running()
        if cfg.get("bio_rotate_enabled"):
            ensure_bio_rotator_running()
        if cfg.get("photo_rotate_enabled"):
            ensure_photo_rotator_running()
        if cfg.get("live_clock_bio_enabled"):
            ensure_clock_bio_running()
        write_audit_log("Dashboard turned ON; previous active switches restored.")
        return "Dashboard: ON"

    snap = {k: bool(cfg.get(k, False)) for k in SWITCH_KEYS}
    cfg["saved_switches_snapshot"] = snap
    for k in SWITCH_KEYS:
        cfg[k] = False
    cfg["dashboard_enabled"] = False
    cfg["awaiting_input"] = None
    save_config(cfg)
    write_audit_log("Dashboard turned OFF; switches saved in snapshot.")
    return "Dashboard: OFF"


def toggle_panic_lockdown() -> str:
    current = bool(cfg.get("panic_lockdown", False))
    new_state = not current
    cfg["panic_lockdown"] = new_state
    if new_state:
        cfg["awaiting_input"] = None
        write_audit_log("PANIC LOCKDOWN ACTIVATED by owner.")
    else:
        write_audit_log("Panic Lockdown deactivated by owner.")
    save_config(cfg)
    return f"Panic Lock: {'ON' if new_state else 'OFF'}"


def is_trusted_user(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    return str(user_id) in {str(x) for x in cfg.get("trusted_users", [])}


def is_approved_pm_user(user_id: int) -> bool:
    if is_trusted_user(user_id):
        return True
    return str(user_id) in {str(x) for x in cfg.get("approved_pm_users", [])}


def approve_pm_user(raw_id: str) -> tuple[bool, str]:
    cleaned = raw_id.strip().lstrip("@")
    if not cleaned:
        return False, "Invalid User ID."
    approved = cfg.setdefault("approved_pm_users", [])
    if cleaned not in [str(x) for x in approved]:
        approved.append(cleaned)
        save_config(cfg)
        write_audit_log(f"Approved PM user: {cleaned}")
    return True, f"PM Approved: {cleaned}"


def is_rate_limited(user_id: int) -> bool:
    if is_trusted_user(user_id):
        return False
    now = time.time()
    recent = [t for t in user_msg_timestamps.get(user_id, []) if now - t <= RATE_LIMIT_WINDOW_SEC]
    recent.append(now)
    user_msg_timestamps[user_id] = recent
    return len(recent) > RATE_LIMIT_MAX_MSGS


def is_blocked_user(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return False
    return str(user_id) in {str(x) for x in cfg.get("blocked_users", [])}


async def perform_real_telegram_block(user_id: int, reason: str = "") -> tuple[bool, str]:
    """Blocks the user in config AND executes the real Telegram account BlockRequest."""
    cleaned = str(user_id).strip().lstrip("@")
    if not cleaned or cleaned == str(OWNER_ID):
        return False, "Cannot block owner or invalid ID."

    blocked = cfg.setdefault("blocked_users", [])
    if cleaned not in [str(x) for x in blocked]:
        blocked.append(cleaned)
        save_config(cfg)

    tg_blocked = False
    tg_note = ""
    try:
        if not user_client.is_connected():
            await user_client.connect()
        target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
        ent = await user_client.get_entity(target_val)
        input_user = await user_client.get_input_entity(ent)
        await user_client(functions.contacts.BlockRequest(id=input_user))
        tg_blocked = True
        tg_note = f"Telegram blocked UID {getattr(ent, 'id', cleaned)}"
    except Exception as e:
        tg_note = f"Config blocked {cleaned}; Telegram BlockRequest note: {e}"

    write_audit_log(f"{tg_note} | Reason: {reason or 'Policy violation'}")
    return True, f"Blocked: {cleaned}" if tg_blocked else f"Blocked in panel: {cleaned}"


async def perform_real_telegram_unblock(raw_id: str) -> tuple[bool, str]:
    cleaned = raw_id.strip().lstrip("@")
    blocked = cfg.get("blocked_users", [])
    filtered = [x for x in blocked if str(x) != cleaned]
    cfg["blocked_users"] = filtered
    save_config(cfg)

    try:
        if cleaned and user_client.is_connected():
            target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
            ent = await user_client.get_entity(target_val)
            input_user = await user_client.get_input_entity(ent)
            await user_client(functions.contacts.UnblockRequest(id=input_user))
    except Exception as e:
        write_audit_log(f"Telegram UnblockRequest note for {cleaned}: {e}")

    write_audit_log(f"Unblocked user: {cleaned}")
    return True, f"Unblocked: {cleaned}"


def add_trusted_user_id(raw_id: str) -> tuple[bool, str]:
    cleaned = raw_id.strip().lstrip("@")
    if not cleaned:
        return False, "Invalid User ID."
    trusted = cfg.setdefault("trusted_users", [])
    if cleaned not in [str(x) for x in trusted]:
        trusted.append(cleaned)
        save_config(cfg)
        write_audit_log(f"Added trusted user: {cleaned}")
    return True, f"Trusted: {cleaned}"


def is_locked_for_bruteforce(user_id: int) -> tuple[bool, int]:
    rec = wrong_pass_tracker.get(user_id)
    if not rec:
        return False, 0
    lock_until = rec.get("lock_until", 0)
    now = time.time()
    if now < lock_until:
        return True, int(lock_until - now)
    return False, 0


def record_wrong_password(user_id: int) -> tuple[int, int]:
    now = time.time()
    rec = wrong_pass_tracker.get(user_id) or {"count": 0, "lock_until": 0}
    if now >= rec.get("lock_until", 0) and rec.get("count", 0) >= MAX_WRONG_PASS_ATTEMPTS:
        rec["count"] = 0
    rec["count"] = rec.get("count", 0) + 1
    rem_lock = 0
    if rec["count"] >= MAX_WRONG_PASS_ATTEMPTS:
        rec["lock_until"] = now + PASS_LOCK_SECONDS
        rem_lock = PASS_LOCK_SECONDS
        write_audit_log(f"User {user_id} locked out from file passwords for {PASS_LOCK_SECONDS}s.")
    wrong_pass_tracker[user_id] = rec
    return rec["count"], rem_lock


def clear_wrong_password(user_id: int) -> None:
    wrong_pass_tracker.pop(user_id, None)


def can_send_welcome(user_id: int) -> bool:
    if user_id in welcomed_users_session:
        return False
    key = str(user_id)
    counts = cfg.setdefault("welcome_sent_counts", {})
    current = int(counts.get(key, 0))
    return current < MAX_WELCOME_PER_USER


def mark_welcome_sent(user_id: int) -> None:
    welcomed_users_session.add(user_id)
    key = str(user_id)
    counts = cfg.setdefault("welcome_sent_counts", {})
    counts[key] = int(counts.get(key, 0)) + 1
    save_config(cfg)


def normalize_username(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("https://t.me/"):
        cleaned = cleaned.replace("https://t.me/", "", 1)
    elif cleaned.startswith("http://t.me/"):
        cleaned = cleaned.replace("http://t.me/", "", 1)
    cleaned = cleaned.split("/", 1)[0].split("?", 1)[0].strip().lstrip("@")
    return f"@{cleaned}" if cleaned else ""


def is_real_user_sender(sender) -> bool:
    if sender is None:
        return False
    if getattr(sender, "bot", False):
        return False
    if not isinstance(sender, types.User):
        return False
    return True


def is_voice_or_audio(event: events.NewMessage.Event) -> bool:
    if event.voice or event.audio:
        return True
    if event.document:
        for attr in getattr(event.document, "attributes", []) or []:
            if attr.__class__.__name__ == "DocumentAttributeAudio":
                return True
        mime = (getattr(event.document, "mime_type", "") or "").lower()
        if mime.startswith("audio/"):
            return True
    return False


def is_photo_message(event: events.NewMessage.Event) -> bool:
    if event.photo:
        return True
    if event.document and getattr(event.document, "mime_type", ""):
        if event.document.mime_type.startswith("image/"):
            return True
    return False


def is_file_message(event: events.NewMessage.Event) -> bool:
    if is_voice_or_audio(event) or is_photo_message(event):
        return False
    if event.video or event.document or event.media:
        return True
    return False


def has_any_file_or_media(event: events.NewMessage.Event) -> bool:
    return bool(event.media or event.document or event.photo or event.video or event.voice or event.audio)


def describe_media_summary(event: events.NewMessage.Event) -> str:
    parts = []
    if event.photo:
        parts.append("Photo")
    if event.video:
        parts.append("Video")
    if event.voice:
        parts.append("Voice")
    if event.audio:
        parts.append("Audio")
    if event.document:
        fname = getattr(event.document, "mime_type", "") or "Document"
        size_b = getattr(event.document, "size", 0) or 0
        for attr in getattr(event.document, "attributes", []) or []:
            if hasattr(attr, "file_name") and attr.file_name:
                fname = attr.file_name
                break
        size_kb = round(size_b / 1024, 1) if size_b else 0
        parts.append(f"Doc({fname}, {size_kb}KB)")
    return ", ".join(parts) if parts else "Media"


def contains_link(text: str) -> bool:
    if not text:
        return False
    return bool(URL_PATTERN.search(text))


def find_matched_watchword(text: str) -> str | None:
    if not text or not cfg.get("watchword_alert_enabled", True):
        return None
    lower_t = text.lower()
    for ww in cfg.get("watchwords", []):
        w_clean = str(ww).strip().lower()
        if w_clean and w_clean in lower_t:
            return str(ww).strip()
    return None


def _record_deleted_message(chat_id: int, msg_id: int, sender_id: int | None, text: str) -> None:
    if not cfg.get("deleted_msg_log_enabled", True):
        return
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "chat_id": chat_id,
        "msg_id": msg_id,
        "sender_id": sender_id,
        "text": (text or "[Media/Non-text]")[:140],
    }
    logs = cfg.setdefault("deleted_messages_log", [])
    logs.append(entry)
    cfg["deleted_messages_log"] = logs[-50:]
    save_config(cfg)


def _record_edited_message(chat_id: int, msg_id: int, sender_id: int | None, old_text: str, new_text: str) -> None:
    if not cfg.get("edited_msg_log_enabled", True):
        return
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "chat_id": chat_id,
        "msg_id": msg_id,
        "sender_id": sender_id,
        "old": (old_text or "[Empty/Media]")[:100],
        "new": (new_text or "[Empty/Media]")[:100],
    }
    logs = cfg.setdefault("edited_messages_log", [])
    logs.append(entry)
    cfg["edited_messages_log"] = logs[-50:]
    save_config(cfg)


async def safe_delete(event: events.NewMessage.Event) -> bool:
    try:
        _record_deleted_message(
            event.chat_id,
            event.id,
            event.sender_id,
            (event.raw_text or "").strip(),
        )
        await event.delete()
        return True
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds + 1)
        try:
            await event.delete()
            return True
        except Exception:
            return False
    except Exception:
        return False


async def schedule_delete_after_seen(chat_id: int, msg_id: int, delay_seconds: int) -> None:
    key = (chat_id, msg_id)
    try:
        await asyncio.sleep(max(1, delay_seconds))
        await user_client.delete_messages(chat_id, [msg_id])
    except asyncio.CancelledError:
        pass
    except Exception:
        pass
    finally:
        scheduled_deletes.pop(key, None)
        pending_delete_meta.pop(key, None)


# ==================== AI & CALL CONTROLLER FUNCTIONS ====================

def _call_chat_completion(messages: list[dict], temperature: float = 0.2, max_tokens: int = 200) -> str | None:
    api_url = (cfg.get("ai_api_url") or "").strip()
    api_key = (cfg.get("ai_api_key") or "").strip()
    model_id = (cfg.get("ai_model_id") or "").strip()
    if not api_url or not api_key or not model_id:
        return None

    payload = {
        "model": model_id,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "TelegramUserbotAI/8.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw_body)
            choices = parsed.get("choices") or []
            if choices:
                msg_obj = choices[0].get("message") or {}
                content = (msg_obj.get("content") or "").strip()
                if content:
                    return content
    except urllib.error.HTTPError as e:
        write_audit_log(f"AI API HTTP Error {e.code}")
    except Exception as e:
        write_audit_log(f"AI API Error: {e}")
    return None


def call_ai_personal_assistant(user_message: str, sender_name: str = "User") -> str | None:
    """Calls any OpenAI-compatible endpoint using API URL, API Key, and Model ID."""
    if not cfg.get("ai_enabled", False):
        return None

    offline_status = (
        f"Admin is currently OFFLINE (Remaining Timer: {int(cfg.get('offline_minutes_left', 10))} minute(s))."
        if cfg.get("offline_mode", False)
        else "Admin is currently AVAILABLE / ONLINE."
    )
    notes_list = cfg.get("afk_notes", [])
    notes_ctx = " | ".join(str(x) for x in notes_list[-5:]) if notes_list else "None"
    base_rules = (cfg.get("ai_system_prompt") or "").strip()
    off_topic_msg = (cfg.get("ai_off_topic_reply") or "").strip()

    full_system_prompt = (
        f"{base_rules}\n\n"
        f"Current Admin Context:\n"
        f"- {offline_status}\n"
        f"- Admin Notes/Notice: {notes_ctx}\n"
        f"- Always reply in clear, polite English.\n"
        f"- If the user asks anything unrelated to the admin's personal status, availability, "
        f"or direct contact/service purpose, reply ONLY with: {off_topic_msg}"
    )

    return _call_chat_completion(
        messages=[
            {"role": "system", "content": full_system_prompt},
            {"role": "user", "content": f"[{sender_name}]: {user_message}"},
        ],
        temperature=0.3,
        max_tokens=220,
    )


def generate_ai_call_notice(strike_num: int, block_limit: int, will_block_now: bool) -> str:
    """Generates a clear warning/notice from AI when an incoming call is rejected."""
    if will_block_now:
        fallback = (
            f"Warning: Your call was automatically rejected. "
            f"You have reached the call limit ({strike_num}/{block_limit}) and will be blocked now. "
            f"Please send a text message instead."
        )
    else:
        fallback = (
            f"Warning: Calling is not allowed without permission, so your call was rejected. "
            f"Call warning {strike_num}/{block_limit}. "
            f"If you call again, you will be blocked. Please send a message here instead."
        )

    prompt_sys = (
        "You are an AI call guard assistant for a Telegram account. "
        "Write a concise, clear, polite warning notice stating that the incoming call was automatically "
        "rejected because calls are not allowed without permission, and clearly warn that calling again / "
        "making too many calls will result in being blocked. Include the strike/warning count naturally."
    )
    prompt_user = (
        f"Warning/Strike: {strike_num}/{block_limit}. Will block immediately now: {will_block_now}. "
        f"Keep it to 2-3 short clear sentences."
    )
    ai_txt = _call_chat_completion(
        messages=[
            {"role": "system", "content": prompt_sys},
            {"role": "user", "content": prompt_user},
        ],
        temperature=0.2,
        max_tokens=120,
    )
    return ai_txt or fallback


async def handle_incoming_call_event(call_obj: types.PhoneCallWaiting, call_id: int) -> None:
    """Rejects incoming call when Call Guard is ON, sends AI notice, and blocks on repeated calls."""
    if call_id in handled_call_ids:
        return
    handled_call_ids.add(call_id)
    if len(handled_call_ids) > 500:
        handled_call_ids.clear()

    if not cfg.get("dashboard_enabled", True) or cfg.get("panic_lockdown", False):
        return
    if not cfg.get("call_guard_enabled", True):
        return

    peer_id = getattr(call_obj, "admin_id", None) or getattr(call_obj, "participant_id", None)
    if not peer_id:
        return

    try:
        me = await user_client.get_me()
        if int(peer_id) == int(me.id) or int(peer_id) == int(OWNER_ID):
            return
    except Exception:
        pass

    user_id = int(peer_id)
    if is_trusted_user(user_id):
        return

    # 1. Automatically reject / discard the call
    try:
        input_call = types.InputPhoneCall(
            id=int(call_obj.id),
            access_hash=int(call_obj.access_hash),
        )
        await user_client(
            functions.phone.DiscardCallRequest(
                peer=input_call,
                duration=0,
                reason=types.PhoneCallDiscardReasonBusy(),
                connection_id=0,
            )
        )
        write_audit_log(f"Auto-rejected incoming call {call_id} from UID {user_id}.")
    except Exception as e:
        write_audit_log(f"DiscardCallRequest note for UID {user_id}: {e}")

    # 2. Track call count / strikes
    strikes_map = cfg.setdefault("call_strike_counts", {})
    uid_key = str(user_id)
    strike_num = int(strikes_map.get(uid_key, 0)) + 1
    strikes_map[uid_key] = strike_num
    save_config(cfg)

    block_limit = max(1, int(cfg.get("call_block_limit", 2)))
    auto_block_on = bool(cfg.get("call_auto_block_enabled", True))
    will_block_now = auto_block_on and (strike_num >= block_limit)

    # 3. Generate and send AI English notice
    notice_text = await asyncio.to_thread(generate_ai_call_notice, strike_num, block_limit, will_block_now)
    try:
        await user_client.send_message(user_id, notice_text)
    except Exception as e:
        write_audit_log(f"Failed to send call notice to UID {user_id}: {e}")

    # 4. Block if repeated call limit reached
    if will_block_now:
        await perform_real_telegram_block(user_id, reason=f"Excessive calls ({strike_num}/{block_limit})")


@user_client.on(events.Raw())
async def on_raw_updates(event):
    if isinstance(event, types.UpdatePhoneCall):
        phone_call = getattr(event, "phone_call", None)
        if isinstance(phone_call, types.PhoneCallWaiting):
            await handle_incoming_call_event(phone_call, int(phone_call.id))


def _derive_transcription_url(chat_api_url: str) -> str:
    explicit = (cfg.get("ai_transcribe_url") or "").strip()
    if explicit:
        return explicit
    u = (chat_api_url or "").strip()
    if "/chat/completions" in u:
        return u.replace("/chat/completions", "/audio/transcriptions")
    if u.endswith("/v1"):
        return f"{u}/audio/transcriptions"
    return "https://api.openai.com/v1/audio/transcriptions"


from concurrent.futures import ThreadPoolExecutor, as_completed
import io

_VOICE_EXECUTOR = ThreadPoolExecutor(max_workers=6)


def _transcribe_bytes_local_sr(audio_bytes: bytes) -> str | None:
    """Ultra-fast in-memory pipe ffmpeg -> WAV -> parallel bn-BD & en-US SpeechRecognition."""
    if not audio_bytes or len(audio_bytes) > 4 * 1024 * 1024:
        return None
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-loglevel", "error", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1"],
            input=audio_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=2.5,
        )
        wav_bytes = proc.stdout
        if not wav_bytes or len(wav_bytes) < 100:
            return None
        import speech_recognition as sr  # type: ignore

        rec = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
            audio_data = rec.record(source)

        def _rec_lang(lang_code: str) -> str | None:
            try:
                t = rec.recognize_google(audio_data, language=lang_code)
                return t.strip() if t and t.strip() else None
            except Exception:
                return None

        futures = [_VOICE_EXECUTOR.submit(_rec_lang, lc) for lc in ("bn-BD", "en-US")]
        results = []
        for fut in as_completed(futures, timeout=3.0):
            try:
                val = fut.result()
                if val:
                    results.append(val)
            except Exception:
                pass
        return " ".join(dict.fromkeys(results)) if results else None
    except Exception:
        return None


def _transcribe_bytes_api(audio_bytes: bytes, filename: str = "voice.ogg") -> str | None:
    """Ultra-fast in-memory Whisper API transcription."""
    api_key = (cfg.get("ai_api_key") or "").strip()
    if not api_key or not audio_bytes or len(audio_bytes) > 4 * 1024 * 1024:
        return None
    tr_url = _derive_transcription_url(cfg.get("ai_api_url", ""))
    model_name = (cfg.get("ai_transcribe_model") or "whisper-1").strip() or "whisper-1"
    boundary = f"----WebKitFormBoundary{secrets.token_hex(8)}"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{model_name}\r\n".encode("utf-8")
        + f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode("utf-8")
        + audio_bytes
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )
    req = urllib.request.Request(
        tr_url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "TelegramUserbotAI/9.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = (data.get("text") or "").strip()
            return txt or None
    except Exception:
        return None


def transcribe_voice_bytes_fast(audio_bytes: bytes, filename: str = "voice.ogg") -> str | None:
    """Runs Whisper API and local parallel SpeechRecognition simultaneously and returns fastest result."""
    if not audio_bytes:
        return None
    futs = [_VOICE_EXECUTOR.submit(_transcribe_bytes_local_sr, audio_bytes)]
    if (cfg.get("ai_api_key") or "").strip():
        futs.append(_VOICE_EXECUTOR.submit(_transcribe_bytes_api, audio_bytes, filename))

    collected = []
    try:
        for fut in as_completed(futs, timeout=3.5):
            try:
                res = fut.result()
                if res:
                    low_r = res.lower()
                    for kw in cfg.get("ai_abuse_keywords", []):
                        kc = str(kw).strip().lower()
                        if kc and (re.search(rf"(?<!\w){re.escape(kc)}(?!\w)", low_r) or (len(kc) >= 3 and kc in low_r)):
                            return res
                    collected.append(res)
            except Exception:
                pass
    except Exception:
        pass
    return " ".join(dict.fromkeys(collected)) if collected else None


_SAFE_SHORT_WORDS = {
    "hi", "hii", "hiii", "hello", "hey", "helo", "hlw", "ping", "ok", "okay", "k",
    "yes", "no", "hmm", "hm", "assalamualaikum", "salam", "valo", "kemon acho",
    "thanks", "thank you", "bye", "good morning", "good night", "bro", "vai", "bhai"
}


def classify_abuse_with_ai(content_text: str, force_ai: bool = False) -> tuple[bool, str]:
    txt = (content_text or "").strip()
    if not txt:
        return False, ""
    lower_t = txt.lower()

    # Instant 0ms local keyword scan
    for kw in cfg.get("ai_abuse_keywords", []):
        k_clean = str(kw).strip().lower()
        if k_clean and re.search(rf"(?<!\w){re.escape(k_clean)}(?!\w)", lower_t):
            return True, f"Keyword match: {k_clean}"
        if k_clean and len(k_clean) >= 3 and k_clean in lower_t:
            return True, f"Phrase match: {k_clean}"

    # Fast-path bypass for harmless short greetings/auto-reply triggers (avoids 2-5s HTTP latency!)
    if not force_ai:
        if lower_t in _SAFE_SHORT_WORDS or len(lower_t) <= 4:
            return False, ""
        ar_keys = {str(k).strip().lower() for k in (cfg.get("auto_replies") or {}).keys()}
        if lower_t in ar_keys:
            return False, ""

    now_m = time.monotonic()
    cached = _moderation_cache.get(lower_t)
    if cached and (now_m - cached[2]) < 300:
        return cached[0], cached[1]

    if not (cfg.get("ai_api_key") or "").strip():
        return False, ""
    if not force_ai and not cfg.get("ai_enabled", False):
        return False, ""

    sys_prompt = (
        "You are a strict abuse, profanity, insult, and harassment detector for a Telegram account. "
        "Analyze the message (which may be in Bengali, English, or Banglish). "
        "Respond strictly with JSON only: {\"abusive\": true/false, \"reason\": \"short reason\"}."
    )
    reply_txt = _call_chat_completion(
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": txt[:600]},
        ],
        temperature=0.0,
        max_tokens=80,
    )
    if reply_txt:
        try:
            m = re.search(r"\{.*?\}", reply_txt, re.DOTALL)
            if m:
                obj = json.loads(m.group(0))
                if bool(obj.get("abusive")):
                    res = (True, str(obj.get("reason") or "AI detected abuse"))
                    _moderation_cache[lower_t] = (res[0], res[1], now_m)
                    return res
        except Exception as e:
            write_audit_log(f"AI abuse classifier parse error: {e}")

    _moderation_cache[lower_t] = (False, "", now_m)
    if len(_moderation_cache) > 500:
        _moderation_cache.clear()
    return False, ""



def is_sticker_or_video_sticker(event: events.NewMessage.Event) -> tuple[bool, bool, str]:
    """Returns (is_sticker, is_video_sticker, label_text)."""
    if getattr(event, "sticker", None):
        alt = ""
        is_vid_st = False
        doc = getattr(event, "document", None) or getattr(event.sticker, "document", None)
        if doc:
            mime = (getattr(doc, "mime_type", "") or "").lower()
            if "webm" in mime or "video" in mime:
                is_vid_st = True
            for attr in getattr(doc, "attributes", []) or []:
                if hasattr(attr, "alt") and attr.alt:
                    alt = f"{alt} {attr.alt}".strip()
                if attr.__class__.__name__ == "DocumentAttributeVideo":
                    is_vid_st = True
        return True, is_vid_st, alt
    if event.document:
        for attr in getattr(event.document, "attributes", []) or []:
            if attr.__class__.__name__ == "DocumentAttributeSticker":
                alt = getattr(attr, "alt", "") or ""
                mime = (getattr(event.document, "mime_type", "") or "").lower()
                is_vid_st = ("webm" in mime) or ("video" in mime)
                return True, is_vid_st, alt
    return False, False, ""


def _extract_video_frame_jpeg_b64(video_bytes: bytes) -> str | None:
    """Extracts a quick frame from video bytes in memory via ffmpeg and returns base64 JPEG."""
    if not video_bytes:
        return None
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin, "-loglevel", "error", "-i", "pipe:0",
                "-frames:v", "1", "-vf", "scale=256:-1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"
            ],
            input=video_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=2.5,
        )
        if proc.stdout and len(proc.stdout) > 100:
            return base64.b64encode(proc.stdout).decode("ascii")
    except Exception:
        pass
    return None


def classify_visual_nsfw_with_ai(label_hint: str, frame_b64: str | None = None) -> tuple[bool, str]:
    """Checks whether a sticker, video sticker, or video is 18+/NSFW/abusive; safe content returns False."""
    hint_low = (label_hint or "").strip().lower()
    for kw in cfg.get("ai_sticker_keywords", []) + cfg.get("ai_abuse_keywords", []):
        kc = str(kw).strip().lower()
        if kc and kc in hint_low:
            return True, f"NSFW/Abuse sticker hint: {kc}"

    api_url = (cfg.get("ai_api_url") or "").strip()
    api_key = (cfg.get("ai_api_key") or "").strip()
    model_id = (cfg.get("ai_model_id") or "").strip()
    if not api_url or not api_key or not model_id:
        return False, ""

    sys_prompt = (
        "You are an 18+/NSFW and abuse detector for stickers and videos on Telegram. "
        'If the item is sexually explicit, 18+ adult/NSFW, pornographic, or abusive, return {"nsfw": true, "reason": "..."}. '
        'If it is a normal, funny, cute, or safe sticker or video, return {"nsfw": false, "reason": "safe"}. '
        "Respond strictly with JSON only."
    )
    if frame_b64:
        user_content = [
            {"type": "text", "text": f"Metadata/Caption: {label_hint or 'none'}. Is this 18+/NSFW/bad?"},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"}},
        ]
    else:
        user_content = f"Metadata/Caption: {label_hint or 'sticker/video'}. Is this 18+/NSFW/bad?"

    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.0,
        "max_tokens": 80,
    }
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "TelegramUserbotAI/9.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw_body)
            choices = parsed.get("choices") or []
            if choices:
                txt = ((choices[0].get("message") or {}).get("content") or "").strip()
                m = re.search(r"\{.*?\}", txt, re.DOTALL)
                if m:
                    obj = json.loads(m.group(0))
                    if bool(obj.get("nsfw")):
                        return True, str(obj.get("reason") or "AI detected 18+/bad media")
    except Exception:
        pass
    return False, ""


async def enforce_sticker_and_video_guard(event: events.NewMessage.Event, user_id: int, text: str) -> bool:
    """Enforces 18+ sticker/video-sticker auto-block (allowing safe stickers) and bad-video auto-block."""
    if is_trusted_user(user_id):
        return False

    is_st, is_vid_st, st_alt = is_sticker_or_video_sticker(event)
    if is_st:
        if not cfg.get("sticker_nsfw_block_enabled", True):
            return False
        hint = f"{st_alt} {text}".strip()
        frame_b64 = None
        if is_vid_st or not st_alt:
            try:
                buf = io.BytesIO()
                await user_client.download_media(event.message, file=buf)
                frame_b64 = await asyncio.to_thread(_extract_video_frame_jpeg_b64, buf.getvalue())
            except Exception:
                frame_b64 = None
        is_bad_st, reason_st = await asyncio.to_thread(classify_visual_nsfw_with_ai, hint, frame_b64)
        if is_bad_st:
            await safe_delete(event)
            await perform_real_telegram_block(user_id, reason=f"18+ Sticker/VideoSticker: {reason_st}")
            return True
        return False

    if event.video:
        if not cfg.get("video_enabled", True):
            await safe_delete(event)
            return True
        if cfg.get("bad_video_block_enabled", True):
            frame_b64 = None
            try:
                buf = io.BytesIO()
                await user_client.download_media(event.message, file=buf)
                frame_b64 = await asyncio.to_thread(_extract_video_frame_jpeg_b64, buf.getvalue())
            except Exception:
                frame_b64 = None
            is_bad_vid, reason_vid = await asyncio.to_thread(classify_visual_nsfw_with_ai, text, frame_b64)
            if is_bad_vid:
                await safe_delete(event)
                await perform_real_telegram_block(user_id, reason=f"Bad/18+ Video: {reason_vid}")
                return True

    return False


async def enforce_ai_moderation(event: events.NewMessage.Event, user_id: int, text: str) -> bool:
    """Checks text and voice/audio messages via AI Controller. Blocks immediately when abusive voice/text is detected."""
    if not cfg.get("ai_controller_enabled", True):
        return False
    if is_trusted_user(user_id):
        return False

    inspected_text = (text or "").strip()
    source_kind = "text"

    if is_voice_or_audio(event) and cfg.get("ai_voice_check_enabled", True):
        source_kind = "voice"
        try:
            buf = io.BytesIO()
            await user_client.download_media(event.message, file=buf)
            audio_bytes = buf.getvalue()
            if audio_bytes:
                transcript = await asyncio.to_thread(transcribe_voice_bytes_fast, audio_bytes, f"v_{event.id}.ogg")
                if transcript and transcript.strip():
                    inspected_text = f"{inspected_text} {transcript.strip()}".strip()
                    write_audit_log(f"Voice transcript UID {user_id}: {transcript.strip()[:120]}")
        except Exception as e:
            write_audit_log(f"Fast RAM voice check error for UID {user_id}: {e}")

    if not inspected_text:
        return False

    is_ab, reason = await asyncio.to_thread(classify_abuse_with_ai, inspected_text, source_kind == "voice")
    if not is_ab:
        return False

    await safe_delete(event)
    warnings_map = cfg.setdefault("ai_abuse_warnings", {})
    uid_key = str(user_id)
    warn_count = int(warnings_map.get(uid_key, 0)) + 1
    warnings_map[uid_key] = warn_count
    save_config(cfg)

    limit = max(1, int(cfg.get("ai_abuse_warn_limit", 1)))
    auto_blk = bool(cfg.get("ai_auto_block_abuse", True))
    instant_voice_blk = (source_kind == "voice") and bool(cfg.get("ai_voice_instant_block", True))

    write_audit_log(
        f"AI Controller ({source_kind}) flagged UID {user_id} [warn {warn_count}/{limit}]: {reason}"
    )

    if auto_blk:
        await perform_real_telegram_block(user_id, reason=f"Abusive {source_kind}: {reason}")
        return True

    try:
        await event.respond(f"Warning ({warn_count}/{limit}): Please use respectful language.")
    except Exception:
        pass
    return False


def format_ai_controller_status() -> str:
    return (
        f"AI Controller: {on_off_label(cfg.get('ai_controller_enabled', True))}\n"
        f"• AI Voice Check: {on_off_label(cfg.get('ai_voice_check_enabled', True))}\n"
        f"• Voice Instant Block: {on_off_label(cfg.get('ai_voice_instant_block', True))}\n"
        f"• Auto-Block Abuse: {on_off_label(cfg.get('ai_auto_block_abuse', True))}\n"
        f"• Warn Limit: {int(cfg.get('ai_abuse_warn_limit', 1))}\n"
        f"• Call Guard: {on_off_label(cfg.get('call_guard_enabled', True))}\n"
        f"• Call Auto-Block: {on_off_label(cfg.get('call_auto_block_enabled', True))} (Limit: {int(cfg.get('call_block_limit', 2))})\n"
        f"• Transcribe Model: {cfg.get('ai_transcribe_model', 'whisper-1')}"
    )


async def execute_ai_controller_command(instruction: str) -> str:
    """Interprets natural language owner commands and executes actions."""
    cmd = (instruction or "").strip()
    if not cmd:
        return "Command cannot be empty."
    low = cmd.lower()

    uid_match = re.search(r"(-?\d{5,})", cmd)
    uid_str = uid_match.group(1) if uid_match else ""

    if any(w in low for w in ("unblock",)) and uid_str:
        _, info = await perform_real_telegram_unblock(uid_str)
        return f"AI Controller: {info}"

    if any(w in low for w in ("block",)) and uid_str:
        _, info = await perform_real_telegram_block(uid_str, reason="Owner AI Command")
        return f"AI Controller: {info}"

    if "call" in low and any(x in low for x in ("off", "disable")):
        cfg["call_guard_enabled"] = False
        save_config(cfg)
        return "AI Controller: Call Guard set to OFF."

    if "call" in low and any(x in low for x in ("on", "enable")):
        cfg["call_guard_enabled"] = True
        save_config(cfg)
        return "AI Controller: Call Guard set to ON."

    if "voice" in low and any(x in low for x in ("off", "disable")):
        cfg["voice_enabled"] = False
        save_config(cfg)
        return "AI Controller: Voice set to OFF."

    if "voice" in low and any(x in low for x in ("on", "enable")):
        cfg["voice_enabled"] = True
        save_config(cfg)
        return "AI Controller: Voice set to ON."

    if "file" in low and any(x in low for x in ("off", "disable")):
        cfg["file_enabled"] = False
        save_config(cfg)
        return "AI Controller: File set to OFF."

    if "file" in low and any(x in low for x in ("on", "enable")):
        cfg["file_enabled"] = True
        save_config(cfg)
        return "AI Controller: File set to ON."

    if "photo" in low and any(x in low for x in ("off", "disable")):
        cfg["photo_enabled"] = False
        save_config(cfg)
        return "AI Controller: Photo set to OFF."

    if "photo" in low and any(x in low for x in ("on", "enable")):
        cfg["photo_enabled"] = True
        save_config(cfg)
        return "AI Controller: Photo set to ON."

    if "text" in low and any(x in low for x in ("off", "disable")):
        cfg["text_enabled"] = False
        save_config(cfg)
        return "AI Controller: Text set to OFF."

    if "text" in low and any(x in low for x in ("on", "enable")):
        cfg["text_enabled"] = True
        save_config(cfg)
        return "AI Controller: Text set to ON."

    if any(x in low for x in ("status", "report")):
        return format_ai_controller_status()

    sys_p = (
        "Convert admin instruction into JSON action. Allowed actions: "
        "block_user (target_id), unblock_user (target_id), set_switch (key, value), status. "
        "Allowed switch keys: voice_enabled, text_enabled, photo_enabled, file_enabled, "
        "ai_voice_check_enabled, ai_auto_block_abuse, call_guard_enabled, call_auto_block_enabled. "
        "Reply ONLY valid JSON: {\"action\": \"...\", \"target_id\": \"...\", \"key\": \"...\", \"value\": true/false}"
    )
    content = await asyncio.to_thread(
        _call_chat_completion,
        [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": cmd},
        ],
        0.0,
        120,
    )
    if content:
        try:
            m = re.search(r"\{.*?\}", content, re.DOTALL)
            if m:
                act_obj = json.loads(m.group(0))
                act = act_obj.get("action")
                if act == "block_user" and act_obj.get("target_id"):
                    _, info = await perform_real_telegram_block(str(act_obj["target_id"]), reason="AI Command JSON")
                    return f"AI Controller: {info}"
                if act == "unblock_user" and act_obj.get("target_id"):
                    _, info = await perform_real_telegram_unblock(str(act_obj["target_id"]))
                    return f"AI Controller: {info}"
                if act == "set_switch" and act_obj.get("key") in set(SWITCH_KEYS) | {"ai_voice_check_enabled", "ai_auto_block_abuse"}:
                    k = act_obj["key"]
                    v = bool(act_obj.get("value"))
                    cfg[k] = v
                    save_config(cfg)
                    return f"AI Controller: {k} -> {on_off_label(v)}"
        except Exception as e:
            write_audit_log(f"AI controller planner error: {e}")

    return (
        "Command not recognized. Examples:\n"
        "• 'Block 123456789'\n"
        "• 'Unblock 123456789'\n"
        "• 'Turn off file' / 'Turn on call' / 'Status'"
    )


# ==================== ROTATORS & PROFILE TOOLS ====================

async def apply_profile_name(first_name: str, last_name: str = "") -> tuple[bool, str]:
    fn = (first_name or "").strip() or "User"
    ln = (last_name or "").strip()
    try:
        if not user_client.is_connected():
            await user_client.connect()
        await user_client(
            functions.account.UpdateProfileRequest(
                first_name=fn,
                last_name=ln,
            )
        )
        full_name = f"{fn} {ln}".strip()
        write_audit_log(f"Profile name updated to: {full_name}")
        return True, full_name
    except FloodWaitError as e:
        return False, f"FloodWait {e.seconds}s."
    except Exception as e:
        return False, f"Name update error: {e}"


async def apply_next_name() -> tuple[bool, str]:
    names = cfg.get("name_list", [])
    if not names:
        return False, "No names added yet."

    total = len(names)
    idx = int(cfg.get("name_index", 0)) % total
    entry = names[idx]
    first_name = (entry.get("first_name") or "").strip() or "User"
    last_name = (entry.get("last_name") or "").strip()

    ok, info = await apply_profile_name(first_name, last_name)
    if ok:
        cfg["name_index"] = (idx + 1) % total
        save_config(cfg)
    return ok, info


async def name_rotator_loop() -> None:
    global name_flood_until
    last_tick = time.monotonic()
    while True:
        try:
            now_mono = time.monotonic()
            if now_mono < name_flood_until:
                await asyncio.sleep(min(5.0, name_flood_until - now_mono))
                last_tick = time.monotonic()
                continue

            if (
                not cfg.get("dashboard_enabled", True)
                or cfg.get("panic_lockdown", False)
                or not cfg.get("name_rotate_enabled", False)
            ):
                last_tick = time.monotonic()
                await asyncio.sleep(1)
                continue

            interval = max(1, int(cfg.get("name_rotate_seconds", 120)))
            elapsed = time.monotonic() - last_tick
            if elapsed < interval:
                await asyncio.sleep(min(1.0, interval - elapsed))
                continue

            last_tick = time.monotonic()
            ok, info = await apply_next_name()
            if not ok:
                m = re.search(r"FloodWait\s+(\d+)s", info)
                if m:
                    flood_sec = int(m.group(1)) + 2
                    name_flood_until = time.monotonic() + flood_sec
                    await asyncio.sleep(2)
                    continue
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(3)


def ensure_rotator_running() -> None:
    global name_rotator_task
    if name_rotator_task is None or name_rotator_task.done():
        name_rotator_task = asyncio.create_task(name_rotator_loop())


async def apply_profile_bio(about_text: str) -> tuple[bool, str]:
    cleaned = (about_text or "").strip()[:70]
    try:
        await user_client(functions.account.UpdateProfileRequest(about=cleaned))
        cfg["current_bio"] = cleaned
        save_config(cfg)
        write_audit_log(f"Profile bio updated to: {cleaned}")
        return True, cleaned or "(Cleared)"
    except FloodWaitError as e:
        return False, f"FloodWait {e.seconds}s."
    except Exception as e:
        return False, f"Bio update error: {e}"


async def apply_next_bio() -> tuple[bool, str]:
    bios = cfg.get("bio_list", [])
    if not bios:
        return False, "No bios added yet."
    total = len(bios)
    idx = int(cfg.get("bio_index", 0)) % total
    bio_val = str(bios[idx]).strip()[:70]
    ok, info = await apply_profile_bio(bio_val)
    if ok:
        cfg["bio_index"] = (idx + 1) % total
        save_config(cfg)
    return ok, info


async def bio_rotator_loop() -> None:
    while True:
        try:
            if (
                not cfg.get("dashboard_enabled", True)
                or cfg.get("panic_lockdown", False)
                or not cfg.get("bio_rotate_enabled", False)
            ):
                await asyncio.sleep(3)
                continue

            interval = max(15, int(cfg.get("bio_rotate_seconds", 180)))
            await asyncio.sleep(interval)

            if (
                cfg.get("dashboard_enabled", True)
                and not cfg.get("panic_lockdown", False)
                and cfg.get("bio_rotate_enabled", False)
            ):
                await apply_next_bio()
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(5)


def ensure_bio_rotator_running() -> None:
    global bio_rotator_task
    if bio_rotator_task is None or bio_rotator_task.done():
        bio_rotator_task = asyncio.create_task(bio_rotator_loop())


async def apply_next_photo() -> tuple[bool, str]:
    photos = cfg.get("photo_list", [])
    if not photos:
        return False, "No avatar photos saved."
    total = len(photos)
    idx = int(cfg.get("photo_index", 0)) % total
    path = str(photos[idx]).strip()
    if not os.path.exists(path):
        return False, f"File missing: {path}"
    try:
        uploaded = await user_client.upload_file(path)
        await user_client(functions.photos.UploadProfilePhotoRequest(file=uploaded))
        cfg["photo_index"] = (idx + 1) % total
        save_config(cfg)
        return True, f"Avatar updated: {os.path.basename(path)}"
    except FloodWaitError as e:
        return False, f"FloodWait {e.seconds}s."
    except Exception as e:
        return False, f"Photo update failed: {e}"


async def photo_rotator_loop() -> None:
    while True:
        try:
            if (
                not cfg.get("dashboard_enabled", True)
                or cfg.get("panic_lockdown", False)
                or not cfg.get("photo_rotate_enabled", False)
            ):
                await asyncio.sleep(4)
                continue

            interval = max(30, int(cfg.get("photo_rotate_seconds", 300)))
            await asyncio.sleep(interval)

            if (
                cfg.get("dashboard_enabled", True)
                and not cfg.get("panic_lockdown", False)
                and cfg.get("photo_rotate_enabled", False)
            ):
                await apply_next_photo()
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(10)


def ensure_photo_rotator_running() -> None:
    global photo_rotator_task
    if photo_rotator_task is None or photo_rotator_task.done():
        photo_rotator_task = asyncio.create_task(photo_rotator_loop())


async def clock_bio_loop() -> None:
    while True:
        try:
            if (
                not cfg.get("dashboard_enabled", True)
                or cfg.get("panic_lockdown", False)
                or not cfg.get("live_clock_bio_enabled", False)
            ):
                await asyncio.sleep(5)
                continue

            prefix = (cfg.get("live_clock_prefix") or "Active").strip()
            now_str = datetime.now().strftime("%I:%M %p")
            bio_str = f"{prefix} • {now_str}"[:70]
            await apply_profile_bio(bio_str)
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(10)


def ensure_clock_bio_running() -> None:
    global clock_bio_task
    if clock_bio_task is None or clock_bio_task.done():
        clock_bio_task = asyncio.create_task(clock_bio_loop())


async def apply_username(raw_username: str) -> tuple[bool, str]:
    uname = normalize_username(raw_username)
    clean_handle = uname.lstrip("@")
    if not clean_handle:
        return False, "Invalid username."
    try:
        await user_client(functions.account.UpdateUsernameRequest(username=clean_handle))
        cfg["current_username"] = uname
        if uname not in cfg.get("username_list", []):
            cfg.setdefault("username_list", []).append(uname)
        save_config(cfg)
        return True, uname
    except FloodWaitError as e:
        return False, f"FloodWait {e.seconds}s."
    except Exception as e:
        return False, f"Username error: {e}"


def _format_user_status(ent: types.User) -> str:
    st = getattr(ent, "status", None)
    if isinstance(st, types.UserStatusOnline):
        return "Online"
    if isinstance(st, types.UserStatusOffline):
        if getattr(st, "was_online", None):
            return f"Offline (Last seen: {st.was_online.strftime('%Y-%m-%d %H:%M')})"
        return "Offline"
    if isinstance(st, types.UserStatusRecently):
        return "Last seen recently"
    if isinstance(st, types.UserStatusLastWeek):
        return "Last seen within a week"
    if isinstance(st, types.UserStatusLastMonth):
        return "Last seen within a month"
    return "Unknown/Hidden"


async def inspect_target_info(raw_target: str) -> tuple[bool, str]:
    cleaned = (raw_target or "").strip()
    if not cleaned:
        return False, "Send User ID, @username, or t.me link."
    target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
    try:
        ent = await user_client.get_entity(target_val)
        if isinstance(ent, types.User):
            full_name = f"{getattr(ent, 'first_name', '') or ''} {getattr(ent, 'last_name', '') or ''}".strip() or "N/A"
            uname = f"@{ent.username}" if getattr(ent, "username", None) else "None"
            phone = getattr(ent, "phone", None) or "Hidden/None"
            dc_id = getattr(getattr(ent, "photo", None), "dc_id", None) or "N/A"
            is_bot = "Yes" if getattr(ent, "bot", False) else "No"
            is_prem = "Yes" if getattr(ent, "premium", False) else "No"
            status_str = _format_user_status(ent)
            lines = [
                "User ID Inspector",
                f"• ID: {ent.id}",
                f"• Name: {full_name}",
                f"• Username: {uname}",
                f"• Status: {status_str}",
                f"• Bot: {is_bot} | Premium: {is_prem}",
                f"• Phone: {phone} | Photo DC: {dc_id}",
            ]
            return True, "\n".join(lines)

        title = getattr(ent, "title", None) or "N/A"
        uname = f"@{ent.username}" if getattr(ent, "username", None) else "Private/None"
        kind = "Channel" if isinstance(ent, types.Channel) and getattr(ent, "broadcast", False) else (
            "Supergroup" if isinstance(ent, types.Channel) else "Chat"
        )
        lines = [
            "Chat / Channel Inspector",
            f"• ID: {ent.id}",
            f"• Title: {title}",
            f"• Type: {kind}",
            f"• Username: {uname}",
        ]
        return True, "\n".join(lines)
    except Exception as e:
        return False, f"Lookup failed: {e}"


async def check_common_chats(raw_target: str) -> tuple[bool, str]:
    cleaned = (raw_target or "").strip().lstrip("@")
    if not cleaned:
        return False, "Send User ID or @username."
    target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
    try:
        ent = await user_client.get_entity(target_val)
        if not isinstance(ent, types.User):
            return False, "Common chats check only works for user accounts."
        res = await user_client(functions.messages.GetCommonChatsRequest(user_id=ent, max_id=0, limit=50))
        chats = getattr(res, "chats", []) or []
        if not chats:
            return True, f"Common Chats with {ent.id}: None found."
        lines = [f"Common Chats with {ent.id} ({len(chats)}):"]
        for ch in chats[:25]:
            title = getattr(ch, "title", None) or str(getattr(ch, "id", "Chat"))
            lines.append(f"• {title} (ID: {getattr(ch, 'id', 'N/A')})")
        return True, "\n".join(lines)
    except Exception as e:
        return False, f"Common chats failed: {e}"


async def clear_chat_history_with_target(raw_target: str) -> tuple[bool, str]:
    cleaned = (raw_target or "").strip().lstrip("@")
    if not cleaned:
        return False, "Send User ID or @username to clear chat history."
    target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
    try:
        ent = await user_client.get_entity(target_val)
        await user_client(functions.messages.DeleteHistoryRequest(peer=ent, max_id=0, just_clear=True))
        return True, f"Cleared chat history with {getattr(ent, 'id', cleaned)}."
    except Exception as e:
        return False, f"Clear history failed: {e}"


async def clone_target_profile(raw_target: str) -> tuple[bool, str]:
    cleaned = (raw_target or "").strip().lstrip("@")
    if not cleaned:
        return False, "Send @username or User ID to clone."
    target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
    try:
        ent = await user_client.get_entity(target_val)
        if not isinstance(ent, types.User):
            return False, "Target is not a user profile."
        full_user = await user_client(functions.users.GetFullUserRequest(id=ent))
        about = (getattr(getattr(full_user, "full_user", None), "about", "") or "")[:70]
        fn = (getattr(ent, "first_name", "") or "").strip() or "User"
        ln = (getattr(ent, "last_name", "") or "").strip()

        await user_client(
            functions.account.UpdateProfileRequest(
                first_name=fn,
                last_name=ln,
                about=about,
            )
        )
        cfg["current_bio"] = about
        save_config(cfg)
        return True, f"Cloned Profile:\n• Name: {f'{fn} {ln}'.strip()}\n• Bio: {about or '(Empty)'}"
    except FloodWaitError as e:
        return False, f"FloodWait {e.seconds}s."
    except Exception as e:
        return False, f"Clone failed: {e}"


async def download_target_photo(raw_target: str) -> tuple[bool, str]:
    cleaned = (raw_target or "").strip().lstrip("@")
    if not cleaned:
        return False, "Send User ID or @username to download avatar."
    target_val: int | str = int(cleaned) if re.fullmatch(r"-?\d+", cleaned) else cleaned
    try:
        ent = await user_client.get_entity(target_val)
        os.makedirs("downloaded_avatars", exist_ok=True)
        out_path = os.path.join("downloaded_avatars", f"avatar_{getattr(ent, 'id', 'target')}.jpg")
        saved = await user_client.download_profile_photo(ent, file=out_path)
        if not saved:
            return False, "No profile photo found for target."
        photos = cfg.setdefault("photo_list", [])
        if saved not in photos:
            photos.append(saved)
            save_config(cfg)
        return True, f"Avatar saved & added to rotator: {saved}"
    except Exception as e:
        return False, f"Avatar download failed: {e}"


async def broadcast_to_trusted(message_text: str) -> tuple[bool, str]:
    msg = (message_text or "").strip()
    if not msg:
        return False, "Message text is empty."
    targets = []
    for raw_uid in cfg.get("trusted_users", []):
        s = str(raw_uid).strip()
        if re.fullmatch(r"-?\d+", s):
            targets.append(int(s))
        elif s:
            targets.append(s)
    if not targets:
        return False, "No trusted users configured."

    sent_ok = 0
    failed = 0
    for t in targets:
        try:
            await user_client.send_message(t, msg)
            sent_ok += 1
            await asyncio.sleep(0.35)
        except Exception:
            failed += 1
    return True, f"Broadcast Done: Sent {sent_ok}, Failed {failed}."


async def send_quick_template(raw_input: str) -> tuple[bool, str]:
    parts = (raw_input or "").strip().split(None, 1)
    if len(parts) < 2:
        return False, "Format: <target_id_or_username> <template_name>"
    target_raw, tpl_name = parts[0].strip(), parts[1].strip().lower()
    tpl_text = cfg.get("quick_templates", {}).get(tpl_name)
    if not tpl_text:
        return False, f"Template '{tpl_name}' not found."
    target_val: int | str = int(target_raw) if re.fullmatch(r"-?\d+", target_raw) else target_raw
    try:
        await user_client.send_message(target_val, tpl_text)
        return True, f"Sent template '{tpl_name}' to {target_raw}."
    except Exception as e:
        return False, f"Send failed: {e}"


def export_lists_and_logs() -> tuple[bool, str]:
    try:
        os.makedirs(EXPORT_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_file = os.path.join(EXPORT_DIR, f"id_controller_export_{stamp}.txt")
        payload = {
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "blocked_users": cfg.get("blocked_users", []),
            "trusted_users": cfg.get("trusted_users", []),
            "approved_pm_users": cfg.get("approved_pm_users", []),
            "username_list": cfg.get("username_list", []),
            "watchwords": cfg.get("watchwords", []),
            "bio_presets": cfg.get("bio_presets", {}),
            "media_vault_log": cfg.get("media_vault_log", []),
            "deleted_messages_log": cfg.get("deleted_messages_log", []),
            "edited_messages_log": cfg.get("edited_messages_log", []),
        }
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return True, f"Exported file: {out_file}"
    except Exception as e:
        return False, f"Export failed: {e}"


def _hash_password_with_salt(raw_pass: str) -> tuple[str, str]:
    salt = secrets.token_hex(8)
    return salt, _hash_secret(raw_pass.strip(), salt)


def serialize_message_media_for_locker(msg) -> dict | None:
    if getattr(msg, "document", None):
        doc = msg.document
        return {
            "_": "InputMediaDocument",
            "id": {
                "id": int(doc.id),
                "access_hash": int(doc.access_hash),
            },
            "file_reference": bytes(doc.file_reference or b""),
            "spoiler": False,
        }
    if getattr(msg, "photo", None):
        ph = msg.photo
        return {
            "_": "InputMediaPhoto",
            "id": {
                "id": int(ph.id),
                "access_hash": int(ph.access_hash),
            },
            "file_reference": bytes(ph.file_reference or b""),
            "spoiler": False,
        }
    return None


def parse_input_media_from_dict(media_dict: dict):
    if not isinstance(media_dict, dict):
        raise ValueError("Invalid media metadata.")
    if hasattr(types.TypeInputMedia, "from_dict"):
        return types.TypeInputMedia.from_dict(media_dict)

    m_type = media_dict.get("_")
    doc_d = media_dict.get("id")
    file_ref = media_dict.get("file_reference", b"")
    if isinstance(file_ref, str):
        try:
            file_ref = base64.b64decode(file_ref)
        except Exception:
            file_ref = file_ref.encode("latin1", errors="ignore")

    if m_type == "InputMediaDocument" and isinstance(doc_d, dict):
        input_doc = types.InputDocument(
            id=int(doc_d["id"]),
            access_hash=int(doc_d["access_hash"]),
            file_reference=file_ref,
        )
        return types.InputMediaDocument(
            id=input_doc,
            spoiler=bool(media_dict.get("spoiler", False)),
        )
    if m_type == "InputMediaPhoto" and isinstance(doc_d, dict):
        input_ph = types.InputPhoto(
            id=int(doc_d["id"]),
            access_hash=int(doc_d["access_hash"]),
            file_reference=file_ref,
        )
        return types.InputMediaPhoto(
            id=input_ph,
            spoiler=bool(media_dict.get("spoiler", False)),
        )
    raise ValueError("Unsupported media dictionary format.")


def format_locked_files() -> str:
    locker = cfg.get("file_locker", {})
    if not locker:
        return "Locked Files: Empty"
    lines = [f"Locked Files ({len(locker)}):"]
    for k, v in locker.items():
        lines.append(f"• {k} ({v.get('name', k)})")
    return "\n".join(lines)


def format_secret_vault() -> str:
    vault = cfg.get("secret_vault", {})
    if not vault:
        return "Secret Vault: Empty"
    lines = [f"Secret Vault ({len(vault)}):"]
    for k, v in vault.items():
        preview = str(v.get("text", ""))[:40]
        lines.append(f"• {k}: {preview}")
    return "\n".join(lines)


def set_menu_page(page_name: str) -> None:
    cfg["active_menu_page"] = page_name
    save_config(cfg)


def format_ai_status() -> str:
    ai_on = on_off_label(cfg.get("ai_enabled", False))
    url_val = (cfg.get("ai_api_url") or "Not set").strip()
    key_raw = (cfg.get("ai_api_key") or "").strip()
    key_masked = f"{key_raw[:6]}...{key_raw[-4:]}" if len(key_raw) >= 12 else ("Set" if key_raw else "Not set")
    model_val = (cfg.get("ai_model_id") or "Not set").strip()
    return (
        f"AI Assistant: {ai_on}\n"
        f"• API URL: {url_val}\n"
        f"• API Key: {key_masked}\n"
        f"• Model ID: {model_val}\n\n"
        f"{format_ai_controller_status()}"
    )


def format_offline_reply() -> str:
    mins_left = int(cfg.get("offline_minutes_left", 10))
    return (
        f"Currently offline.\n"
        f"Remaining Timer: {mins_left} minute(s)."
    )


def format_audit_tail(max_lines: int = 12) -> str:
    if not os.path.exists(AUDIT_LOG_FILE):
        return "Audit Log: Empty"
    try:
        with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
            lines = [ln.strip() for ln in f.readlines() if ln.strip()]
        if not lines:
            return "Audit Log: Empty"
        return "Recent Security Logs:\n" + "\n".join(lines[-max_lines:])
    except Exception as e:
        return f"Audit Log error: {e}"


def format_pending_deletes() -> str:
    now_t = time.monotonic()
    items = []
    for (cid, mid), task in list(scheduled_deletes.items()):
        if task.done():
            continue
        due = pending_delete_meta.get((cid, mid), now_t)
        rem = max(0, int(round(due - now_t)))
        items.append((cid, mid, rem))
    if not items:
        return "Delete Checker: No pending messages scheduled."
    lines = [f"Delete Checker ({len(items)} pending):"]
    for cid, mid, rem in items[:20]:
        lines.append(f"• Chat {cid} | Msg #{mid} -> {rem}s left")
    return "\n".join(lines)


async def _queue_seen_delete(chat_id: int, msg_id: int, delay: int) -> None:
    if not chat_id or chat_id < 0 or not msg_id:
        return
    key = (chat_id, msg_id)
    if key not in scheduled_deletes or scheduled_deletes[key].done():
        pending_delete_meta[key] = time.monotonic() + delay
        scheduled_deletes[key] = asyncio.create_task(
            schedule_delete_after_seen(chat_id, msg_id, delay)
        )


def format_name_list() -> str:
    n_list = cfg.get("name_list", [])
    timer_s = int(cfg.get("name_rotate_seconds", 120))
    auto_n = on_off_label(cfg.get("name_rotate_enabled", False))
    header = f"Auto-Name: {auto_n} | Timer: {timer_s}s"
    if not n_list:
        return f"{header}\nSaved Names: Empty"
    lines = [header, f"Saved Names ({len(n_list)}):"]
    for idx, entry in enumerate(n_list, start=1):
        fn = (entry.get("first_name") or "").strip()
        ln = (entry.get("last_name") or "").strip()
        full_n = f"{fn} {ln}".strip()
        lines.append(f"{idx}. {full_n}")
    return "\n".join(lines)


def format_bio_list() -> str:
    b_list = cfg.get("bio_list", [])
    timer_s = int(cfg.get("bio_rotate_seconds", 180))
    auto_b = on_off_label(cfg.get("bio_rotate_enabled", False))
    cur_b = cfg.get("current_bio") or "Not set"
    header = f"Auto-Bio: {auto_b} | Timer: {timer_s}s\nCurrent Bio: {cur_b}"
    if not b_list:
        return f"{header}\nSaved Bios: Empty"
    lines = [header, f"Saved Bios ({len(b_list)}):"]
    for idx, b_txt in enumerate(b_list, start=1):
        lines.append(f"{idx}. {b_txt}")
    return "\n".join(lines)


def format_photo_list() -> str:
    p_list = cfg.get("photo_list", [])
    timer_s = int(cfg.get("photo_rotate_seconds", 300))
    auto_p = on_off_label(cfg.get("photo_rotate_enabled", False))
    header = f"Auto-Photo: {auto_p} | Timer: {timer_s}s"
    if not p_list:
        return f"{header}\nSaved Photos: Empty"
    lines = [header, f"Saved Photos ({len(p_list)}):"]
    for idx, p_path in enumerate(p_list, start=1):
        lines.append(f"{idx}. {os.path.basename(str(p_path))}")
    return "\n".join(lines)


def format_afk_notes() -> str:
    notes = cfg.get("afk_notes", [])
    if not notes:
        return "Quick Notes: Empty"
    lines = [f"Quick Notes ({len(notes)}):"]
    for idx, item in enumerate(notes[-15:], start=1):
        lines.append(f"{idx}. {item}")
    return "\n".join(lines)


def format_templates() -> str:
    tpls = cfg.get("quick_templates", {})
    if not tpls:
        return "Quick Templates: Empty"
    lines = [f"Quick Templates ({len(tpls)}):"]
    for k, v in list(tpls.items())[:15]:
        lines.append(f"• {k}: {v[:50]}")
    return "\n".join(lines)


def format_deleted_log() -> str:
    logs = cfg.get("deleted_messages_log", [])
    if not logs:
        return "Deleted Msg Log: Empty"
    lines = [f"Deleted Msg Log (Last {min(len(logs), 12)}):"]
    for item in logs[-12:]:
        lines.append(f"• [{item.get('time')}] UID {item.get('sender_id')}: {item.get('text')}")
    return "\n".join(lines)


def format_edited_log() -> str:
    logs = cfg.get("edited_messages_log", [])
    if not logs:
        return "Edited Msg Log: Empty"
    lines = [f"Edited Msg Log (Last {min(len(logs), 12)}):"]
    for item in logs[-12:]:
        lines.append(f"• [{item.get('time')}] UID {item.get('sender_id')}: '{item.get('old')}' -> '{item.get('new')}'")
    return "\n".join(lines)


def format_auto_replies() -> str:
    replies = cfg.get("auto_replies", {})
    if not replies:
        return "Auto-Replies: Empty"
    lines = [f"Auto-Replies ({len(replies)}):"]
    for k, v in list(replies.items())[:15]:
        lines.append(f"• {k} -> {v}")
    return "\n".join(lines)


def format_watchwords() -> str:
    wws = cfg.get("watchwords", [])
    if not wws:
        return "Watchwords: Empty"
    return "Watchwords: " + ", ".join(str(x) for x in wws)


def format_bio_presets() -> str:
    presets = cfg.get("bio_presets", {})
    if not presets:
        return "Bio Presets: Empty"
    lines = ["Bio Presets:"]
    for k, v in presets.items():
        lines.append(f"• {k}: {v}")
    return "\n".join(lines)


def format_media_vault_log() -> str:
    logs = cfg.get("media_vault_log", [])
    if not logs:
        return "Vault Media Log: Empty"
    lines = [f"Vault Media Log (Last {min(len(logs), 10)}):"]
    for item in logs[-10:]:
        nm = item.get("name") or f"UID {item.get('uid')}"
        cid = item.get("chat_id", "N/A")
        lines.append(f"• [{item.get('time')}] {nm} | UID {item.get('uid')} | Chat {cid}: {item.get('meta')}")
    return "\n".join(lines)


def format_username_history() -> str:
    u_list = cfg.get("username_list", [])
    cur = cfg.get("current_username") or "Not set"
    if not u_list:
        return f"Current Username: {cur}\nSaved Usernames: Empty"
    return f"Current Username: {cur}\nSaved Usernames: " + ", ".join(str(x) for x in u_list)


def format_access_lists() -> str:
    blocked = cfg.get("blocked_users", [])
    trusted = cfg.get("trusted_users", [])
    approved = cfg.get("approved_pm_users", [])
    return (
        f"Blocked ({len(blocked)}): {', '.join(str(x) for x in blocked) or 'None'}\n"
        f"Trusted ({len(trusted)}): {', '.join(str(x) for x in trusted) or 'None'}\n"
        f"Approved PM ({len(approved)}): {', '.join(str(x) for x in approved) or 'None'}"
    )


def get_keyboard_for_page(page: str | None = None) -> list:
    current = page or cfg.get("active_menu_page", "main")
    dash_state = on_off_label(cfg.get("dashboard_enabled", True))
    voice_state = on_off_label(cfg.get("voice_enabled", True))
    text_state = on_off_label(cfg.get("text_enabled", True))
    photo_state = on_off_label(cfg.get("photo_enabled", True))
    file_state = on_off_label(cfg.get("file_enabled", True))
    offline_state = on_off_label(cfg.get("offline_mode", False))
    seen_del_state = on_off_label(cfg.get("auto_delete_enabled", True))
    fwd_state = on_off_label(cfg.get("auto_forward_files", True))
    auto_name_state = on_off_label(cfg.get("name_rotate_enabled", False))
    auto_bio_state = on_off_label(cfg.get("bio_rotate_enabled", False))
    auto_photo_state = on_off_label(cfg.get("photo_rotate_enabled", False))
    clock_bio_state = on_off_label(cfg.get("live_clock_bio_enabled", False))
    welcome_state = on_off_label(cfg.get("welcome_enabled", True))
    anti_link_state = on_off_label(cfg.get("anti_link_enabled", True))
    spam_guard_state = on_off_label(cfg.get("anti_spam_guard", True))
    auto_reply_state = on_off_label(cfg.get("auto_reply_enabled", True))
    stealth_state = on_off_label(cfg.get("stealth_mode", False))
    panic_state = on_off_label(cfg.get("panic_lockdown", False))
    typing_state = on_off_label(cfg.get("auto_typing_enabled", False))
    auto_read_state = on_off_label(cfg.get("auto_read_enabled", False))
    pm_guard_state = on_off_label(cfg.get("pm_guard_enabled", False))
    auto_react_state = on_off_label(cfg.get("auto_react_enabled", False))
    del_log_state = on_off_label(cfg.get("deleted_msg_log_enabled", True))
    edit_log_state = on_off_label(cfg.get("edited_msg_log_enabled", True))
    ww_state = on_off_label(cfg.get("watchword_alert_enabled", True))
    call_guard_state = on_off_label(cfg.get("call_guard_enabled", True))
    call_block_state = on_off_label(cfg.get("call_auto_block_enabled", True))

    rot_sec = int(cfg.get("name_rotate_seconds", 120))
    bio_sec = int(cfg.get("bio_rotate_seconds", 180))
    photo_sec = int(cfg.get("photo_rotate_seconds", 300))
    del_sec = int(cfg.get("auto_delete_seconds", 600))
    off_min = int(cfg.get("offline_minutes_left", 10))

    if current == "name":
        return [
            [Button.text("Add Name", resize=True), Button.text("Delete Name", resize=True)],
            [Button.text("Set Full Name", resize=True), Button.text(f"Auto-Name: {auto_name_state}", resize=True)],
            [Button.text(f"Name Timer ({rot_sec}s)", resize=True), Button.text("Set Bio", resize=True)],
            [Button.text("Add Bio", resize=True), Button.text(f"Auto-Bio: {auto_bio_state}", resize=True)],
            [Button.text(f"Bio Timer ({bio_sec}s)", resize=True), Button.text(f"Clock Bio: {clock_bio_state}", resize=True)],
            [Button.text("Add Photo Path", resize=True), Button.text(f"Auto-Photo: {auto_photo_state}", resize=True)],
            [Button.text(f"Photo Timer ({photo_sec}s)", resize=True), Button.text("Clone Profile", resize=True)],
            [Button.text("Bio Presets", resize=True), Button.text("Delete Bio", resize=True)],
            [Button.text("Delete Photo", resize=True), Button.text("Dashboard", resize=True)],
        ]

    if current == "messages":
        return [
            [Button.text(f"Voice: {voice_state}", resize=True), Button.text(f"Text: {text_state}", resize=True)],
            [Button.text(f"Photo: {photo_state}", resize=True), Button.text(f"File: {file_state}", resize=True)],
            [Button.text(f"Call Guard: {call_guard_state}", resize=True), Button.text(f"Call Auto-Block: {call_block_state}", resize=True)],
            [Button.text(f"Video: {on_off_label(cfg.get('video_enabled', True))}", resize=True), Button.text(f"Bad Video Block: {on_off_label(cfg.get('bad_video_block_enabled', True))}", resize=True)],
            [Button.text(f"18+ Sticker Block: {on_off_label(cfg.get('sticker_nsfw_block_enabled', True))}", resize=True)],
            [Button.text(f"Offline: {offline_state}", resize=True), Button.text(f"Seen-Del: {seen_del_state}", resize=True)],
            [Button.text(f"Auto-Fwd: {fwd_state}", resize=True), Button.text(f"Seen Timer ({del_sec}s)", resize=True)],
            [Button.text(f"Offline Min ({off_min}m)", resize=True), Button.text(f"Auto-Typing: {typing_state}", resize=True)],
            [Button.text(f"Auto-Read: {auto_read_state}", resize=True), Button.text(f"Auto-React: {auto_react_state}", resize=True)],
            [Button.text("Set React Emoji", resize=True), Button.text(f"Watchword: {ww_state}", resize=True)],
            [Button.text("Add Watchword", resize=True), Button.text("Delete Watchword", resize=True)],
            [Button.text("Vault Media Log", resize=True), Button.text("Delete Checker", resize=True)],
            [Button.text("Dashboard", resize=True)],
        ]

    if current == "id_tools":
        return [
            [Button.text("ID Inspector", resize=True), Button.text("Common Chats", resize=True)],
            [Button.text("Download Avatar", resize=True), Button.text("Clear Chat", resize=True)],
            [Button.text(f"PM Guard: {pm_guard_state}", resize=True), Button.text("Approve PM", resize=True)],
            [Button.text("Broadcast Trusted", resize=True), Button.text(f"Del Log: {del_log_state}", resize=True)],
            [Button.text("View Del Log", resize=True), Button.text(f"Edit Log: {edit_log_state}", resize=True)],
            [Button.text("View Edit Log", resize=True), Button.text("Export Lists", resize=True)],
            [Button.text("Dashboard", resize=True)],
        ]

    if current == "utility":
        return [
            [Button.text("Add Note", resize=True), Button.text("View Notes", resize=True)],
            [Button.text("Add Template", resize=True), Button.text("Send Template", resize=True)],
            [Button.text("View Templates", resize=True), Button.text("Delete Note", resize=True)],
            [Button.text("Delete Template", resize=True), Button.text("Dashboard", resize=True)],
        ]

    if current == "ai_panel":
        ai_state = on_off_label(cfg.get("ai_enabled", False))
        ctrl_state = on_off_label(cfg.get("ai_controller_enabled", True))
        vcheck_state = on_off_label(cfg.get("ai_voice_check_enabled", True))
        vblock_state = on_off_label(cfg.get("ai_voice_instant_block", True))
        autoblock_state = on_off_label(cfg.get("ai_auto_block_abuse", True))
        return [
            [Button.text(f"AI Mode: {ai_state}", resize=True), Button.text(f"AI Controller: {ctrl_state}", resize=True)],
            [Button.text(f"AI Voice Check: {vcheck_state}", resize=True), Button.text(f"Voice Instant Block: {vblock_state}", resize=True)],
            [Button.text(f"Auto-Block Abuse: {autoblock_state}", resize=True), Button.text(f"Call Guard: {call_guard_state}", resize=True)],
            [Button.text(f"Call Auto-Block: {call_block_state}", resize=True), Button.text("AI Command", resize=True)],
            [Button.text("AI Status", resize=True), Button.text("Set AI API URL", resize=True)],
            [Button.text("Set AI API Key", resize=True), Button.text("Set AI Model ID", resize=True)],
            [Button.text("Set AI Rules", resize=True), Button.text("Set Off-Topic Reply", resize=True)],
            [Button.text("Dashboard", resize=True)],
        ]

    if current == "locker":
        return [
            [Button.text("Lock File", resize=True), Button.text("View Locked Files", resize=True)],
            [Button.text("Delete Locked File", resize=True), Button.text("Add Secret Note", resize=True)],
            [Button.text("View Secret Vault", resize=True), Button.text("Delete Secret Note", resize=True)],
            [Button.text("Dashboard", resize=True)],
        ]

    if current == "extra":
        return [
            [Button.text("Set Username", resize=True), Button.text("Delete Username", resize=True)],
            [Button.text(f"Welcome: {welcome_state}", resize=True), Button.text("Set Welcome Msg", resize=True)],
            [Button.text(f"Auto-Reply: {auto_reply_state}", resize=True), Button.text("Add Auto-Reply", resize=True)],
            [Button.text("Delete Reply", resize=True), Button.text("Dashboard", resize=True)],
        ]

    if current == "security":
        return [
            [Button.text(f"Anti-Link: {anti_link_state}", resize=True), Button.text(f"Spam Guard: {spam_guard_state}", resize=True)],
            [Button.text(f"Stealth: {stealth_state}", resize=True), Button.text(f"Panic Lock: {panic_state}", resize=True)],
            [Button.text("Block User", resize=True), Button.text("Unblock User", resize=True)],
            [Button.text("Trust User", resize=True), Button.text("View Lists", resize=True)],
            [Button.text("Audit Logs", resize=True), Button.text("Clear Logs", resize=True)],
            [Button.text("Change PIN", resize=True), Button.text("Lock Now", resize=True)],
            [Button.text("Dashboard", resize=True)],
        ]

    return [
        [Button.text(f"Dashboard: {dash_state}", resize=True), Button.text("AI Assistant", resize=True)],
        [Button.text("File & Secret Locker", resize=True), Button.text("Name & Bio", resize=True)],
        [Button.text("Messages & Media", resize=True), Button.text("ID Controller", resize=True)],
        [Button.text("Notes & Templates", resize=True), Button.text("Username & Replies", resize=True)],
        [Button.text("Security Shield", resize=True), Button.text("Lock Now", resize=True)],
    ]


# ==================== USERBOT MESSAGE & LOG HANDLERS ====================

async def handle_public_locker_and_vault(
    event,
    sender_id: int,
    raw_text: str,
    deliver_client: TelegramClient,
) -> bool:
    """Handles keyword + password file locker and secret vault for public users on userbot or control bot."""
    if not cfg.get("dashboard_enabled", True) or cfg.get("panic_lockdown", False):
        return False
    if not raw_text:
        return False

    lower_text = raw_text.lower()

    if sender_id in pending_file_auth:
        locked, rem_sec = is_locked_for_bruteforce(sender_id)
        if locked:
            await event.respond(f"Too many wrong attempts. Try again in {rem_sec}s.")
            return True

        f_key = pending_file_auth[sender_id]
        file_entry = cfg.get("file_locker", {}).get(f_key)
        if not file_entry:
            del pending_file_auth[sender_id]
            await event.respond("File not found.")
            return True

        expected_pass = file_entry.get("password", "")
        p_salt = file_entry.get("pass_salt")
        p_hash = file_entry.get("pass_hash")

        if p_salt and p_hash:
            is_valid_pass = secrets.compare_digest(_hash_secret(raw_text, p_salt), p_hash)
        else:
            is_valid_pass = secrets.compare_digest(raw_text, expected_pass)

        if is_valid_pass:
            del pending_file_auth[sender_id]
            clear_wrong_password(sender_id)
            try:
                media_obj = parse_input_media_from_dict(file_entry["media_json"])
                target_peer = event.chat_id if getattr(event, "chat_id", None) else sender_id
                await deliver_client.send_file(
                    target_peer,
                    media_obj,
                    caption=f"File unlocked: {file_entry.get('name')}",
                )
            except Exception as e:
                write_audit_log(f"Failed to send unlocked file to UID {sender_id}: {e}")
                await event.respond("Failed to send file.")
        else:
            del pending_file_auth[sender_id]
            attempts, lock_sec = record_wrong_password(sender_id)
            if lock_sec > 0:
                await event.respond(f"Wrong password. Locked for {lock_sec}s.")
            else:
                await event.respond(f"Wrong password ({attempts}/{MAX_WRONG_PASS_ATTEMPTS}).")
        return True

    if lower_text in cfg.get("file_locker", {}):
        locked, rem_sec = is_locked_for_bruteforce(sender_id)
        if locked:
            await event.respond(f"Too many wrong attempts. Try again in {rem_sec}s.")
            return True
        pending_file_auth[sender_id] = lower_text
        await event.respond("Enter file password:")
        return True

    if lower_text in cfg.get("secret_vault", {}):
        await event.respond(cfg["secret_vault"][lower_text].get("text", ""))
        return True

    return False


async def _get_cached_me_id() -> int:
    global _me_id_cache
    if _me_id_cache is None:
        me = await user_client.get_me()
        _me_id_cache = int(me.id)
    return _me_id_cache


@user_client.on(events.NewMessage(incoming=True))
async def on_user_incoming(event: events.NewMessage.Event):
    if not event.is_private:
        return
    if not cfg.get("dashboard_enabled", True):
        return

    user_id = event.sender_id
    if not user_id or user_id < 0:
        return

    my_id = await _get_cached_me_id()
    if user_id == my_id:
        return

    text = (event.raw_text or "").strip()
    lower_text = text.lower()

    # ULTRA-FAST PATH (0ms): If blocked or panic lockdown, delete immediately without extra awaits
    if cfg.get("panic_lockdown", False) and not is_trusted_user(user_id):
        await safe_delete(event)
        return
    if is_blocked_user(user_id):
        await safe_delete(event)
        return

    # ULTRA-FAST PATH (0ms): Instant auto-reply for configured triggers (like "hi" -> "hello")
    # when message has no media/link/abuse keyword
    if (
        cfg.get("auto_reply_enabled", True)
        and not cfg.get("stealth_mode", False)
        and text
        and not event.media
        and not contains_link(text)
    ):
        ar_map = {str(k).strip().lower(): v for k, v in (cfg.get("auto_replies") or {}).items()}
        if lower_text in ar_map:
            # Check local abuse keywords first (0ms)
            kw_hit = False
            for kw in cfg.get("ai_abuse_keywords", []):
                kc = str(kw).strip().lower()
                if kc and (re.search(rf"(?<!\w){re.escape(kc)}(?!\w)", lower_text) or (len(kc) >= 3 and kc in lower_text)):
                    kw_hit = True
                    break
            if not kw_hit:
                await event.reply(ar_map[lower_text])
                return

    # FASTEST MODERATION FIRST: Check text, voice, 18+ sticker & bad video BEFORE any slow calls!
    if await enforce_sticker_and_video_guard(event, user_id, text):
        return
    if await enforce_ai_moderation(event, user_id, text):
        return

    sender = event.sender
    if sender is None:
        sender = await event.get_sender()
    if not is_real_user_sender(sender):
        return

    cache = cfg.setdefault("saved_messages_cache", {})
    cache[f"{event.chat_id}:{event.id}"] = {
        "sender_id": user_id,
        "text": text or f"[{describe_media_summary(event)}]",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if len(cache) > 200:
        for ok in list(cache.keys())[:-200]:
            cache.pop(ok, None)
    save_config(cfg)

    matched_ww = find_matched_watchword(text)
    if matched_ww and not cfg.get("stealth_mode", False):
        alert_target = cfg.get("vault_chat_id") or PERSONAL_BOT_CHAT_ID or OWNER_ID
        if alert_target:
            try:
                await user_client.send_message(
                    alert_target,
                    f"Watchword Alert ('{matched_ww}') from UID {user_id}:\n{text[:250]}"
                )
            except Exception:
                pass

    if cfg.get("panic_lockdown", False) and not is_trusted_user(user_id):
        await safe_delete(event)
        return

    if is_blocked_user(user_id):
        await safe_delete(event)
        return



    if cfg.get("anti_spam_guard", True) and is_rate_limited(user_id):
        await safe_delete(event)
        return

    if cfg.get("anti_link_enabled", True) and not is_trusted_user(user_id) and contains_link(text):
        await safe_delete(event)
        write_audit_log(f"Deleted link message from user {user_id}.")
        return

    if cfg.get("auto_read_enabled", False):
        try:
            await user_client.send_read_acknowledge(event.chat_id, max_id=event.id)
        except Exception:
            pass

    if cfg.get("auto_typing_enabled", False) and not cfg.get("stealth_mode", False):
        try:
            async with user_client.action(event.chat_id, "typing"):
                await asyncio.sleep(0.4)
        except Exception:
            pass

    if cfg.get("auto_react_enabled", False) and not cfg.get("stealth_mode", False):
        emo = (cfg.get("auto_react_emoji") or "👍").strip()
        if emo:
            try:
                await user_client(
                    functions.messages.SendReactionRequest(
                        peer=event.input_chat,
                        msg_id=event.id,
                        reaction=[types.ReactionEmoji(emoticon=emo)],
                    )
                )
            except Exception:
                pass

    if cfg.get("pm_guard_enabled", False) and not is_approved_pm_user(user_id):
        guard_msg = (cfg.get("pm_guard_message") or "").strip()
        if guard_msg and user_id not in pm_guard_notified_session:
            pm_guard_notified_session.add(user_id)
            try:
                await event.reply(guard_msg)
            except Exception:
                pass

    if cfg.get("auto_forward_files", True) and has_any_file_or_media(event):
        vault_id = cfg.get("vault_chat_id") or PERSONAL_BOT_CHAT_ID or OWNER_ID or "me"
        sender_name = (
            f"{getattr(sender, 'first_name', '') or ''} {getattr(sender, 'last_name', '') or ''}".strip()
            or getattr(sender, "username", None)
            or str(user_id)
        )
        sender_uname = f"@{sender.username}" if getattr(sender, "username", None) else "NoUsername"
        meta_info = describe_media_summary(event)
        info_caption = (
            f"Name: {sender_name} ({sender_uname})\n"
            f"UID: {user_id} | Chat ID: {event.chat_id}\n"
            f"Media: {meta_info}"
        )
        try:
            if str(vault_id).lstrip("-").isdigit():
                target_entity = int(vault_id)
                try:
                    peer_obj = await user_client.get_input_entity(target_entity)
                except Exception:
                    peer_obj = target_entity
            else:
                peer_obj = "me"

            if getattr(event, "media", None):
                await user_client.send_file(peer_obj, event.media, caption=info_caption)
            else:
                await user_client.send_message(peer_obj, info_caption)
                await user_client.forward_messages(peer_obj, event.message)

            m_logs = cfg.setdefault("media_vault_log", [])
            m_logs.append({
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "uid": user_id,
                "name": sender_name,
                "chat_id": event.chat_id,
                "meta": meta_info,
            })
            cfg["media_vault_log"] = m_logs[-50:]
            save_config(cfg)
        except Exception as e:
            write_audit_log(f"Auto-forward failed for UID {user_id} to {vault_id}: {e}")

    if not cfg.get("voice_enabled", True) and is_voice_or_audio(event):
        await safe_delete(event)
        return

    if not cfg.get("photo_enabled", True) and is_photo_message(event):
        await safe_delete(event)
        return

    if not cfg.get("file_enabled", True) and is_file_message(event):
        await safe_delete(event)
        return

    if not cfg.get("text_enabled", True) and text and not event.media:
        await safe_delete(event)
        return

    if cfg.get("stealth_mode", False):
        return

    if text and await handle_public_locker_and_vault(event, user_id, text, user_client):
        return

    if cfg.get("auto_reply_enabled", True) and text:
        ar_map = {str(k).strip().lower(): v for k, v in (cfg.get("auto_replies") or {}).items()}
        matched_reply = ar_map.get(text.strip().lower())
        if matched_reply:
            try:
                await event.reply(matched_reply)
                return
            except Exception as e:
                write_audit_log(f"Auto-reply failed for UID {user_id}: {e}")

    if cfg.get("welcome_enabled", True) and can_send_welcome(user_id):
        mark_welcome_sent(user_id)
        try:
            await event.reply(cfg.get("welcome_message", "Welcome!"))
        except Exception:
            pass

    if cfg.get("offline_mode", False):
        try:
            await event.reply(format_offline_reply())
        except Exception as e:
            write_audit_log(f"Offline reply failed for UID {user_id}: {e}")
        return

    if cfg.get("ai_enabled", False) and text:
        sender_label = f"{getattr(sender, 'first_name', '') or 'User'}".strip()
        ai_reply = await asyncio.to_thread(call_ai_personal_assistant, text, sender_label)
        if ai_reply:
            try:
                await event.reply(ai_reply)
            except Exception as e:
                write_audit_log(f"AI reply failed for UID {user_id}: {e}")


@user_client.on(events.MessageEdited(incoming=True))
async def on_user_message_edited(event: events.MessageEdited.Event):
    if not event.is_private or not cfg.get("edited_msg_log_enabled", True):
        return
    sender = await event.get_sender()
    if not is_real_user_sender(sender):
        return
    if event.sender_id == await _get_cached_me_id():
        return

    key = f"{event.chat_id}:{event.id}"
    cache = cfg.setdefault("saved_messages_cache", {})
    prev = cache.get(key, {})
    old_txt = prev.get("text", "[Unknown]")
    new_txt = (event.raw_text or "").strip() or "[Media]"
    if old_txt != new_txt:
        _record_edited_message(event.chat_id or 0, event.id, event.sender_id, old_txt, new_txt)
        cache[key] = {
            "sender_id": event.sender_id,
            "text": new_txt,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        save_config(cfg)


@user_client.on(events.MessageDeleted())
async def on_user_message_deleted(event: events.MessageDeleted.Event):
    if not cfg.get("deleted_msg_log_enabled", True):
        return
    chat_id = event.chat_id
    cache = cfg.get("saved_messages_cache", {})
    for mid in event.deleted_ids or []:
        key = f"{chat_id}:{mid}"
        cached = cache.get(key)
        if cached:
            _record_deleted_message(
                chat_id or 0,
                mid,
                cached.get("sender_id"),
                cached.get("text", ""),
            )


@user_client.on(events.MessageRead())
async def on_message_read(event: events.MessageRead.Event):
    if (
        not cfg.get("dashboard_enabled", True)
        or cfg.get("panic_lockdown", False)
        or not cfg.get("auto_delete_enabled", True)
    ):
        return

    chat_id = event.chat_id
    if not chat_id or chat_id < 0:
        return

    delay = max(1, int(cfg.get("auto_delete_seconds", 600)))
    msg_ids = list(event.messages or [])
    if not msg_ids and getattr(event, "max_id", None):
        try:
            recent_msgs = await user_client.get_messages(chat_id, max_id=int(event.max_id), limit=8)
            for m in recent_msgs or []:
                if getattr(m, "id", None):
                    msg_ids.append(int(m.id))
        except Exception:
            pass

    for msg_id in msg_ids:
        await _queue_seen_delete(chat_id, int(msg_id), delay)


# ==================== CONTROL BOT HANDLERS ====================

@control_bot.on(events.NewMessage(pattern=r"^/start$"))
async def on_start(event: events.NewMessage.Event):
    if not event.is_private:
        return
    if not event.sender_id or is_blocked_user(event.sender_id) or is_rate_limited(event.sender_id):
        return

    if event.sender_id == OWNER_ID:
        if not check_owner_session_active():
            await event.respond("Owner PIN required:")
            return
        touch_owner_activity()
        cfg["awaiting_input"] = None
        set_menu_page("main")
        await event.respond("Dashboard", buttons=get_keyboard_for_page("main"))
    else:
        if not cfg.get("dashboard_enabled", True) or cfg.get("panic_lockdown", False):
            return
        if cfg.get("welcome_enabled", True) and can_send_welcome(event.sender_id):
            mark_welcome_sent(event.sender_id)
            await event.respond(cfg.get("welcome_message", "Welcome!"))


@control_bot.on(events.NewMessage(incoming=True))
async def on_bot_incoming(event: events.NewMessage.Event):
    if not event.is_private:
        return

    sender_id = event.sender_id
    if not sender_id or sender_id < 0 or is_blocked_user(sender_id) or is_rate_limited(sender_id):
        return

    raw_text = (event.raw_text or "").strip()
    if raw_text.startswith("/start"):
        return

    if sender_id == OWNER_ID:
        if not check_owner_session_active():
            candidate = raw_text.replace("/unlock", "", 1).strip() if raw_text.startswith("/unlock") else raw_text
            ok, info = verify_owner_pin(candidate)
            if ok:
                cfg["awaiting_input"] = None
                set_menu_page("main")
                await event.respond(info, buttons=get_keyboard_for_page("main"))
            else:
                await event.respond(info)
            return

        touch_owner_activity()
        active_page = cfg.get("active_menu_page", "main")
        awaiting = cfg.get("awaiting_input")

        if isinstance(awaiting, dict):
            mode = awaiting.get("mode")

            if raw_text.lower() == "/cancel":
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond("Cancelled.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_first_name":
                if not raw_text:
                    await event.respond("Send First Name:")
                    return
                cfg["awaiting_input"] = {"mode": "add_last_name", "first_name": raw_text}
                save_config(cfg)
                await event.respond(f"First Name: {raw_text}\nSend Last Name (or '-' if empty):")
                return

            if mode == "add_last_name":
                fn = awaiting.get("first_name", "").strip()
                ln = "" if raw_text == "-" else raw_text.strip()
                cfg.setdefault("name_list", []).append({"first_name": fn, "last_name": ln})
                cfg["awaiting_input"] = None
                save_config(cfg)
                full_name = f"{fn} {ln}".strip()
                await event.respond(f"Added: {full_name}\n\n{format_name_list()}", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_full_first_name":
                if not raw_text:
                    await event.respond("Send First Name:")
                    return
                cfg["awaiting_input"] = {"mode": "set_full_last_name", "first_name": raw_text}
                save_config(cfg)
                await event.respond(f"First Name: {raw_text}\nSend Last Name (or '-' if empty):")
                return

            if mode == "set_full_last_name":
                fn = awaiting.get("first_name", "").strip()
                ln = "" if raw_text == "-" else raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                ok, info = await apply_profile_name(fn, ln)
                await event.respond(f"Updated Name: {info}" if ok else info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_name":
                n_list = cfg.get("name_list", [])
                removed_label = None
                if raw_text.isdigit():
                    idx = int(raw_text) - 1
                    if 0 <= idx < len(n_list):
                        removed = n_list.pop(idx)
                        removed_label = f"{removed.get('first_name', '')} {removed.get('last_name', '')}".strip()
                else:
                    target = raw_text.lower()
                    for i, item in enumerate(n_list):
                        full_n = f"{item.get('first_name', '')} {item.get('last_name', '')}".strip().lower()
                        if full_n == target:
                            removed = n_list.pop(i)
                            removed_label = f"{removed.get('first_name', '')} {removed.get('last_name', '')}".strip()
                            break
                cfg["name_index"] = (int(cfg.get("name_index", 0)) % len(n_list)) if n_list else 0
                cfg["awaiting_input"] = None
                save_config(cfg)
                if removed_label:
                    await event.respond(f"Deleted: {removed_label}\n\n{format_name_list()}", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Name not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "name_rotate_seconds":
                if raw_text.isdigit() and int(raw_text) >= 1:
                    cfg["name_rotate_seconds"] = int(raw_text)
                    cfg["awaiting_input"] = None
                    save_config(cfg)
                    ensure_rotator_running()
                    await event.respond(f"Name Timer set to {raw_text}s", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Send seconds (minimum 1, default 120):")
                return

            if mode == "set_bio_now":
                cfg["awaiting_input"] = None
                ok, info = await apply_profile_bio(raw_text)
                await event.respond(f"Bio Updated: {info}" if ok else info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_bio_item":
                cleaned_bio = raw_text.strip()[:70]
                if not cleaned_bio:
                    await event.respond("Send Bio text (max 70 chars):")
                    return
                cfg.setdefault("bio_list", []).append(cleaned_bio)
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(f"Added Bio:\n\n{format_bio_list()}", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "bio_rotate_seconds":
                if raw_text.isdigit() and int(raw_text) >= 15:
                    cfg["bio_rotate_seconds"] = int(raw_text)
                    cfg["awaiting_input"] = None
                    save_config(cfg)
                    await event.respond(f"Bio Timer: {raw_text}s", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Send seconds (minimum 15, default 180):")
                return

            if mode == "add_photo_path":
                p_clean = raw_text.strip()
                if not p_clean or not os.path.exists(p_clean):
                    await event.respond("Valid local image path not found. Send existing image path:")
                    return
                cfg.setdefault("photo_list", []).append(p_clean)
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_photo_list(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "photo_rotate_seconds":
                if raw_text.isdigit() and int(raw_text) >= 30:
                    cfg["photo_rotate_seconds"] = int(raw_text)
                    cfg["awaiting_input"] = None
                    save_config(cfg)
                    await event.respond(f"Photo Timer: {raw_text}s", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Send seconds (minimum 30, default 300):")
                return

            if mode == "clone_profile":
                cfg["awaiting_input"] = None
                ok, info = await clone_target_profile(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "inspect_id":
                cfg["awaiting_input"] = None
                ok, info = await inspect_target_info(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "common_chats":
                cfg["awaiting_input"] = None
                ok, info = await check_common_chats(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "clear_chat":
                cfg["awaiting_input"] = None
                ok, info = await clear_chat_history_with_target(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "download_avatar":
                cfg["awaiting_input"] = None
                ok, info = await download_target_photo(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "approve_pm":
                cfg["awaiting_input"] = None
                ok, info = approve_pm_user(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "broadcast_trusted":
                cfg["awaiting_input"] = None
                ok, info = await broadcast_to_trusted(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_react_emoji":
                if not raw_text:
                    await event.respond("Send emoji (e.g., 👍 or ❤️):")
                    return
                cfg["auto_react_emoji"] = raw_text.strip()[:8]
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(f"React Emoji: {cfg['auto_react_emoji']}", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_watchword":
                ww_clean = raw_text.strip().lower()
                if not ww_clean:
                    await event.respond("Send watchword:")
                    return
                wws = cfg.setdefault("watchwords", [])
                if ww_clean not in [str(x).lower() for x in wws]:
                    wws.append(ww_clean)
                    save_config(cfg)
                cfg["awaiting_input"] = None
                await event.respond(format_watchwords(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_note":
                if not raw_text:
                    await event.respond("Send note text:")
                    return
                cfg.setdefault("afk_notes", []).append(raw_text)
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_afk_notes(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_template_name":
                if not raw_text:
                    await event.respond("Send template name:")
                    return
                cfg["awaiting_input"] = {"mode": "add_template_body", "tpl_name": raw_text.lower()}
                save_config(cfg)
                await event.respond(f"Template '{raw_text.lower()}'\nSend template message text:")
                return

            if mode == "add_template_body":
                t_name = (awaiting.get("tpl_name") or "").strip().lower()
                if t_name and raw_text:
                    cfg.setdefault("quick_templates", {})[t_name] = raw_text
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_templates(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "send_template":
                cfg["awaiting_input"] = None
                ok, info = await send_quick_template(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "seen_delete_seconds":
                if raw_text.isdigit() and int(raw_text) >= 1:
                    cfg["auto_delete_seconds"] = int(raw_text)
                    cfg["awaiting_input"] = None
                    save_config(cfg)
                    await event.respond(f"Seen Timer: {raw_text}s", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Send seconds (minimum 1, default 600):")
                return

            if mode == "offline_minutes":
                if raw_text.isdigit() and int(raw_text) >= 1:
                    cfg["offline_minutes_left"] = int(raw_text)
                    cfg["awaiting_input"] = None
                    save_config(cfg)
                    await event.respond(f"Offline Timer: {raw_text}m", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Send minutes (minimum 1, default 10):")
                return

            if mode == "set_username":
                if not raw_text:
                    await event.respond("Send new @username:")
                    return
                cfg["awaiting_input"] = None
                save_config(cfg)
                ok, info = await apply_username(raw_text)
                await event.respond(f"Username: {info}" if ok else info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_welcome_msg":
                if not raw_text:
                    await event.respond("Send Welcome Message:")
                    return
                cfg["welcome_message"] = raw_text
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond("Welcome message updated.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_auto_reply_key":
                if not raw_text:
                    await event.respond("Send trigger word:")
                    return
                cfg["awaiting_input"] = {"mode": "add_auto_reply_val", "key": raw_text.lower()}
                save_config(cfg)
                await event.respond(f"Trigger: {raw_text.lower()}\nSend reply text:")
                return

            if mode == "add_auto_reply_val":
                key = (awaiting.get("key") or "").strip().lower()
                if key and raw_text:
                    cfg.setdefault("auto_replies", {})[key] = raw_text
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_auto_replies(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_auto_reply":
                key = raw_text.strip().lower()
                replies = cfg.get("auto_replies", {})
                cfg["awaiting_input"] = None
                if key in replies:
                    del replies[key]
                    save_config(cfg)
                    await event.respond(f"Deleted '{key}'.\n\n{format_auto_replies()}", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Trigger not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "block_user":
                cfg["awaiting_input"] = None
                ok, info = await perform_real_telegram_block(raw_text, reason="Owner manual block")
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "unblock_user":
                cfg["awaiting_input"] = None
                ok, info = await perform_real_telegram_unblock(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "trust_user":
                cfg["awaiting_input"] = None
                ok, info = add_trusted_user_id(raw_text)
                await event.respond(info, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "apply_bio_preset":
                p_key = raw_text.strip().lower()
                preset_val = cfg.get("bio_presets", {}).get(p_key)
                cfg["awaiting_input"] = None
                if preset_val is not None:
                    ok, info = await apply_profile_bio(preset_val)
                    await event.respond(f"Preset '{p_key}' -> {info}" if ok else info, buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Preset not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_bio":
                b_list = cfg.get("bio_list", [])
                cfg["awaiting_input"] = None
                if raw_text.isdigit():
                    idx = int(raw_text) - 1
                    if 0 <= idx < len(b_list):
                        removed = b_list.pop(idx)
                        cfg["bio_index"] = (int(cfg.get("bio_index", 0)) % len(b_list)) if b_list else 0
                        save_config(cfg)
                        await event.respond(f"Deleted Bio: {removed}\n\n{format_bio_list()}", buttons=get_keyboard_for_page(active_page))
                        return
                await event.respond("Invalid bio number.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_photo":
                p_list = cfg.get("photo_list", [])
                cfg["awaiting_input"] = None
                if raw_text.isdigit():
                    idx = int(raw_text) - 1
                    if 0 <= idx < len(p_list):
                        removed = p_list.pop(idx)
                        cfg["photo_index"] = (int(cfg.get("photo_index", 0)) % len(p_list)) if p_list else 0
                        save_config(cfg)
                        await event.respond(f"Deleted Photo: {os.path.basename(str(removed))}\n\n{format_photo_list()}", buttons=get_keyboard_for_page(active_page))
                        return
                await event.respond("Invalid photo number.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_watchword":
                ww_target = raw_text.strip().lower()
                wws = cfg.get("watchwords", [])
                cfg["watchwords"] = [x for x in wws if str(x).lower() != ww_target]
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_watchwords(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_note":
                notes = cfg.get("afk_notes", [])
                cfg["awaiting_input"] = None
                if raw_text.isdigit():
                    idx = int(raw_text) - 1
                    if 0 <= idx < len(notes):
                        removed = notes.pop(idx)
                        save_config(cfg)
                        await event.respond(f"Deleted note: {removed}\n\n{format_afk_notes()}", buttons=get_keyboard_for_page(active_page))
                        return
                await event.respond("Invalid note number.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_template":
                t_key = raw_text.strip().lower()
                tpls = cfg.get("quick_templates", {})
                cfg["awaiting_input"] = None
                if t_key in tpls:
                    del tpls[t_key]
                    save_config(cfg)
                    await event.respond(f"Deleted template '{t_key}'.\n\n{format_templates()}", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Template not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "ai_controller_cmd":
                cfg["awaiting_input"] = None
                save_config(cfg)
                res_txt = await execute_ai_controller_command(raw_text)
                await event.respond(res_txt, buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_ai_url":
                if not raw_text.startswith(("http://", "https://")):
                    await event.respond("Send valid API URL starting with http:// or https:// :")
                    return
                cfg["ai_api_url"] = raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_ai_status(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_ai_key":
                if len(raw_text.strip()) < 6:
                    await event.respond("Send valid API Key:")
                    return
                cfg["ai_api_key"] = raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_ai_status(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_ai_model":
                if not raw_text.strip():
                    await event.respond("Send AI Model ID (e.g., gpt-4o-mini):")
                    return
                cfg["ai_model_id"] = raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_ai_status(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_ai_rules":
                if not raw_text.strip():
                    await event.respond("Send custom personal assistant rules for AI:")
                    return
                cfg["ai_system_prompt"] = raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond("AI personal rules updated.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "set_ai_offtopic":
                if not raw_text.strip():
                    await event.respond("Send off-topic refusal message:")
                    return
                cfg["ai_off_topic_reply"] = raw_text.strip()
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond("AI off-topic refusal reply updated.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "lock_file_keyword":
                kw = raw_text.strip().lower()
                if not kw:
                    await event.respond("Send File Keyword (users will type this to unlock):")
                    return
                cfg["awaiting_input"] = {"mode": "lock_file_password", "keyword": kw}
                save_config(cfg)
                await event.respond(f"Keyword: '{kw}'\nNow send Password for this file:")
                return

            if mode == "lock_file_password":
                kw = (awaiting.get("keyword") or "").strip().lower()
                if not raw_text.strip():
                    await event.respond("Send Password for this file:")
                    return
                cfg["awaiting_input"] = {"mode": "lock_file_media", "keyword": kw, "password": raw_text.strip()}
                save_config(cfg)
                await event.respond(f"Now send/forward the File or Photo to lock under '{kw}':")
                return

            if mode == "lock_file_media":
                kw = (awaiting.get("keyword") or "").strip().lower()
                pw = (awaiting.get("password") or "").strip()
                media_dict = serialize_message_media_for_locker(event.message)
                if not media_dict:
                    await event.respond("Please send a valid Document, Video, Audio, or Photo (or /cancel):")
                    return
                p_salt, p_hash = _hash_password_with_salt(pw)
                cfg.setdefault("file_locker", {})[kw] = {
                    "name": kw,
                    "pass_salt": p_salt,
                    "pass_hash": p_hash,
                    "media_json": media_dict,
                }
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(f"File Locked!\n• Keyword: {kw}\n• Password: {pw}\n\n{format_locked_files()}", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_locked_file":
                kw = raw_text.strip().lower()
                locker = cfg.get("file_locker", {})
                cfg["awaiting_input"] = None
                if kw in locker:
                    del locker[kw]
                    save_config(cfg)
                    await event.respond(f"Deleted locked file '{kw}'.\n\n{format_locked_files()}", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Locked file keyword not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "add_secret_key":
                sk = raw_text.strip().lower()
                if not sk:
                    await event.respond("Send Secret Keyword:")
                    return
                cfg["awaiting_input"] = {"mode": "add_secret_val", "secret_key": sk}
                save_config(cfg)
                await event.respond(f"Keyword: '{sk}'\nSend Secret Text/Note:")
                return

            if mode == "add_secret_val":
                sk = (awaiting.get("secret_key") or "").strip().lower()
                if sk and raw_text:
                    cfg.setdefault("secret_vault", {})[sk] = {"text": raw_text}
                    save_config(cfg)
                cfg["awaiting_input"] = None
                await event.respond(format_secret_vault(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_secret_key":
                sk = raw_text.strip().lower()
                vault = cfg.get("secret_vault", {})
                cfg["awaiting_input"] = None
                if sk in vault:
                    del vault[sk]
                    save_config(cfg)
                    await event.respond(f"Deleted secret '{sk}'.\n\n{format_secret_vault()}", buttons=get_keyboard_for_page(active_page))
                else:
                    await event.respond("Secret keyword not found.", buttons=get_keyboard_for_page(active_page))
                return

            if mode == "delete_username":
                target_u = normalize_username(raw_text)
                u_list = cfg.get("username_list", [])
                filtered = [x for x in u_list if normalize_username(str(x)).lower() != target_u.lower()]
                cfg["username_list"] = filtered
                if normalize_username(cfg.get("current_username", "")).lower() == target_u.lower():
                    cfg["current_username"] = filtered[-1] if filtered else ""
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond(format_username_history(), buttons=get_keyboard_for_page(active_page))
                return

            if mode == "change_pin":
                if len(raw_text) < 4:
                    await event.respond("Send new PIN (at least 4 chars):")
                    return
                update_owner_pin(raw_text)
                cfg["awaiting_input"] = None
                save_config(cfg)
                await event.respond("PIN updated.", buttons=get_keyboard_for_page(active_page))
                return

        # ==================== NAVIGATION ====================
        if raw_text == "Dashboard":
            set_menu_page("main")
            await event.respond("Dashboard", buttons=get_keyboard_for_page("main"))
            return

        if raw_text in ("Name Edit", "Name & Bio"):
            set_menu_page("name")
            await event.respond(f"{format_name_list()}\n\n{format_bio_list()}\n\n{format_photo_list()}", buttons=get_keyboard_for_page("name"))
            return

        if raw_text == "Messages & Media":
            set_menu_page("messages")
            await event.respond(f"Messages & Media\n{format_watchwords()}", buttons=get_keyboard_for_page("messages"))
            return

        if raw_text == "ID Controller":
            set_menu_page("id_tools")
            await event.respond(
                f"ID Controller\nPM Guard: {on_off_label(cfg.get('pm_guard_enabled', False))}\nApproved PMs: {len(cfg.get('approved_pm_users', []))}",
                buttons=get_keyboard_for_page("id_tools"),
            )
            return

        if raw_text == "Notes & Templates":
            set_menu_page("utility")
            await event.respond(f"{format_afk_notes()}\n\n{format_templates()}", buttons=get_keyboard_for_page("utility"))
            return

        if raw_text == "AI Assistant":
            set_menu_page("ai_panel")
            await event.respond(format_ai_status(), buttons=get_keyboard_for_page("ai_panel"))
            return

        if raw_text == "File & Secret Locker":
            set_menu_page("locker")
            await event.respond(f"{format_locked_files()}\n\n{format_secret_vault()}", buttons=get_keyboard_for_page("locker"))
            return

        if raw_text == "Username & Replies":
            set_menu_page("extra")
            await event.respond(
                f"{format_username_history()}\nWelcome: {on_off_label(cfg.get('welcome_enabled', True))}\nAuto-Reply: {on_off_label(cfg.get('auto_reply_enabled', True))}\n\n{format_auto_replies()}",
                buttons=get_keyboard_for_page("extra"),
            )
            return

        if raw_text == "Security Shield":
            set_menu_page("security")
            await event.respond(f"Security Shield\n{format_access_lists()}", buttons=get_keyboard_for_page("security"))
            return

        # ==================== TOGGLES & ACTIONS ====================
        if raw_text.startswith("Dashboard:"):
            msg = set_dashboard_state(not bool(cfg.get("dashboard_enabled", True)))
            await event.respond(msg, buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Voice:"):
            cfg["voice_enabled"] = not bool(cfg.get("voice_enabled", True))
            save_config(cfg)
            await event.respond(f"Voice: {on_off_label(cfg['voice_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Text:"):
            cfg["text_enabled"] = not bool(cfg.get("text_enabled", True))
            save_config(cfg)
            await event.respond(f"Text: {on_off_label(cfg['text_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Photo:"):
            cfg["photo_enabled"] = not bool(cfg.get("photo_enabled", True))
            save_config(cfg)
            await event.respond(f"Photo: {on_off_label(cfg['photo_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Video:"):
            cfg["video_enabled"] = not bool(cfg.get("video_enabled", True))
            save_config(cfg)
            await event.respond(f"Video: {on_off_label(cfg['video_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Bad Video Block:"):
            cfg["bad_video_block_enabled"] = not bool(cfg.get("bad_video_block_enabled", True))
            save_config(cfg)
            await event.respond(f"Bad Video Block: {on_off_label(cfg['bad_video_block_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("18+ Sticker Block:"):
            cfg["sticker_nsfw_block_enabled"] = not bool(cfg.get("sticker_nsfw_block_enabled", True))
            save_config(cfg)
            await event.respond(f"18+ Sticker Block: {on_off_label(cfg['sticker_nsfw_block_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("File:"):
            cfg["file_enabled"] = not bool(cfg.get("file_enabled", True))
            save_config(cfg)
            await event.respond(f"File: {on_off_label(cfg['file_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Call Guard:"):
            cfg["call_guard_enabled"] = not bool(cfg.get("call_guard_enabled", True))
            save_config(cfg)
            await event.respond(f"Call Guard: {on_off_label(cfg['call_guard_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Call Auto-Block:"):
            cfg["call_auto_block_enabled"] = not bool(cfg.get("call_auto_block_enabled", True))
            save_config(cfg)
            await event.respond(f"Call Auto-Block: {on_off_label(cfg['call_auto_block_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Offline:"):
            cfg["offline_mode"] = not bool(cfg.get("offline_mode", False))
            save_config(cfg)
            await event.respond(f"Offline: {on_off_label(cfg['offline_mode'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Seen-Del:"):
            cfg["auto_delete_enabled"] = not bool(cfg.get("auto_delete_enabled", True))
            save_config(cfg)
            await event.respond(f"Seen-Del: {on_off_label(cfg['auto_delete_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Auto-Fwd:"):
            cfg["auto_forward_files"] = not bool(cfg.get("auto_forward_files", True))
            save_config(cfg)
            await event.respond(f"Auto-Fwd: {on_off_label(cfg['auto_forward_files'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Seen Timer"):
            cfg["awaiting_input"] = {"mode": "seen_delete_seconds"}
            save_config(cfg)
            await event.respond("Send seen-delete timer in seconds (default 600):")
            return

        if raw_text.startswith("Offline Min"):
            cfg["awaiting_input"] = {"mode": "offline_minutes"}
            save_config(cfg)
            await event.respond("Send offline timer in minutes (default 10):")
            return

        if raw_text.startswith("Auto-Typing:"):
            cfg["auto_typing_enabled"] = not bool(cfg.get("auto_typing_enabled", False))
            save_config(cfg)
            await event.respond(f"Auto-Typing: {on_off_label(cfg['auto_typing_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Auto-Read:"):
            cfg["auto_read_enabled"] = not bool(cfg.get("auto_read_enabled", False))
            save_config(cfg)
            await event.respond(f"Auto-Read: {on_off_label(cfg['auto_read_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Auto-React:"):
            cfg["auto_react_enabled"] = not bool(cfg.get("auto_react_enabled", False))
            save_config(cfg)
            await event.respond(f"Auto-React: {on_off_label(cfg['auto_react_enabled'])} ({cfg.get('auto_react_emoji', '👍')})", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Set React Emoji":
            cfg["awaiting_input"] = {"mode": "set_react_emoji"}
            save_config(cfg)
            await event.respond("Send emoji for Auto-React (e.g., 👍):")
            return

        if raw_text.startswith("Watchword:"):
            cfg["watchword_alert_enabled"] = not bool(cfg.get("watchword_alert_enabled", True))
            save_config(cfg)
            await event.respond(f"Watchword Alert: {on_off_label(cfg['watchword_alert_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Add Watchword":
            cfg["awaiting_input"] = {"mode": "add_watchword"}
            save_config(cfg)
            await event.respond("Send watchword to monitor:")
            return

        if raw_text == "Delete Watchword":
            cfg["awaiting_input"] = {"mode": "delete_watchword"}
            save_config(cfg)
            await event.respond(format_watchwords() + "\n\nSend watchword to remove:")
            return

        if raw_text == "Vault Media Log":
            await event.respond(format_media_vault_log(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Delete Checker":
            await event.respond(format_pending_deletes(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Add Name":
            cfg["awaiting_input"] = {"mode": "add_first_name"}
            save_config(cfg)
            await event.respond("Send First Name:")
            return

        if raw_text == "Delete Name":
            cfg["awaiting_input"] = {"mode": "delete_name"}
            save_config(cfg)
            await event.respond(format_name_list() + "\n\nSend name number or full name to delete:", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Set Full Name":
            cfg["awaiting_input"] = {"mode": "set_full_first_name"}
            save_config(cfg)
            await event.respond("Send First Name:")
            return

        if raw_text.startswith("Auto-Name:"):
            cfg["name_rotate_enabled"] = not bool(cfg.get("name_rotate_enabled", False))
            if cfg["name_rotate_enabled"]:
                cfg["dashboard_enabled"] = True
                cfg["panic_lockdown"] = False
            save_config(cfg)
            status_msg = f"Auto-Name: {on_off_label(cfg['name_rotate_enabled'])}"
            if cfg["name_rotate_enabled"]:
                if not cfg.get("name_list"):
                    status_msg += "\nNo names in list! Use 'Add Name' first."
                else:
                    ok_now, info_now = await apply_next_name()
                    status_msg += f"\nApplied: {info_now}" if ok_now else f"\nNote: {info_now}"
                ensure_rotator_running()
            await event.respond(status_msg, buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Name Timer"):
            cfg["awaiting_input"] = {"mode": "name_rotate_seconds"}
            save_config(cfg)
            await event.respond("Send name timer in seconds (minimum 1s, default 120s):")
            return

        if raw_text == "Set Bio":
            cfg["awaiting_input"] = {"mode": "set_bio_now"}
            save_config(cfg)
            await event.respond("Send new Bio text (max 70 chars):")
            return

        if raw_text == "Add Bio":
            cfg["awaiting_input"] = {"mode": "add_bio_item"}
            save_config(cfg)
            await event.respond("Send Bio text to rotation list (max 70 chars):")
            return

        if raw_text.startswith("Auto-Bio:"):
            cfg["bio_rotate_enabled"] = not bool(cfg.get("bio_rotate_enabled", False))
            if cfg["bio_rotate_enabled"]:
                cfg["dashboard_enabled"] = True
                cfg["panic_lockdown"] = False
            save_config(cfg)
            if cfg["bio_rotate_enabled"]:
                ensure_bio_rotator_running()
            await event.respond(f"Auto-Bio: {on_off_label(cfg['bio_rotate_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Bio Timer"):
            cfg["awaiting_input"] = {"mode": "bio_rotate_seconds"}
            save_config(cfg)
            await event.respond("Send bio timer in seconds (default 180):")
            return

        if raw_text == "Add Photo Path":
            cfg["awaiting_input"] = {"mode": "add_photo_path"}
            save_config(cfg)
            await event.respond("Send local image file path for Auto-Photo:")
            return

        if raw_text.startswith("Auto-Photo:"):
            cfg["photo_rotate_enabled"] = not bool(cfg.get("photo_rotate_enabled", False))
            if cfg["photo_rotate_enabled"]:
                cfg["dashboard_enabled"] = True
                cfg["panic_lockdown"] = False
            save_config(cfg)
            if cfg["photo_rotate_enabled"]:
                ensure_photo_rotator_running()
            await event.respond(f"Auto-Photo: {on_off_label(cfg['photo_rotate_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Photo Timer"):
            cfg["awaiting_input"] = {"mode": "photo_rotate_seconds"}
            save_config(cfg)
            await event.respond("Send photo timer in seconds (minimum 30, default 300):")
            return

        if raw_text.startswith("Clock Bio:"):
            cfg["live_clock_bio_enabled"] = not bool(cfg.get("live_clock_bio_enabled", False))
            if cfg["live_clock_bio_enabled"]:
                cfg["dashboard_enabled"] = True
                cfg["panic_lockdown"] = False
            save_config(cfg)
            if cfg["live_clock_bio_enabled"]:
                ensure_clock_bio_running()
            await event.respond(f"Clock Bio: {on_off_label(cfg['live_clock_bio_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Clone Profile":
            cfg["awaiting_input"] = {"mode": "clone_profile"}
            save_config(cfg)
            await event.respond("Send @username or User ID to clone Name & Bio:")
            return

        if raw_text == "Bio Presets":
            cfg["awaiting_input"] = {"mode": "apply_bio_preset"}
            save_config(cfg)
            await event.respond(format_bio_presets() + "\n\nSend preset name to apply (e.g., coding):")
            return

        if raw_text == "Delete Bio":
            cfg["awaiting_input"] = {"mode": "delete_bio"}
            save_config(cfg)
            await event.respond(format_bio_list() + "\n\nSend bio number to delete:")
            return

        if raw_text == "Delete Photo":
            cfg["awaiting_input"] = {"mode": "delete_photo"}
            save_config(cfg)
            await event.respond(format_photo_list() + "\n\nSend photo number to delete:")
            return

        if raw_text == "ID Inspector":
            cfg["awaiting_input"] = {"mode": "inspect_id"}
            save_config(cfg)
            await event.respond("Send User ID, @username, or t.me link to inspect:")
            return

        if raw_text == "Common Chats":
            cfg["awaiting_input"] = {"mode": "common_chats"}
            save_config(cfg)
            await event.respond("Send User ID or @username to check common chats:")
            return

        if raw_text == "Clear Chat":
            cfg["awaiting_input"] = {"mode": "clear_chat"}
            save_config(cfg)
            await event.respond("Send User ID or @username to clear chat history:")
            return

        if raw_text == "Download Avatar":
            cfg["awaiting_input"] = {"mode": "download_avatar"}
            save_config(cfg)
            await event.respond("Send User ID or @username to download avatar:")
            return

        if raw_text.startswith("PM Guard:"):
            cfg["pm_guard_enabled"] = not bool(cfg.get("pm_guard_enabled", False))
            save_config(cfg)
            await event.respond(f"PM Guard: {on_off_label(cfg['pm_guard_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Approve PM":
            cfg["awaiting_input"] = {"mode": "approve_pm"}
            save_config(cfg)
            await event.respond("Send User ID to approve in PM Guard:")
            return

        if raw_text == "Broadcast Trusted":
            cfg["awaiting_input"] = {"mode": "broadcast_trusted"}
            save_config(cfg)
            await event.respond("Send message to broadcast to trusted users:")
            return

        if raw_text.startswith("Del Log:"):
            cfg["deleted_msg_log_enabled"] = not bool(cfg.get("deleted_msg_log_enabled", True))
            save_config(cfg)
            await event.respond(f"Del Log: {on_off_label(cfg['deleted_msg_log_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "View Del Log":
            await event.respond(format_deleted_log(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Edit Log:"):
            cfg["edited_msg_log_enabled"] = not bool(cfg.get("edited_msg_log_enabled", True))
            save_config(cfg)
            await event.respond(f"Edit Log: {on_off_label(cfg['edited_msg_log_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "View Edit Log":
            await event.respond(format_edited_log(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Export Lists":
            ok, info = export_lists_and_logs()
            await event.respond(info, buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Add Note":
            cfg["awaiting_input"] = {"mode": "add_note"}
            save_config(cfg)
            await event.respond("Send quick note:")
            return

        if raw_text == "View Notes":
            await event.respond(format_afk_notes(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Add Template":
            cfg["awaiting_input"] = {"mode": "add_template_name"}
            save_config(cfg)
            await event.respond("Send template name:")
            return

        if raw_text == "Send Template":
            cfg["awaiting_input"] = {"mode": "send_template"}
            save_config(cfg)
            await event.respond(format_templates() + "\n\nSend: <target_id_or_username> <template_name>")
            return

        if raw_text == "View Templates":
            await event.respond(format_templates(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Delete Note":
            cfg["awaiting_input"] = {"mode": "delete_note"}
            save_config(cfg)
            await event.respond(format_afk_notes() + "\n\nSend note number to delete:")
            return

        if raw_text == "Delete Template":
            cfg["awaiting_input"] = {"mode": "delete_template"}
            save_config(cfg)
            await event.respond(format_templates() + "\n\nSend template name to delete:")
            return

        if raw_text.startswith("AI Mode:"):
            new_ai = not bool(cfg.get("ai_enabled", False))
            if new_ai and (not cfg.get("ai_api_key") or not cfg.get("ai_api_url") or not cfg.get("ai_model_id")):
                await event.respond("Set AI API URL, API Key, and Model ID first before turning ON AI Mode.", buttons=get_keyboard_for_page(active_page))
                return
            cfg["ai_enabled"] = new_ai
            save_config(cfg)
            await event.respond(f"AI Mode: {on_off_label(new_ai)}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("AI Controller:"):
            cfg["ai_controller_enabled"] = not bool(cfg.get("ai_controller_enabled", True))
            save_config(cfg)
            await event.respond(f"AI Controller: {on_off_label(cfg['ai_controller_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("AI Voice Check:"):
            cfg["ai_voice_check_enabled"] = not bool(cfg.get("ai_voice_check_enabled", True))
            save_config(cfg)
            await event.respond(f"AI Voice Check: {on_off_label(cfg['ai_voice_check_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Voice Instant Block:"):
            cfg["ai_voice_instant_block"] = not bool(cfg.get("ai_voice_instant_block", True))
            save_config(cfg)
            await event.respond(f"Voice Instant Block: {on_off_label(cfg['ai_voice_instant_block'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Auto-Block Abuse:"):
            cfg["ai_auto_block_abuse"] = not bool(cfg.get("ai_auto_block_abuse", True))
            save_config(cfg)
            await event.respond(f"Auto-Block Abuse: {on_off_label(cfg['ai_auto_block_abuse'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "AI Command":
            cfg["awaiting_input"] = {"mode": "ai_controller_cmd"}
            save_config(cfg)
            await event.respond("Enter AI controller command (e.g., 'Block 123456789' or 'Turn off file'):")
            return

        if raw_text == "AI Status":
            await event.respond(format_ai_status(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Set AI API URL":
            cfg["awaiting_input"] = {"mode": "set_ai_url"}
            save_config(cfg)
            await event.respond("Send AI API URL (e.g., https://api.openai.com/v1/chat/completions):")
            return

        if raw_text == "Set AI API Key":
            cfg["awaiting_input"] = {"mode": "set_ai_key"}
            save_config(cfg)
            await event.respond("Send AI API Key:")
            return

        if raw_text == "Set AI Model ID":
            cfg["awaiting_input"] = {"mode": "set_ai_model"}
            save_config(cfg)
            await event.respond("Send AI Model ID (e.g., gpt-4o-mini):")
            return

        if raw_text == "Set AI Rules":
            cfg["awaiting_input"] = {"mode": "set_ai_rules"}
            save_config(cfg)
            await event.respond("Send custom personal assistant rules for AI:")
            return

        if raw_text == "Set Off-Topic Reply":
            cfg["awaiting_input"] = {"mode": "set_ai_offtopic"}
            save_config(cfg)
            await event.respond("Send message AI should reply when someone asks unrelated topics:")
            return

        if raw_text == "Lock File":
            cfg["awaiting_input"] = {"mode": "lock_file_keyword"}
            save_config(cfg)
            await event.respond("Send File Keyword (name users will type to unlock):")
            return

        if raw_text == "View Locked Files":
            await event.respond(format_locked_files(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Delete Locked File":
            cfg["awaiting_input"] = {"mode": "delete_locked_file"}
            save_config(cfg)
            await event.respond(format_locked_files() + "\n\nSend file keyword to delete:")
            return

        if raw_text == "Add Secret Note":
            cfg["awaiting_input"] = {"mode": "add_secret_key"}
            save_config(cfg)
            await event.respond("Send Secret Keyword:")
            return

        if raw_text == "View Secret Vault":
            await event.respond(format_secret_vault(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Delete Secret Note":
            cfg["awaiting_input"] = {"mode": "delete_secret_key"}
            save_config(cfg)
            await event.respond(format_secret_vault() + "\n\nSend secret keyword to delete:")
            return

        if raw_text == "Set Username":
            cfg["awaiting_input"] = {"mode": "set_username"}
            save_config(cfg)
            await event.respond("Send new @username:")
            return

        if raw_text == "Delete Username":
            cfg["awaiting_input"] = {"mode": "delete_username"}
            save_config(cfg)
            await event.respond(format_username_history() + "\n\nSend @username to remove from saved list:")
            return

        if raw_text.startswith("Welcome:"):
            cfg["welcome_enabled"] = not bool(cfg.get("welcome_enabled", True))
            save_config(cfg)
            await event.respond(f"Welcome: {on_off_label(cfg['welcome_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Set Welcome Msg":
            cfg["awaiting_input"] = {"mode": "set_welcome_msg"}
            save_config(cfg)
            await event.respond("Send Welcome Message:")
            return

        if raw_text.startswith("Auto-Reply:"):
            cfg["auto_reply_enabled"] = not bool(cfg.get("auto_reply_enabled", True))
            save_config(cfg)
            await event.respond(f"Auto-Reply: {on_off_label(cfg['auto_reply_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Add Auto-Reply":
            cfg["awaiting_input"] = {"mode": "add_auto_reply_key"}
            save_config(cfg)
            await event.respond("Send trigger word:")
            return

        if raw_text == "Delete Reply":
            cfg["awaiting_input"] = {"mode": "delete_auto_reply"}
            save_config(cfg)
            await event.respond(format_auto_replies() + "\n\nSend trigger word to delete:")
            return

        if raw_text.startswith("Anti-Link:"):
            cfg["anti_link_enabled"] = not bool(cfg.get("anti_link_enabled", True))
            save_config(cfg)
            await event.respond(f"Anti-Link: {on_off_label(cfg['anti_link_enabled'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Spam Guard:"):
            cfg["anti_spam_guard"] = not bool(cfg.get("anti_spam_guard", True))
            save_config(cfg)
            await event.respond(f"Spam Guard: {on_off_label(cfg['anti_spam_guard'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Stealth:"):
            cfg["stealth_mode"] = not bool(cfg.get("stealth_mode", False))
            save_config(cfg)
            await event.respond(f"Stealth: {on_off_label(cfg['stealth_mode'])}", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text.startswith("Panic Lock:"):
            msg = toggle_panic_lockdown()
            await event.respond(msg, buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Block User":
            cfg["awaiting_input"] = {"mode": "block_user"}
            save_config(cfg)
            await event.respond("Send User ID to block:")
            return

        if raw_text == "Unblock User":
            cfg["awaiting_input"] = {"mode": "unblock_user"}
            save_config(cfg)
            await event.respond("Send User ID to unblock:")
            return

        if raw_text == "Trust User":
            cfg["awaiting_input"] = {"mode": "trust_user"}
            save_config(cfg)
            await event.respond("Send User ID to trust:")
            return

        if raw_text == "View Lists":
            await event.respond(format_access_lists(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Audit Logs":
            await event.respond(format_audit_tail(), buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Clear Logs":
            cfg["deleted_messages_log"] = []
            cfg["edited_messages_log"] = []
            save_config(cfg)
            try:
                with open(AUDIT_LOG_FILE, "w", encoding="utf-8") as f:
                    f.write("")
            except Exception:
                pass
            await event.respond("Cleared deleted, edited, and audit logs.", buttons=get_keyboard_for_page(active_page))
            return

        if raw_text == "Change PIN":
            cfg["awaiting_input"] = {"mode": "change_pin"}
            save_config(cfg)
            await event.respond("Send new PIN:")
            return

        if raw_text == "Lock Now":
            lock_owner_session_now()
            await event.respond("Locked. Send PIN:")
            return

        if cfg.get("auto_reply_enabled", True) and raw_text:
            matched_owner_reply = cfg.get("auto_replies", {}).get(raw_text.lower())
            if matched_owner_reply:
                await event.respond(matched_owner_reply, buttons=get_keyboard_for_page(active_page))
                return

        return

    # ==================== PUBLIC USER HANDLERS ====================
    if not cfg.get("dashboard_enabled", True) or cfg.get("panic_lockdown", False):
        return
    if not raw_text:
        return

    if await handle_public_locker_and_vault(event, sender_id, raw_text, control_bot):
        return

    lower_text = raw_text.lower()

    if cfg.get("auto_reply_enabled", True):
        ar_map = {str(k).strip().lower(): v for k, v in (cfg.get("auto_replies") or {}).items()}
        if lower_text in ar_map:
            await event.respond(ar_map[lower_text])
            return


async def run_clients_forever():
    while True:
        try:
            await user_client.start()
            await control_bot.start(bot_token=BOT_TOKEN)
            ensure_rotator_running()
            ensure_bio_rotator_running()
            ensure_photo_rotator_running()
            ensure_clock_bio_running()

            me = await user_client.get_me()
            bot_me = await control_bot.get_me()
            write_audit_log(f"Bot started: Userbot @{me.username or me.id}, Control Bot @{bot_me.username}.")
            print(f"[RUNNING] Userbot: {me.first_name} (@{me.username or 'no_username'})")
            print(f"[RUNNING] Control Bot: @{bot_me.username}")

            await asyncio.gather(
                user_client.run_until_disconnected(),
                control_bot.run_until_disconnected(),
            )
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[RECONNECT] Client loop interrupted: {e}. Retrying in 5s...")
            for client in (user_client, control_bot):
                try:
                    if client.is_connected():
                        await client.disconnect()
                except Exception:
                    pass
            await asyncio.sleep(5)


def main():
    while True:
        try:
            asyncio.run(run_clients_forever())
            break
        except KeyboardInterrupt:
            print("[STOPPED] Bot stopped by user.")
            break
        except Exception as e:
            print(f"[FATAL RECOVERY] Restarting runner in 5s due to: {e}")
            time.sleep(5)


if __name__ == "__main__":
    main()