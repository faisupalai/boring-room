"""Game state and rules: enemies, special unit + hostage, grade papers, scoring, end of game."""
import math
import random
from config import (AIM_ASSIST, TOTAL_ENEMIES, HOSTAGES, HOSTAGE_EVERY, PTS_ENEMY, PTS_GRADE, PTS_HIT, SPAWN_MAX_Y,
                    ROOM_SPOTS, FACES, grade_of, load_json, save_json)


class Obj(dict):
    """dict with attribute access — keeps the per-enemy code short."""
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


class Game:
    def __init__(self, audio, now_fn):
        self.audio = audio
        self.now = now_fn
        self.W = self.H = 1
        self.test_mode = False
        self.room = None                       # (natural_w, natural_h) once the room photo is loaded
        self.st = "menu"                       # menu | ready | count | play | over | clear
        self.t0 = 0
        self.last_n = None
        self.best = int(load_json("br_best", 0) or 0)
        self.spawns = [p for p in load_json("br_spawns_v2", []) if p.get("y", 1) <= SPAWN_MAX_Y]
        self.fx = []
        self.reset()

    # ---------- layout ----------
    def room_on(self):
        return (self.test_mode or self.st == "menu") and self.room is not None

    def room_fit(self):
        iw, ih = self.room or (540, 960)
        k = max(self.W / iw, self.H / ih)
        return k, (self.W - iw * k) / 2, (self.H - ih * k) / 2, iw, ih

    def points(self):
        W, H = self.W, self.H
        if self.spawns:
            return [Obj(x=p["x"] * W, y=p["y"] * H, user=True, real=True) for p in self.spawns]
        if self.room_on():
            k, ox, oy, iw, ih = self.room_fit()
            return [Obj(x=ox + x * iw * k, y=oy + y * ih * k, user=False, real=True) for x, y in ROOM_SPOTS]
        return [Obj(x=x * W, y=y * H, user=False, real=False)              # far band across the room
                for x, y in ((.15, .46), (.33, .43), (.5, .42), (.67, .43), (.85, .46))]

    def size_at(self, y):
        W, H = self.W, self.H
        return min(H * (.11 + .22 * (max(0, y) / H) ** 1.5), min(W, H) * (.32 if W < H else .4))

    # ---------- walking toward the player (perspective) ----------
    def near(self):
        """Feet line and body size when an enemy is right in front of the player."""
        W, H = self.W, self.H
        return H * .95, min(W, H) * (.42 if W > H else .36)

    def new_walker(self, p, z_stop, walk_dur, scale=1.0):
        W = self.W
        near_y, s_near = self.near()
        x0 = p.x + (random.random() - .5) * 30
        x1 = x0 + (W / 2 - x0) * .55 + (random.random() - .5) * W * .25
        s0 = self.size_at(p.y) * .55 * scale
        o = Obj(x0=x0, x1=x1, y0=p.y, s0=s0, s1=s_near * scale, near_y=near_y, z=0.0, z_stop=z_stop,
                walk_dur=walk_dur, t=0.0, alpha=0.0, phase=random.random() * 6)
        self.place(o)
        return o

    @staticmethod
    def place(o):
        k = o.z
        o.x = o.x0 + (o.x1 - o.x0) * k
        o.feet = o.y0 + (o.near_y - o.y0) * k
        o.s = o.s0 * (o.s1 / o.s0) ** k                 # grows like perspective: slow far away, fast up close

    def target(self):
        W, H = self.W, self.H
        if self.st in ("over", "clear"):
            r = min(W, H) * .12
            return (W * .83, H * .62, r) if W > H else (W / 2, H * .78, r)
        return (W / 2, H * .5, min(W, H) * .13)

    def save_spawns(self):
        save_json("br_spawns_v2", self.spawns)

    def add_spawn(self, x, y):
        """Long-press handler. Returns False when the point is too low (where the hand is)."""
        if y > self.H * SPAWN_MAX_Y:
            self.fx_add("text", x, y - 30, 1.2, "ต่ำเกินไป — ตั้งที่ขอบบนของสิ่งของ")
            self.audio.empty()
            return False
        self.spawns.append({"x": x / self.W, "y": y / self.H})
        self.spawns = self.spawns[-8:]
        self.save_spawns()
        self.fx_add("spark", x, y, .4)
        self.audio.beep(990)
        return True

    # ---------- round ----------
    def reset(self):
        pick = list(range(len(FACES)))
        random.shuffle(pick)
        self.score = 0
        self.hits = 0
        self.host_hits = 0
        self.kills = 0
        self.spawned = 0
        self.rescued = 0
        self.host_spawned = 0
        self.host_faces = pick[:HOSTAGES]
        self.saved = []
        self.result = None
        self.next_hostage = HOSTAGE_EVERY
        self.hostage = None
        self.papers = []
        self.enemies = []
        self.fx = []
        self.spawn_t = .8
        self.flash = 0.0

    def fx_add(self, kind, x, y, life, txt=None):
        self.fx.append(Obj(type=kind, x=x, y=y, t=0.0, life=life, txt=txt))

    # ---------- shooting ----------
    def assist(self, x, y):
        """Snap a camera-mode shot onto the nearest enemy / captor if it lands close enough. Never onto a hostage."""
        best, bd = None, 1e9
        pts = []
        for e in self.enemies:
            if e.st in ("walk", "aim"):
                u = e.s / 100
                pts += [(e.x, e.feet - 88 * u, e.s), (e.x, e.feet - 60 * u, e.s)]       # head, chest
        h = self.hostage
        if h and h.st in ("walk", "hold"):
            u, feet, hx, cx = self.host_geom(h)
            pts += [(cx, feet - 97 * u, h.s), (cx + 8 * u, feet - 65 * u, h.s)]       # captor head, chest (away from the hostage)
        for px, py, s in pts:
            d = math.hypot(px - x, py - y)
            if d < max(AIM_ASSIST * min(self.W, self.H), s * .45) and d < bd:
                best, bd = (px, py), d
        return best or (x, y)

    def trigger(self, x, y, muzzle=None, assist=False):
        now = self.now()
        a = self.audio
        if self.st in ("ready", "over", "clear"):
            tx, ty, tr = self.target()
            self.fx_add("spark", x, y, .25)
            if self.st in ("over", "clear") and self.result and now - self.result["t0"] < 2300:
                return
            if math.hypot(x - tx, y - ty) < tr:
                self.reset()
                self.st = "count"
                self.t0 = now
                self.last_n = None
                a.beep(520)
            else:
                a.empty()
            return
        if self.st != "play":
            return
        if assist:
            x, y = self.assist(x, y)
        a.shot()                                          # unlimited ammo
        self.fx_add("spark", x, y, .3)
        if muzzle:
            self.fx_add("muzzle", muzzle[0], muzzle[1], .08)
        # nearest first: an enemy standing in front of the hostage takes the bullet, not the hostage behind it
        targets = [e for e in self.enemies if e.st in ("walk", "aim")]
        h = self.hostage
        if h and h.st in ("walk", "hold"):
            targets.append(h)
        for e in sorted(targets, key=lambda o: -o.z):
            if e is h:
                if self.shoot_hostage_group(x, y):
                    return
                continue
            u = e.s / 100
            feet = e.feet
            head = math.hypot(x - e.x, y - (feet - 88 * u)) < 13 * u
            body = abs(x - e.x) < 25 * u and feet - 82 * u < y < feet
            if head or body:
                e.hp -= 2 if head else 1
                if e.hp <= 0:
                    e.st, e.t = "dead", 0.0
                    self.kills += 1
                    self.score += PTS_ENEMY
                    self.fx_add("text", e.x, feet - 100 * u, .8, ("HEADSHOT +" if head else "+") + str(PTS_ENEMY))
                    a.kill()
                else:
                    e.hit = .15
                    self.fx_add("text", e.x, feet - 100 * u, .5, "ARMOR")
                break

    def player_hit(self):
        self.hits += 1
        self.flash = 1.0
        self.audio.hurt()
        self.fx_add("text", self.W / 2, self.H * .42, 1, f"โดนยิง! −{PTS_HIT}")
        self.penalty()

    def penalty(self):                                    # −5; reaching 0 = lose with F
        self.score = max(0, self.score - PTS_HIT)
        if self.score <= 0 and self.st == "play":
            self.end("over", "คะแนนหมด")

    # ---------- spawning ----------
    def spawn(self):
        # start at a point nobody has just left from (avoid two enemies stacked at the start)
        busy = [e.pi for e in self.enemies if e.z < .3] + ([self.hostage.pi] if self.hostage and self.hostage.z < .3 else [])
        pts = self.points()
        free = [i for i in range(len(pts)) if i not in busy]
        if not free:
            return
        pi = random.choice(free)
        armored = self.kills > 4 and random.random() < .25
        walk = max(2.2, 4.6 - self.kills * .05) + random.random()
        e = self.new_walker(pts[pi], z_stop=.78 + random.random() * .17, walk_dur=walk)
        e.update(pi=pi, hp=2 if armored else 1, armored=armored, st="walk", aimT=0.0,
                 aimDur=max(1.0, 1.8 - self.kills * .02) + random.random() * .4, hit=0.0)
        self.enemies.append(e)
        self.spawned += 1

    def spawn_hostage(self):
        busy = [e.pi for e in self.enemies if e.z < .3]
        pts = self.points()
        free = [i for i in range(len(pts)) if i not in busy] or list(range(len(pts)))
        pi = min(free, key=lambda i: abs(pts[i].x - self.W / 2))       # most central start point
        h = self.new_walker(pts[pi], z_stop=.55, walk_dur=3.2, scale=1.05)
        h.update(pi=pi, face=self.host_faces[self.host_spawned], slot=self.host_spawned, st="walk",
                 hp=3, hit=0.0, ouch=0.0, aimT=0.0, aimDur=2.6, capT=0.0)
        self.hostage = h
        self.host_spawned += 1
        self.spawned += 1
        self.fx_add("banner", self.W / 2, self.H * .22, 1.6, "หน่วยพิเศษจับตัวประกัน! — ยิงคนร้าย ห้ามยิงตัวประกัน")
        return True

    @staticmethod
    def host_geom(h):
        s = h.s
        return s / 100, h.feet, h.x - .26 * s, h.x + .24 * s   # u, feet, hostage x, captor x

    def shoot_hostage_group(self, x, y):
        h = self.hostage
        if not h or h.st not in ("walk", "hold"):
            return False
        u, feet, hx, cx = self.host_geom(h)
        fw, fh = 34 * u, 40 * u
        on_hostage = (abs(x - hx) < 24 * u and feet - 80 * u < y < feet) or \
                     (abs(x - hx) < fw / 2 and feet - 80 * u - fh < y <= feet - 80 * u)
        if on_hostage:
            h.ouch = .6
            self.host_hits += 1
            self.flash = 1.0
            self.audio.hurt()
            self.penalty()
            self.fx_add("text", hx, feet - 130 * u, 1.2, f"ห้ามยิงตัวประกัน! −{PTS_HIT}")
            return True
        head = math.hypot(x - cx, y - (feet - 97 * u)) < 14 * u
        body = abs(x - cx) < 27 * u and feet - 88 * u < y < feet
        if not head and not body:
            return False
        h.hp -= 2 if head else 1
        h.hit = .15
        if h.hp > 0:
            self.fx_add("text", cx, feet - 120 * u, .5, "ARMOR")
            return True
        # captor down -> hostage freed, drops a grade paper
        self.kills += 1
        self.score += PTS_ENEMY
        self.audio.kill()
        self.fx_add("text", cx, feet - 120 * u, .8, ("HEADSHOT +" if head else "+") + str(PTS_ENEMY))
        h.st, h.t, h.capT = "freed", 0.0, 0.0
        self.papers.append(Obj(x=hx, y=feet - 60 * u, floor=feet - 6, t=0.0, s=h.s, st="fall", slot=h.slot,
                               cx=hx, cy=feet - 60 * u, rot=0.0))
        return True

    # ---------- per-frame ----------
    def update_hostage(self, dt):
        h = self.hostage
        if not h:
            return
        h.t += dt
        h.hit = max(0, h.hit - dt)
        h.ouch = max(0, h.ouch - dt)
        h.alpha = min(1, h.t / .3) if h.st != "out" else max(0, 1 - h.t / .4)
        if h.st == "walk":
            h.z = min(h.z_stop, h.z + dt / h.walk_dur)
            self.place(h)
            if h.z >= h.z_stop:
                h.st, h.aimT = "hold", 0.0
        elif h.st == "hold":
            h.aimT += dt
            if h.aimT >= h.aimDur:
                self.audio.efire()
                u, feet, hx, cx = self.host_geom(h)
                self.fx_add("eflash", cx + 20 * u, feet - 66 * u, .12)
                self.player_hit()
                h.aimT, h.aimDur = 0.0, 2.3
        elif h.st == "freed":
            h.capT += dt
            if h.t > 2.2:
                h.st, h.t = "out", 0.0
        elif h.st == "out":
            if h.alpha <= 0:
                self.hostage = None

    def update_papers(self, dt):
        sx, sy = self.W - 60, 60                          # papers fly to the score
        for p in self.papers:
            p.t += dt
            if p.st == "fall":
                k = min(1, p.t / 1.1)
                p.cy = p.y + (p.floor - p.y) * k
                p.cx = p.x + math.sin(p.t * 7) * p.s * .12 * (1 - k)
                p.rot = math.sin(p.t * 6) * .5 * (1 - k)
                if p.t > 1.5:
                    p.st, p.t, p.fx0, p.fy0 = "fly", 0.0, p.cx, p.cy
            elif p.st == "fly":
                k = min(1, p.t / .45)
                e = k * k
                p.cx = p.fx0 + (sx - p.fx0) * e
                p.cy = p.fy0 + (sy - p.fy0) * e
                p.rot = k * 3
                if k >= 1:
                    p.st = "done"
                    self.score += PTS_GRADE
                    self.rescued += 1
                    self.saved.append(p.slot)
                    self.audio.reload()
                    self.audio.beep(1320)
                    self.fx_add("text", self.W / 2, self.H * .3, 1.4, f"ได้เกรด A! +{PTS_GRADE}")
        self.papers = [p for p in self.papers if p.st != "done"]

    def update(self, dt, now):
        self.flash = max(0, self.flash - dt * 2)
        for f in self.fx:
            f.t += dt
        self.fx = [f for f in self.fx if f.t < f.life]
        if self.st == "count" and now - self.t0 > 3600:
            self.st = "play"
        if self.st != "play":
            return
        alive = sum(1 for e in self.enemies if e.st != "dead")
        max_c = min(4, 2 + self.kills // 6)
        if not self.hostage and self.host_spawned < HOSTAGES and self.spawned >= self.next_hostage and self.spawn_hostage():
            self.next_hostage += HOSTAGE_EVERY
        cap = max(1, max_c - 1) if self.hostage else max_c
        budget = self.spawned + (HOSTAGES - self.host_spawned) < TOTAL_ENEMIES      # keep room for the special units
        self.spawn_t -= dt
        if self.spawn_t <= 0 and alive < cap and budget:
            self.spawn()
            self.spawn_t = .6 + random.random() * 1.1
        self.update_hostage(dt)
        if self.st != "play":
            return
        self.update_papers(dt)
        for e in self.enemies:
            e.t += dt
            e.hit = max(0, e.hit - dt)
            if e.st == "walk":
                e.alpha = min(1, e.t / .3)
                e.z = min(e.z_stop, e.z + dt / e.walk_dur)
                self.place(e)
                if e.z >= e.z_stop:
                    e.st, e.aimT = "aim", 0.0
            elif e.st == "aim":
                e.aimT += dt
                if e.aimT >= e.aimDur:
                    self.audio.efire()
                    self.fx_add("eflash", e.x, e.feet - .64 * e.s, .12)
                    self.player_hit()
                    if self.st != "play":
                        return
                    e.st, e.t = "out", 0.0                # fired once, then backs off
            elif e.st == "out":
                e.alpha = max(0, 1 - e.t / .35)
        self.enemies = [e for e in self.enemies
                        if not (e.st == "out" and e.alpha <= 0) and not (e.st == "dead" and e.t > .6)]
        if self.spawned >= TOTAL_ENEMIES and not self.enemies and not self.hostage and not self.papers:
            self.end("clear", "จบด่าน")

    def end(self, st, msg):
        lost = st == "over"
        self.result = dict(kills=self.kills, rescued=self.rescued, hits=self.hits, host_hits=self.host_hits,
                           score=self.score, grade="F" if lost else grade_of(self.score), lost=lost, msg=msg,
                           t0=self.now(), stamped=False, ticks=0)
        self.st = st
        self.enemies, self.hostage, self.papers = [], None, []
        if self.score > self.best:
            self.best = self.score
            save_json("br_best", self.best)
