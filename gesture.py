"""Hand gesture: finger-gun pose, aiming ray and thumb-hammer trigger.

Landmark indices (MediaPipe): 0 wrist, 1-4 thumb, 5-8 index, 9-12 middle, 13-16 ring, 17-20 pinky.
"""
import math
from config import CFG, TRIG_MAX_DEG, TRIG_REARM_DEG, TRIG_MIN_GAP_MS


class OneEuro:
    """One Euro filter: smooth when the hand is still, responsive when it moves."""

    def __init__(self, mincutoff=1.0, beta=.015, dcutoff=1.0):
        self.mc, self.beta, self.dc = mincutoff, beta, dcutoff
        self.reset()

    def reset(self):
        self.x = None
        self.dx = 0.0
        self.t = 0.0

    @staticmethod
    def _a(cutoff, dt):
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def f(self, v, t):
        if self.x is None:
            self.x, self.t = v, t
            return v
        dt = max(1e-3, (t - self.t) / 1000)
        self.t = t
        self.dx += self._a(self.dc, dt) * ((v - self.x) / dt - self.dx)
        self.x += self._a(self.mc + self.beta * abs(self.dx), dt) * (v - self.x)
        return self.x


def _d3(a, b):
    return math.dist(a, b)


def _angle(a, b, c, d):
    """Angle (deg) between vectors a->b and c->d."""
    u = [b[i] - a[i] for i in range(3)]
    v = [d[i] - c[i] for i in range(3)]
    m = (math.hypot(*u) * math.hypot(*v)) or 1
    dot = sum(u[i] * v[i] for i in range(3)) / m
    return math.degrees(math.acos(max(-1, min(1, dot))))


def analyze(w):
    """w: 21 world landmarks as (x, y, z) metres -> view-independent finger metrics."""
    def r(tip, pip):
        return _d3(w[0], w[tip]) / (_d3(w[0], w[pip]) or 1e-6)
    idx, mid, ring, pky = r(8, 6), r(12, 10), r(16, 14), r(20, 18)
    together = _d3(w[8], w[12]) / (_d3(w[5], w[9]) or 1e-6)
    thumb = _angle(w[2], w[4], w[5], w[8])          # thumb vs index direction
    point = idx > 1.05                               # index finger out -> show / move the crosshair
    pose = point and mid > 1.0 and ring < 1.15 and pky < 1.2 and together < 3   # relaxed gun pose -> trigger armed
    return dict(idx=idx, mid=mid, ring=ring, pky=pky, together=together, thumb=thumb, point=point, pose=pose)


class Hand:
    def __init__(self, w, h):
        self.pts = None                  # 21 screen points (x, y)
        self.info = None
        self.last_seen = -1e9
        self.pose_last = -1e9
        self.point_last = -1e9
        self.dir = (-.7, -.7)
        self.cocked = True
        self.th = None                   # smoothed thumb angle
        self.th_peak = 0.0               # highest angle since re-armed
        self.th_low = 999.0              # lowest angle since the last shot
        self.last_fire = -1e9
        self.aim = (w / 2, h / 2)
        self.hist = []                   # (t, x, y) for the last 500 ms
        self.fx, self.fy = OneEuro(.35, .004), OneEuro(.35, .004)   # strong smoothing: ~4x steadier, ~66 ms lag

    def lost(self, now):
        self.pts = None
        if now - self.last_seen > 700:
            self.fx.reset()
            self.fy.reset()

    def update(self, now, world, pts, W, H):
        """Feed one frame. Returns the aim point (x, y) if the trigger was pulled this frame, else None."""
        info = analyze(world)
        self.info = info
        self.last_seen = now
        self.pts = pts
        P = pts
        # aim from the knuckles (index + middle MCP and PIP), pointing away from the wrist.
        # Knuckles are big, stable landmarks and stay in the picture when the hand is close to the camera;
        # fingertips are small, jittery and the first thing to leave the frame.
        tx = (P[5][0] + P[9][0] + P[6][0] + P[10][0]) / 4
        ty = (P[5][1] + P[9][1] + P[6][1] + P[10][1]) / 4
        dx, dy = tx - P[0][0], ty - P[0][1]
        L = math.hypot(dx, dy)
        if L >= .05 * min(W, H):
            self.dir = (dx / L, dy / L)
        # reach scales with the hand's size on screen (bigger when close), capped so a close hand can't fling it off-screen
        reach = min(CFG["extend"] * .5 * math.dist(P[0], P[9]), .3 * min(W, H))
        ax, ay = tx + self.dir[0] * reach, ty + self.dir[1] * reach
        ax = W / 2 + (ax - W / 2) * CFG["gain"]
        ay = H / 2 + (ay - H / 2) * CFG["gain"]
        m = .06 * min(W, H)                              # keep the crosshair off the very edge / corners
        ax, ay = max(m, min(W - m, ax)), max(m, min(H - m, ay))
        self.aim = (self.fx.f(ax, now), self.fy.f(ay, now))
        self.hist.append((now, self.aim[0], self.aim[1]))
        while self.hist and now - self.hist[0][0] > 500:
            self.hist.pop(0)
        if info["pose"]:
            self.pose_last = now
        if info["point"]:
            self.point_last = now
        # adaptive thumb hammer: fire when the (smoothed) thumb drops TRIG_DROP below its last high point.
        # Works for any hand / camera angle — no fixed "up" and "down" angles, and only the index finger has to be out.
        th = info["thumb"]
        self.th = th if self.th is None else self.th * .4 + th * .6
        aiming = now - self.point_last < 300
        if self.cocked:
            self.th_peak = max(self.th_peak, self.th)
            if (self.th < self.th_peak - CFG["trigDrop"] and self.th < TRIG_MAX_DEG and aiming
                    and now - self.last_fire > TRIG_MIN_GAP_MS):
                self.cocked = False
                self.th_low = self.th
                self.last_fire = now
                return self.aim_at(now - 100)            # aim before the thumb jolt moved the hand
        else:
            self.th_low = min(self.th_low, self.th)
            if self.th > self.th_low + TRIG_REARM_DEG:   # thumb lifted again -> re-armed
                self.cocked = True
                self.th_peak = self.th
        return None

    def aim_at(self, t):
        best = self.aim
        for ht, x, y in self.hist:
            if ht <= t:
                best = (x, y)
        return best

    def visible(self, now):
        return now - self.point_last < 700          # keep the crosshair through short tracking drop-outs

    def armed(self, now):
        """Trigger ready: index finger out and the thumb re-armed (crosshair turns green)."""
        return self.cocked and now - self.point_last < 300
