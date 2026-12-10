"""Boring Room — game rules and tunable settings (edit numbers here)."""
import json
from js import window

# ---------- rules ----------
TOTAL_ENEMIES = 50        # one game = 50 enemies (the 2 special units count among them)
HOSTAGES = 2              # hostages per game, drawn at random from FACES
HOSTAGE_EVERY = 20        # a special unit with a hostage comes after every 20 enemies
PTS_ENEMY = 2             # shoot an enemy
PTS_GRADE = 10            # collect a rescued hostage's grade paper
PTS_HIT = 5               # getting shot / shooting a hostage (score reaching 0 = lose, grade F)

# end-of-game grade: first row whose minimum the score reaches.
# D has no range yet — add e.g. (40, "D") to use it.
GRADES = [(90, "A"), (80, "B+"), (70, "B"), (60, "C+"), (50, "C"), (0, "F")]
GRADE_STYLE = {
    "A": ("#1f9d55", "ยอดเยี่ยม! ห้องนี้ไม่น่าเบื่ออีกต่อไป"),
    "B+": ("#1f8a9d", "ดีมาก!"),
    "B": ("#2f6fd1", "ดี"),
    "C+": ("#7a52c7", "พอใช้"),
    "C": ("#d9821a", "ผ่านแบบเฉียดฉิว"),
    "D": ("#d9561a", "เกือบไม่รอด"),
    "F": ("#d42b2b", "ห้องยังน่าเบื่ออยู่… ลองใหม่!"),
}


def grade_of(score):
    for minimum, g in GRADES:
        if score >= minimum:
            return g
    return "F"


# ---------- assets ----------
FACES = ["assets/faces/face1.webp", "assets/faces/face2.webp", "assets/faces/face3.webp", "assets/faces/face4.webp"]
ROOM_IMAGE = "assets/room.jpg"
# test mode (no camera): spawn points on the room photo — table, filing cabinet, drum, drum, table
ROOM_SPOTS = [(.30, .60), (.26, .395), (.46, .50), (.63, .50), (.78, .60)]
SPAWN_MAX_Y = .72         # spawn points only in the top 72% of the screen (the hand lives below)

# ---------- MediaPipe ----------
MP_VERSION = "0.10.14"
MP_BUNDLE = f"https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@{MP_VERSION}/vision_bundle.mjs"
MP_WASM = f"https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@{MP_VERSION}/wasm"
MP_MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"

# ---------- player-tunable settings (settings panel, saved per browser) ----------
CFG_KEY = "br_cfg4"
# trigDrop = how many degrees the thumb must drop from its last high point to fire (smaller = easier)
CFG = {"extend": 1.6, "gain": 1.2, "trigDrop": 18, "skeleton": False}

# ---------- trigger + aim assist ----------
TRIG_MAX_DEG = 48      # the thumb must also end below this angle (vs. the index finger)
TRIG_REARM_DEG = 12    # after a shot, lift the thumb this much to re-arm
TRIG_MIN_GAP_MS = 180  # fastest fire rate
AIM_ASSIST = .07       # camera mode: a shot this close (fraction of the short screen side) to an enemy snaps onto it



def _storage():
    try:
        return window.localStorage
    except Exception:
        return None


def load_json(key, default):
    st = _storage()
    try:
        raw = st.getItem(key) if st else None
        return json.loads(raw) if raw else default
    except Exception:
        return default


def save_json(key, value):
    st = _storage()
    try:
        if st:
            st.setItem(key, json.dumps(value))
    except Exception:
        pass


CFG.update(load_json(CFG_KEY, {}))


def save_cfg():
    save_json(CFG_KEY, CFG)
