"""Camera + MediaPipe Hand Landmarker glue (the model itself is Google's JS/WASM library)."""
import re
import asyncio
from js import window, navigator, Object
from pyodide.ffi import to_js
from pyodide.code import run_js
import config


def js_obj(d):
    return to_js(d, dict_converter=Object.fromEntries)


def blocker():
    """Reasons the camera cannot open at all, in Thai (None = OK to try)."""
    ua = navigator.userAgent or ""
    if re.search(r"Line/|FBAN|FBAV|Instagram|TikTok|Messenger|MicroMessenger|KAKAOTALK", ua, re.I):
        return 'เปิดอยู่ในแอป (LINE / Facebook / IG) ซึ่งบล็อกกล้อง → กดเมนู ⋮ หรือ ··· แล้วเลือก "เปิดใน Chrome" หรือ "เปิดใน Safari"'
    if window.location.protocol in ("file:", "content:"):
        return "เปิดไฟล์จากในเครื่องตรงๆ กล้องใช้ไม่ได้ → ต้องเปิดผ่านลิงก์ https (เช่น Netlify Drop) หรือ http://localhost"
    if not window.isSecureContext:
        return f"ลิงก์ไม่ใช่ https ({window.location.origin}) browser จึงบล็อกกล้อง → ใช้ลิงก์ที่ขึ้นต้นด้วย https://"
    md = getattr(navigator, "mediaDevices", None)
    if md is None or getattr(md, "getUserMedia", None) is None:
        return "browser นี้ไม่รองรับกล้อง → ใช้ Chrome (Android) หรือ Safari (iPhone) เวอร์ชันล่าสุด"
    return None


def err_name(e):
    for obj in (e, getattr(e, "js_error", None)):
        n = getattr(obj, "name", None) if obj is not None else None
        if isinstance(n, str) and n:
            return n
    return type(e).__name__


def error_text(e):
    n = err_name(e)
    if n in ("NotAllowedError", "SecurityError"):
        tail = " (iPhone: ตั้งค่า → Safari → กล้อง → อนุญาต)" if re.search(r"iPhone|iPad", navigator.userAgent or "") \
            else " (Android: ตั้งค่า → แอป → Chrome → สิทธิ์ → กล้อง)"
        return 'ไม่ได้รับอนุญาตให้ใช้กล้อง → กดไอคอนแม่กุญแจ/ "aA" ข้างแถบที่อยู่ → Camera / กล้อง → อนุญาต แล้วรีเฟรชหน้า' + tail
    if n in ("NotFoundError", "OverconstrainedError"):
        return 'หากล้องไม่เจอ → ลองกด "สลับกล้อง" หรือรีสตาร์ท browser'
    if n in ("NotReadableError", "AbortError"):
        return "กล้องถูกแอปอื่นใช้อยู่ (เช่น LINE call, Zoom, แอปกล้อง) → ปิดแอปนั้นแล้วลองใหม่"
    return f"เปิดกล้องไม่สำเร็จ: {n} {e}"


class Camera:
    def __init__(self, video):
        self.video = video
        self.stream = None
        self.facing = "environment"
        self.mirror = False
        self.landmarker = None
        self.last_vt = -1

    async def start(self):
        if self.stream is not None:
            for t in self.stream.getTracks():
                t.stop()
        tries = [
            {"video": {"facingMode": {"ideal": self.facing}, "width": {"ideal": 1280}, "height": {"ideal": 720}}, "audio": False},
            {"video": {"facingMode": self.facing}, "audio": False},
            {"video": True, "audio": False},               # last resort: any camera, any size
        ]
        err = None
        for c in tries:
            try:
                self.stream = await navigator.mediaDevices.getUserMedia(js_obj(c))
                err = None
                break
            except Exception as e:
                err = e
                if err_name(e) in ("NotAllowedError", "SecurityError"):
                    break
        if err is not None:
            raise err
        v = self.video
        v.setAttribute("playsinline", "")
        v.muted = True
        v.srcObject = self.stream
        try:
            await v.play()
        except Exception:
            await asyncio.sleep(.3)
            await v.play()
        st = self.stream.getVideoTracks()[0].getSettings()
        self.mirror = (getattr(st, "facingMode", None) or self.facing) == "user"
        v.style.transform = "scaleX(-1)" if self.mirror else "none"

    async def load_hands(self):
        V = await run_js(f"import('{config.MP_BUNDLE}')")
        fs = await V.FilesetResolver.forVisionTasks(config.MP_WASM)

        def opts(delegate):
            return js_obj({"baseOptions": {"modelAssetPath": config.MP_MODEL, "delegate": delegate},
                           "runningMode": "VIDEO", "numHands": 1, "minHandDetectionConfidence": .35,
                           "minHandPresenceConfidence": .35, "minTrackingConfidence": .35})
        try:
            self.landmarker = await V.HandLandmarker.createFromOptions(fs, opts("GPU"))
        except Exception:
            self.landmarker = await V.HandLandmarker.createFromOptions(fs, opts("CPU"))

    def detect(self, now):
        """New video frame -> (world landmarks [(x,y,z)], image landmarks [(x,y)] normalised) | 'none' | None (no new frame)."""
        v = self.video
        if self.landmarker is None or v.readyState < 2 or v.currentTime == self.last_vt:
            return None
        self.last_vt = v.currentTime
        res = self.landmarker.detectForVideo(v, now)
        if not res.landmarks or res.landmarks.length == 0:
            return "none"
        img = [(p.x, p.y) for p in res.landmarks[0]]
        world = [(p.x, p.y, p.z) for p in res.worldLandmarks[0]]
        return world, img

    def to_screen(self, p, W, H):
        v = self.video
        vw, vh = (v.videoWidth or 1280), (v.videoHeight or 720)
        s = max(W / vw, H / vh)
        x = p[0] * vw * s + (W - vw * s) / 2
        y = p[1] * vh * s + (H - vh * s) / 2
        return (W - x if self.mirror else x, y)
