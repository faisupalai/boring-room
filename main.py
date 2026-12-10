"""Boring Room — entry point: page wiring, input, main loop (runs in the browser via PyScript / Pyodide)."""
import asyncio
import math
from js import document, window, console, Image
from pyodide.ffi import create_proxy, create_once_callable, to_js

import config
from config import CFG, save_cfg
from audio import Audio
from gesture import Hand
from camera import Camera, blocker, error_text
from game import Game
from render import Renderer


def q(sel):
    return document.querySelector(sel)


def now_ms():
    return window.performance.now()


video, canvas, status, dbg = q("#vid"), q("#cv"), q("#status"), q("#dbgPanel")
audio = Audio()
game = Game(audio, now_ms)
hand = Hand(window.innerWidth, window.innerHeight)
cam = Camera(video)

faces = []
for src in config.FACES:
    im = Image.new()
    im.src = src
    faces.append(im)
room = Image.new()


def _room_loaded(*_):
    game.room = (room.naturalWidth, room.naturalHeight)


room.onload = create_proxy(_room_loaded)
room.src = config.ROOM_IMAGE

renderer = Renderer(canvas, game, hand, faces, room)
_keep = []                                    # keep event proxies alive for the page's lifetime


def on(el, ev, fn):
    p = create_proxy(fn)
    _keep.append(p)
    el.addEventListener(ev, p)


# ---------- canvas size ----------
def resize(*_):
    d = min(2, window.devicePixelRatio or 1)
    game.W, game.H = window.innerWidth, window.innerHeight
    canvas.width, canvas.height = int(game.W * d), int(game.H * d)
    renderer.ctx.setTransform(d, 0, 0, d, 0, 0)


on(window, "resize", resize)
resize()

# ---------- settings panel ----------
for key in ("extend", "gain", "trigDrop"):
    el, out = q("#" + key), q("#o_" + key)
    el.value = CFG[key]
    out.textContent = str(CFG[key])

    def _changed(evt, key=key, el=el, out=out):
        CFG[key] = float(el.value)
        out.textContent = el.value
        save_cfg()
    on(el, "input", _changed)

q("#skeleton").checked = CFG["skeleton"]
dbg.style.display = "block" if CFG["skeleton"] else "none"


def _skeleton(evt):
    CFG["skeleton"] = bool(evt.target.checked)
    dbg.style.display = "block" if CFG["skeleton"] else "none"
    save_cfg()


on(q("#skeleton"), "change", _skeleton)


def _toggle_panel(evt):
    p = q("#panel")
    p.style.display = "none" if p.style.display == "block" else "block"


on(q("#bSet"), "click", _toggle_panel)


# ---------- title screen buttons ----------
def enter_game():
    q("#menu").style.display = "none"
    q("#bar").classList.add("on")
    game.st = "ready"


async def start_with_camera():
    audio.on()
    b = blocker()
    if b:
        status.textContent = b
        return
    try:
        status.textContent = "กำลังเปิดกล้อง..."
        await cam.start()
    except Exception as e:
        status.textContent = error_text(e)
        return
    try:
        status.textContent = "กำลังโหลดโมเดล hand tracking (ครั้งแรกประมาณ 8 MB)..."
        await cam.load_hands()
        enter_game()
    except Exception as e:
        status.textContent = ("กล้องเปิดได้แล้ว แต่โหลดโมเดล hand tracking ไม่สำเร็จ (เช็คอินเทอร์เน็ต หรือเครือข่ายบริษัท"
                              f"อาจบล็อก cdn.jsdelivr.net / storage.googleapis.com): {e}")


TEST_MODE = "test" in str(window.location.hash)       # open with #test to play with mouse / touch (no camera)


def _go_cam(evt):
    if TEST_MODE:
        audio.on()
        game.test_mode = True
        enter_game()
    else:
        asyncio.ensure_future(start_with_camera())


async def switch_camera():
    if game.test_mode:
        return
    cam.facing = "user" if cam.facing == "environment" else "environment"
    try:
        await cam.start()
    except Exception as e:
        m = document.createElement("div")
        m.textContent = error_text(e)
        m.style.cssText = "position:fixed;left:8px;right:8px;bottom:8px;z-index:9;background:#300;color:#fff;padding:10px;border-radius:8px"
        document.body.appendChild(m)
        window.setTimeout(create_once_callable(lambda: m.remove()), 6000)


def _clear_spawns(evt):
    game.spawns = []
    game.save_spawns()


on(q("#goCam"), "click", _go_cam)
on(q("#bCam"), "click", lambda e: asyncio.ensure_future(switch_camera()))
on(q("#bClr"), "click", _clear_spawns)

# ---------- pointer: test-mode shooting, long-press = place a spawn point ----------
press = {"timer": None, "x": 0, "y": 0}


def _cancel_press(*_):
    if press["timer"] is not None:
        window.clearTimeout(press["timer"])
        press["timer"] = None


def _pointer_move(e):
    if game.test_mode:
        hand.aim = (e.clientX, e.clientY)
    if math.hypot(e.clientX - press["x"], e.clientY - press["y"]) > 14:
        _cancel_press()


def _pointer_down(e):
    audio.on()
    q("#panel").style.display = "none"
    x, y = e.clientX, e.clientY
    tx, ty, tr = game.target()
    if game.st == "ready" and math.hypot(x - tx, y - ty) > tr and y > 110:
        # long-press (0.6 s, finger still) = place a spawn point; a plain tap does nothing
        _cancel_press()
        press["x"], press["y"] = x, y

        def fire():
            press["timer"] = None
            game.add_spawn(x, y)
        press["timer"] = window.setTimeout(create_once_callable(fire), 600)
        return
    if game.test_mode:
        hand.aim = (x, y)
        game.trigger(x, y, None)


on(canvas, "pointermove", _pointer_move)
on(canvas, "pointerdown", _pointer_down)
on(canvas, "pointerup", _cancel_press)
on(canvas, "pointercancel", _cancel_press)


# ---------- main loop ----------
last = [now_ms()]


def track(now):
    r = cam.detect(now)
    if r is None:
        return
    if r == "none":
        hand.lost(now)
        return
    world, img = r
    W, H = game.W, game.H
    pts = [cam.to_screen(p, W, H) for p in img]
    shot = hand.update(now, world, pts, W, H)
    if shot:
        game.trigger(shot[0], shot[1], pts[8], assist=True)


def loop(now):
    try:
        dt = min(.05, (now - last[0]) / 1000)
        last[0] = now
        if not game.test_mode and cam.landmarker is not None:
            try:
                track(now)
            except Exception as e:
                console.warn(f"tracking: {e}")
        game.update(dt, now)
        renderer.draw(now, dbg)
    except Exception as e:
        console.error(f"Boring Room loop: {e}")
    window.requestAnimationFrame(loop_proxy)


loop_proxy = create_proxy(loop)
window.requestAnimationFrame(loop_proxy)

# ---------- dev hook (only with #sim in the URL): lets automated tests drive the game ----------
if "sim" in str(window.location.hash):
    ns = {"game": game, "hand": hand, "cam": cam, "config": config}
    _keep.append(create_proxy(lambda code: str(eval(code, ns))))
    window.__br_eval = _keep[-1]

# Python is up: enable the title-screen buttons
document.body.classList.add("py-ready")
status.textContent = ""
