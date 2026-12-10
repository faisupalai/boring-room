"""All drawing on the 2D canvas (enemies, hostage, papers, HUD, report card, crosshair)."""
import math
import random
from js import document, window
from pyodide.ffi import to_js
from config import TOTAL_ENEMIES, HOSTAGES, PTS_ENEMY, PTS_GRADE, PTS_HIT, GRADE_STYLE, CFG

TAU = math.pi * 2
RUSSO = "'Russo One',sans-serif"
SKEL = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [5, 9, 10, 11, 12], [9, 13, 14, 15, 16], [13, 17, 18, 19, 20], [0, 17]]


class Renderer:
    def __init__(self, canvas, game, hand, faces, room):
        self.cv = canvas
        self.ctx = canvas.getContext("2d")
        self.g, self.hand, self.faces, self.room = game, hand, faces, room
        self.stamp_cache = None
        c = self.ctx
        # cache hot canvas methods (fewer Python->JS lookups per frame)
        self.beginPath, self.arc, self.fill, self.stroke = c.beginPath, c.arc, c.fill, c.stroke
        self.fillRect, self.roundRect, self.moveTo, self.lineTo = c.fillRect, c.roundRect, c.moveTo, c.lineTo
        self.save, self.restore, self.translate, self.rotate = c.save, c.restore, c.translate, c.rotate
        self.fillText, self.strokeText, self.rect, self.clip = c.fillText, c.strokeText, c.rect, c.clip

    # ---------- primitives ----------
    def rr(self, x, y, w, h, r):
        self.beginPath(); self.roundRect(x, y, w, h, r); self.fill()

    def circ(self, x, y, r):
        self.beginPath(); self.arc(x, y, r, 0, TAU); self.fill()

    def label(self, t, x, y, size=17, col="#fff", align="center"):
        c = self.ctx
        c.font = f"700 {size}px Sarabun,sans-serif"; c.textAlign = align; c.lineWidth = 4; c.strokeStyle = "rgba(0,0,0,.8)"
        self.strokeText(t, x, y); c.fillStyle = col; self.fillText(t, x, y)

    def big_text(self, t, y, size, col):
        c = self.ctx
        c.font = f"{size}px {RUSSO}"; c.textAlign = "center"; c.lineWidth = size * .12; c.strokeStyle = "#000"
        self.strokeText(t, self.g.W / 2, y); c.fillStyle = col; self.fillText(t, self.g.W / 2, y)

    # ---------- actors ----------
    def soldier(self, e, now):
        c, u = self.ctx, e.s / 100
        feet = e.feet
        self.save()
        c.globalAlpha = e.alpha if e.alpha is not None else 1
        if e.st == "dead":
            c.globalAlpha = max(0, 1 - e.t / .6)
            self.translate(e.x, feet); self.rotate(-e.t * 1.4); self.translate(-e.x, -feet + e.t * 40 * u)
        walking = e.st == "walk"
        step = math.sin(e.phase + e.t * 9) if walking else 0.0          # stride
        c.fillStyle = "rgba(0,0,0,.28)"                                   # ground shadow
        self.beginPath(); c.ellipse(e.x, feet, 26 * u, 6 * u, 0, 0, TAU); self.fill()
        self.translate(e.x, feet - abs(step) * 3 * u)                     # body bob while walking
        hue, sat = (205, 14) if e.armored else (26, 88)
        L = 85 if e.hit > 0 else (46 if e.armored else 52)
        rr = self.rr
        c.fillStyle = f"hsl({hue} {sat}% {L - 14}%)"                     # legs swing opposite ways
        rr(-19 * u, -46 * u, 15 * u, 46 * u - step * 6 * u, 5 * u); rr(4 * u, -46 * u, 15 * u, 46 * u + step * 6 * u, 5 * u)
        c.fillStyle = f"hsl({hue} {sat}% {L}%)"; rr(-25 * u, -82 * u, 50 * u, 42 * u, 11 * u)
        c.fillStyle = f"hsl({hue} {sat}% {L + 12}%)"; rr(-25 * u, -82 * u, 50 * u, 8 * u, 6 * u)   # light edge
        c.fillStyle = "#2a3238" if e.armored else "rgba(40,30,20,.45)"; rr(-17 * u, -77 * u, 34 * u, 26 * u, 6 * u)
        c.fillStyle = f"hsl({hue} {sat}% {L - 6}%)"; rr(-33 * u, -78 * u, 12 * u, 30 * u, 6 * u); rr(21 * u, -78 * u, 12 * u, 30 * u, 6 * u)
        c.fillStyle = "#d9a77c"; self.circ(0, -89 * u, 11 * u)
        c.fillStyle = "#1d2328" if e.armored else f"hsl({hue} 30% 22%)"
        self.beginPath(); self.arc(0, -91 * u, 13 * u, math.pi, 0); self.fill(); rr(-14 * u, -93 * u, 28 * u, 5 * u, 2 * u)
        c.fillStyle = "#111"; rr(-5 * u, -63 * u, 10 * u, 4 * u, 2 * u)
        c.fillStyle = "#1a1a1a"; rr(-8 * u, -72 * u, 16 * u, 16 * u, 3 * u); c.fillStyle = "#000"; self.circ(0, -64 * u, 4.5 * u)  # gun at you
        self.restore()
        if e.st == "aim":                                                    # danger ring, Time-Crisis style
            p = e.aimT / e.aimDur
            R, cx, cy = e.s * (.75 - .5 * p), e.x, feet - 64 * u
            c.lineWidth = max(3, e.s * .03); c.strokeStyle = "#ff2a2a" if p > .7 else "#ffd21f"
            self.beginPath(); self.arc(cx, cy, R, 0, TAU); self.stroke()
            if p > .7:
                c.globalAlpha = .25 + .25 * math.sin(now / 40); c.fillStyle = "#ff2a2a"; self.circ(cx, cy, R); c.globalAlpha = 1

    def hostage_group(self, h, now):
        c, rr = self.ctx, self.rr
        u, feet, hx, cx = self.g.host_geom(h)
        self.save(); c.globalAlpha = h.alpha if h.alpha is not None else 1
        bob = abs(math.sin(h.phase + h.t * 8)) * 3 * u if h.st == "walk" else 0
        c.fillStyle = "rgba(0,0,0,.28)"
        self.beginPath(); c.ellipse((hx + cx) / 2, feet, 48 * u, 7 * u, 0, 0, TAU); self.fill()
        self.translate(0, -bob)
        # captor (special unit) — behind, taller, dark armour + red visor
        if h.st != "freed" or h.capT < .6:
            self.save()
            if h.st == "freed":
                k = h.capT / .6
                c.globalAlpha = 1 - k; self.translate(cx, feet); self.rotate(k * 1.2); self.translate(-cx, -feet + k * 40 * u)
            self.translate(cx, feet)
            L = 70 if h.hit > 0 else 16
            c.fillStyle = f"hsl(220 18% {L - 4}%)"; rr(-20 * u, -48 * u, 16 * u, 48 * u, 5 * u); rr(4 * u, -48 * u, 16 * u, 48 * u, 5 * u)
            c.fillStyle = f"hsl(220 18% {L + 6}%)"; rr(-27 * u, -88 * u, 54 * u, 46 * u, 11 * u)
            c.fillStyle = f"hsl(220 18% {L + 16}%)"; rr(-27 * u, -88 * u, 54 * u, 8 * u, 6 * u)
            c.fillStyle = "#d23b2e"; rr(-20 * u, -80 * u, 40 * u, 7 * u, 3 * u)                # red unit stripe
            c.fillStyle = f"hsl(220 18% {L + 2}%)"; rr(21 * u, -84 * u, 13 * u, 32 * u, 6 * u)
            c.fillStyle = f"hsl(220 18% {L + 10}%)"; self.circ(0, -97 * u, 13 * u)             # helmet head
            c.fillStyle = "#ff3b2f"; rr(-11 * u, -101 * u, 22 * u, 7 * u, 3 * u)              # visor
            c.fillStyle = "#1a1a1a"; rr(24 * u, -74 * u, 16 * u, 14 * u, 3 * u); c.fillStyle = "#000"; self.circ(32 * u, -67 * u, 4.5 * u)
            self.restore()
        # hostage — in front: shirt, tie, rope, real face
        self.save(); self.translate(hx, feet)
        if h.ouch > 0:
            self.translate(math.sin(now / 25) * 3 * u, 0)
        c.fillStyle = "#2d3540"; rr(-18 * u, -44 * u, 15 * u, 44 * u, 5 * u); rr(3 * u, -44 * u, 15 * u, 44 * u, 5 * u)
        c.fillStyle = "#f4f6f8"; rr(-24 * u, -80 * u, 48 * u, 40 * u, 11 * u)
        c.fillStyle = "#2f5d9e"; self.beginPath(); self.moveTo(0, -78 * u); self.lineTo(-4 * u, -70 * u); self.lineTo(0, -50 * u); self.lineTo(4 * u, -70 * u); self.fill()
        held = h.st not in ("freed", "out")
        if held:
            c.fillStyle = "#a5752f"; rr(-26 * u, -62 * u, 52 * u, 6 * u, 3 * u); rr(-26 * u, -54 * u, 52 * u, 6 * u, 3 * u)   # rope
            c.fillStyle = "hsl(220 18% 22%)"; rr(-6 * u, -76 * u, 40 * u, 11 * u, 5 * u)                                   # captor's arm
        else:
            c.fillStyle = "#f4f6f8"; self.save(); self.translate(-26 * u, -76 * u); self.rotate(-.9 + math.sin(now / 120) * .35)
            rr(-5 * u, -30 * u, 10 * u, 32 * u, 5 * u); self.restore()                                                       # waving
        im = self.faces[h.face]
        fh = 40 * u
        if im.complete and im.naturalWidth:
            fw = fh * im.naturalWidth / im.naturalHeight
            c.drawImage(im, -fw / 2, -80 * u - fh + 3 * u, fw, fh)
        else:
            c.fillStyle = "#d9a77c"; self.circ(0, -98 * u, 15 * u)
        self.restore(); self.restore()
        if h.st == "hold":
            p = h.aimT / h.aimDur
            R = h.s * (.7 - .45 * p)
            c.lineWidth = max(3, h.s * .03); c.strokeStyle = "#ff2a2a" if p > .7 else "#ffd21f"
            self.beginPath(); self.arc(cx, feet - 70 * u, R, 0, TAU); self.stroke()
            self.label("HELP!", hx, feet - 128 * u, max(14, 14 * u), "#5dd2ff")
        if h.st == "freed":
            self.label("ขอบคุณครับ!", hx, feet - 128 * u, max(15, 15 * u), "#5dff7a")

    def grade_paper(self, p):
        c = self.ctx
        w = p.s * .34
        hgt = w * 1.3
        self.save(); self.translate(p.cx, p.cy); self.rotate(p.rot or 0)
        c.fillStyle = "rgba(0,0,0,.25)"; self.fillRect(-w / 2 + 3, -hgt / 2 + 4, w, hgt)
        c.fillStyle = "#ffffff"; self.fillRect(-w / 2, -hgt / 2, w, hgt)
        c.strokeStyle = "#b9c6d3"; c.lineWidth = 1.5
        for i in range(1, 6):
            yy = -hgt / 2 + hgt * i / 7 + hgt * .08
            self.beginPath(); self.moveTo(-w * .38, yy); self.lineTo(w * .38, yy); self.stroke()
        c.strokeStyle = "#e8322b"; c.lineWidth = max(2, w * .05)
        self.beginPath(); self.arc(w * .12, -hgt * .08, w * .3, 0, TAU); self.stroke()
        c.fillStyle = "#e8322b"; c.font = f"{round(w * .48)}px {RUSSO}"; c.textAlign = "center"; c.textBaseline = "middle"
        self.fillText("A", w * .12, -hgt * .06); c.textBaseline = "alphabetic"
        self.restore()
        if p.st == "fall":
            self.label(f"+{PTS_GRADE}", p.cx, p.cy - hgt * .7, 18, "#ffd21f")

    # ---------- UI ----------
    def crosshair(self, x, y, armed):
        c = self.ctx
        c.strokeStyle = "#5dff7a" if armed else "#ffffff"; c.lineWidth = 3; c.shadowColor = "#000"; c.shadowBlur = 6
        self.beginPath(); self.arc(x, y, 18, 0, TAU)
        for a, b in (((x - 30, y), (x - 10, y)), ((x + 10, y), (x + 30, y)), ((x, y - 30), (x, y - 10)), ((x, y + 10), (x, y + 30))):
            self.moveTo(*a); self.lineTo(*b)
        self.stroke(); c.shadowBlur = 0

    def start_target(self, text, now):
        c = self.ctx
        tx, ty, tr = self.g.target()
        k = 1 + .04 * math.sin(now / 200)
        for i in range(4, 0, -1):
            c.fillStyle = "#e8322b" if i % 2 else "#ffffff"; self.circ(tx, ty, tr * i / 4 * k)
        fs = round(tr * .42)
        c.font = f"{fs}px {RUSSO}"; c.textAlign = "center"; c.lineWidth = fs * .12; c.strokeStyle = "#000"
        self.strokeText(text, tx, ty + tr * .17); c.fillStyle = "#ffd21f"; self.fillText(text, tx, ty + tr * .17)

    def hud(self):
        c, g = self.ctx, self.g
        W, H = g.W, g.H
        u = min(W, H) / 400
        n = str(min(g.spawned, TOTAL_ENEMIES)).rjust(2, "0")               # enemy counter (game ends at 50)
        c.textAlign = "right"; c.font = f"{30 * u}px {RUSSO}"; c.lineWidth = 5; c.strokeStyle = "#06203a"
        self.strokeText(n, W / 2 + 4 * u, H - 22 * u); c.fillStyle = "#3fa9ff"; self.fillText(n, W / 2 + 4 * u, H - 22 * u)
        c.textAlign = "left"; c.font = f"{17 * u}px {RUSSO}"
        self.strokeText(f"/{TOTAL_ENEMIES}", W / 2 + 6 * u, H - 22 * u); self.fillText(f"/{TOTAL_ENEMIES}", W / 2 + 6 * u, H - 22 * u)
        self.label("ศัตรู", W / 2, H - 58 * u, 11 * u, "#bfe3ff")
        self.label(f"SCORE {g.score}", W - 14 * u, 74, 18 * u * .9, "#fff", "right")

    def skeleton(self):
        P = self.hand.pts
        if not P:
            return
        c = self.ctx
        c.strokeStyle = "rgba(93,255,122,.8)"; c.lineWidth = 2
        for chain in SKEL:
            self.beginPath()
            for k, i in enumerate(chain):
                (self.lineTo if k else self.moveTo)(P[i][0], P[i][1])
            self.stroke()

    def background(self):
        c, g = self.ctx, self.g
        if g.room_on() and self.room.complete:
            k, ox, oy, iw, ih = g.room_fit()
            c.drawImage(self.room, ox, oy, iw * k, ih * k)
            return
        grd = c.createLinearGradient(0, 0, 0, g.H)
        grd.addColorStop(0, "#3a4752"); grd.addColorStop(.55, "#232c33"); grd.addColorStop(1, "#4b4f52")
        c.fillStyle = grd; self.fillRect(0, 0, g.W, g.H)
        c.fillStyle = "rgba(255,255,255,.05)"
        for x in range(0, int(g.W), 60):
            self.fillRect(x, 0, 3, g.H * .55)

    # ---------- report card ----------
    def stamp_canvas(self, grade, col, gr, b):
        key = (grade, col, round(gr))
        if self.stamp_cache and self.stamp_cache[0] == key:
            return self.stamp_cache[1]
        dpr = min(2, window.devicePixelRatio or 1)
        size = math.ceil(gr * 2.1)
        cv = document.createElement("canvas")
        cv.width = cv.height = int(size * dpr)
        x = cv.getContext("2d"); x.scale(dpr, dpr); x.translate(size / 2, size / 2)
        x.strokeStyle = col; x.fillStyle = col
        x.lineWidth = b * .45; x.beginPath(); x.arc(0, 0, gr * .95, 0, TAU); x.stroke()
        x.lineWidth = b * .18; x.beginPath(); x.arc(0, 0, gr * .78, 0, TAU); x.stroke()
        x.font = f"{gr * (.95 if len(grade) > 1 else 1.25)}px {RUSSO}"; x.textAlign = "center"; x.textBaseline = "middle"
        x.fillText(grade, 0, gr * .05)
        x.globalCompositeOperation = "destination-out"                       # worn-ink speckle (only on the stamp)
        for i in range(70):
            a = i * 2.399
            r = gr * .97 * math.sqrt((i * .6180339) % 1)
            x.beginPath(); x.arc(math.cos(a) * r, math.sin(a) * r, b * .07 * (1 + i % 3), 0, TAU); x.fill()
        self.stamp_cache = (key, (cv, dpr))
        return cv, dpr

    def report_card(self, now):
        g, c = self.g, self.ctx
        R = g.result
        if not R:
            return False
        W, H = g.W, g.H
        t = (now - R["t0"]) / 1000
        port = W <= H
        top = 60                                                             # below the camera / settings buttons
        cw = min(W * .88, 440, (H * .58) / 1.25) if port else min(W * .5, (H - 24) / 1.25, 460)
        ch = cw * 1.25
        cx, cy = (W / 2, top + ch / 2) if port else (W * .38, H / 2)
        k0 = min(1, t / .4)
        ease = 1 - (1 - k0) ** 3
        b = cw / 22
        BG_ALPHA, PAPER_ALPHA = .5, .85                                       # black backdrop 50%, paper 85% opacity
        c.fillStyle = f"rgba(0,0,0,{BG_ALPHA * ease})"; self.fillRect(0, 0, W, H)
        self.save(); self.translate(cx, cy + (1 - ease) * H * .6); self.rotate(-.025)
        self.save(); c.globalAlpha = PAPER_ALPHA
        c.shadowColor = "rgba(0,0,0,.35)"; c.shadowBlur = 18; c.shadowOffsetX = 6; c.shadowOffsetY = 8
        c.fillStyle = "#fdfbf4"; self.fillRect(-cw / 2, -ch / 2, cw, ch)
        c.shadowColor = "transparent"
        c.fillStyle = "#1c3d6e"; self.fillRect(-cw / 2, -ch / 2, cw, b * 4.2)
        self.restore()
        c.textAlign = "center"; c.fillStyle = "#fff"
        c.font = f"700 {b * 1.25}px Sarabun,sans-serif"; self.fillText("ใบแสดงผลการเรียน", 0, -ch / 2 + b * 1.9)
        c.font = f"{b * .85}px {RUSSO}"; self.fillText("BORING ROOM ACADEMY", 0, -ch / 2 + b * 3.3)
        # rows count up from 0.5 s to 1.5 s
        cc = max(0, min(1, (t - .5) / 1))
        kills, res, sc = round(R["kills"] * cc), round(R["rescued"] * cc), round(R["score"] * cc)
        hits, hh = round(R["hits"] * cc), round(R["host_hits"] * cc)
        if 0 < cc < 1 and int(now / 70) != R["ticks"]:
            R["ticks"] = int(now / 70); g.audio.tick()
        rows = [("ศัตรูที่ยิงได้", f"{kills}/{TOTAL_ENEMIES}", f"+{kills * PTS_ENEMY}"),
                ("ตัวประกันที่ช่วยได้", f"{res}/{HOSTAGES}", f"+{res * PTS_GRADE}"),
                ("โดนยิง", f"{hits} ครั้ง", f"−{hits * PTS_HIT}" if hits else "0"),
                ("ยิงโดนตัวประกัน", f"{hh} ครั้ง", f"−{hh * PTS_HIT}" if hh else "0")]
        y = -ch / 2 + b * 6.6
        c.font = f"700 {b * .95}px Sarabun,sans-serif"
        for a, m, pts in rows:
            c.fillStyle = "#28323c"; c.textAlign = "left"; self.fillText(a, -cw / 2 + b * 1.4, y)
            c.textAlign = "center"; self.fillText(m, cw * .1, y)
            c.textAlign = "right"; c.fillStyle = "#c62d2d" if pts.startswith("−") else "#1c3d6e"; self.fillText(pts, cw / 2 - b * 1.4, y)
            c.strokeStyle = "#d5dbe2"; c.lineWidth = 1
            self.beginPath(); self.moveTo(-cw / 2 + b * 1.4, y + b * .7); self.lineTo(cw / 2 - b * 1.4, y + b * .7); self.stroke()
            y += b * 2
        y += b * .8
        c.textAlign = "left"; c.fillStyle = "#28323c"; c.font = f"700 {b * 1.05}px Sarabun,sans-serif"
        self.fillText("คะแนนรวม", -cw / 2 + b * 1.4, y)
        c.font = f"{b * 3}px {RUSSO}"; c.fillStyle = "#1c3d6e"; self.fillText(str(sc), -cw / 2 + b * 1.4, y + b * 3.2)
        gx, gy, gr = cw * .24, y + b * 3.1, b * 4.0                          # grade box
        c.strokeStyle = "#b8c2cc"; c.setLineDash(to_js([b * .4, b * .3])); c.lineWidth = 2
        c.strokeRect(gx - gr, gy - gr, gr * 2, gr * 2); c.setLineDash(to_js([]))
        c.fillStyle = "#8a97a3"; c.font = f"700 {b * .8}px Sarabun,sans-serif"; c.textAlign = "center"
        self.fillText("เกรด", gx, gy - gr - b * .4)
        st = t - 1.75                                                         # stamp lands at 1.75 s
        if st > 0:
            if not R["stamped"]:
                R["stamped"] = True; g.audio.stamp()
            col, note = GRADE_STYLE.get(R["grade"], GRADE_STYLE["F"])
            if R["lost"]:
                note = "คะแนนหมด — แพ้! ลองใหม่อีกครั้ง"
            k = min(1, st / .22)
            sc2 = 1 + 2.2 * (1 - k) ** 2
            S, dpr = self.stamp_canvas(R["grade"], col, gr, b)
            self.save(); self.translate(gx, gy); self.rotate(-.24 + (1 - k) * .5); c.scale(sc2, sc2)
            c.globalAlpha = min(1, k * 1.4) * .9
            c.drawImage(S, -S.width / 2 / dpr, -S.height / 2 / dpr, S.width / dpr, S.height / dpr)
            self.restore()
            if k >= 1:
                c.fillStyle = col; c.font = f"700 {b * .95}px Sarabun,sans-serif"; c.textAlign = "center"
                self.fillText(note, 0, ch / 2 - b * 1.3)
        self.restore()
        if 0 < st < .25:                                                      # stamp thud shakes the screen
            a = (1 - st / .25) * 8
            self.cv.style.transform = f"translate({(random.random() - .5) * a}px,{(random.random() - .5) * a}px)"
        elif self.cv.style.transform:
            self.cv.style.transform = ""
        return t > 2.3

    # ---------- frame ----------
    def draw(self, now, debug_el):
        g, c, hand = self.g, self.ctx, self.hand
        W, H = g.W, g.H
        c.clearRect(0, 0, W, H)
        if g.test_mode:
            self.background()
        if g.st == "menu":
            return
        pts = g.points()
        if g.st == "ready":
            for p in pts:
                if p.user:
                    c.strokeStyle = "#ffd21f"; c.lineWidth = 3
                    self.beginPath(); self.moveTo(p.x - 30, p.y); self.lineTo(p.x + 30, p.y); self.stroke()
                    c.fillStyle = "#ffd21f"; self.circ(p.x, p.y, 5)
        if g.st in ("play", "count"):
            items = [(e.z, "e", e) for e in g.enemies]                    # far ones first, near ones on top
            if g.hostage:
                items.append((g.hostage.z, "h", g.hostage))
            items.sort(key=lambda it: it[0])
            for _, kind, o in items:
                if kind == "e":
                    self.soldier(o, now)
                else:
                    self.hostage_group(o, now)
            for p in g.papers:
                self.grade_paper(p)
        for f in g.fx:
            k = f.t / f.life
            if f.type == "spark":
                c.strokeStyle = f"rgba(255,230,120,{1 - k})"; c.lineWidth = 3
                for i in range(8):
                    a = i * math.pi / 4
                    r1, r2 = 6 + 30 * k, 14 + 40 * k
                    self.beginPath(); self.moveTo(f.x + math.cos(a) * r1, f.y + math.sin(a) * r1)
                    self.lineTo(f.x + math.cos(a) * r2, f.y + math.sin(a) * r2); self.stroke()
            elif f.type in ("muzzle", "eflash"):
                c.fillStyle = f"rgba(255,{120 if f.type == 'eflash' else 220},60,{1 - k})"
                self.circ(f.x, f.y, (40 if f.type == "eflash" else 30) * (1 - k * .5))
            elif f.type == "text":
                t = f.txt
                col = "#ffd21f" if t.startswith(("HEAD", "ได้เกรด")) else "#ff5a3a" if t.startswith("ห้าม") else "#fff"
                self.label(t, f.x, f.y - 40 * k, 22, col)
            elif f.type == "banner":
                c.globalAlpha = (1 - k) * 5 if k > .8 else 1
                c.fillStyle = "rgba(160,20,20,.85)"; self.fillRect(0, f.y - 28, W, 44)
                self.label(f.txt, W / 2, f.y + 2, min(22, W / 24), "#fff"); c.globalAlpha = 1
        if g.flash > 0:
            c.fillStyle = f"rgba(255,0,0,{g.flash * .45})"; self.fillRect(0, 0, W, H)
        if g.st == "ready":
            self.start_target("START", now)
            narrow = W < 600
            fz = max(13, min(20, W / 24))
            if narrow:
                self.label("ห้องนี้น่าเบื่อเกินไป!", W / 2, H * .12, fz + 2, "#fff")
                self.label("ทำมือรูปปืน → เล็งเป้า → กดนิ้วโป้งลง", W / 2, H * .12 + fz * 1.6, fz, "#fff")
            else:
                self.label("ห้องนี้น่าเบื่อเกินไป — ทำมือรูปปืน → เล็งเป้า → กดนิ้วโป้งลง", W / 2, H * .14, 20, "#fff")
            n = len(g.spawns)
            if n:
                msg = f"จุดเกิดศัตรู {n} จุด · กดค้างเพื่อเพิ่ม" if narrow else f'ตั้งจุดที่ศัตรูเดินออกมาแล้ว {n} จุด (กดค้างเพื่อเพิ่ม · ล้างได้ที่ปุ่ม "ล้างจุดเกิด")'
            else:
                msg = "กดค้างตรงทางที่ศัตรูจะเดินออกมา" if narrow else "กดค้างตรงทางที่ศัตรูจะเดินออกมา เช่น ประตู หลังโต๊ะ (ไม่ตั้งก็เล่นได้)"
            self.label(msg, W / 2, H * .12 + fz * 3.1 if narrow else H * .14 + 26, fz - 2 if narrow else 15, "#ffd27f")
            if g.best:
                self.label(f"TOP SCORE {g.best}", W / 2, H * .8, 16, "#3fa9ff")
        if g.st == "count":
            e = (now - g.t0) / 1000
            n = 3 - int(e // .9)
            if n > 0:
                k = (e % .9) / .9
                self.big_text(str(n), H * .5 + 40, min(W, H) * (.38 - .12 * k), "#ffd21f")
                if g.last_n != n:
                    g.last_n = n; g.audio.beep(660)
            else:
                self.big_text("START!", H * .5 + 30, min(W, H) * .2, "#5dff7a")
                if g.last_n != 0:
                    g.last_n = 0; g.audio.beep(1100)
        if g.st in ("over", "clear"):
            if self.report_card(now):
                self.start_target("AGAIN", now)
                tx, ty, tr = g.target()
                self.label("ยิงเป้าเพื่อเล่นใหม่", tx, ty + tr + 26, 16, "#fff")
                if g.best:
                    self.label(f"TOP SCORE {g.best}", tx, ty - tr - 14, 15, "#3fa9ff")
        if g.st in ("play", "count"):
            self.hud()
        if CFG["skeleton"]:
            self.skeleton()
        visible = g.test_mode or hand.visible(now)
        if visible and g.st != "count":
            self.crosshair(hand.aim[0], hand.aim[1], g.test_mode or hand.armed(now))
        if not g.test_mode and g.st in ("ready", "play"):                       # why there is no crosshair / no shot
            if now - hand.last_seen > 800:
                msg = "ไม่เห็นมือ — ยื่นมือเข้ามาในภาพ ห่างกล้องประมาณ 10–20 ซม. ให้เห็นข้อมือ"
            elif not hand.visible(now):
                msg = "เหยียดนิ้วชี้ไปทางเป้า"
            elif not hand.armed(now):
                msg = "ยกนิ้วโป้งขึ้น แล้วกดลงเพื่อยิง"
            else:
                msg = ""
            if msg:
                self.label(msg, W / 2, H - min(W, H) * .2, max(14, min(W, H) * .035), "#ffd27f")
        if CFG["skeleton"] and hand.info:
            i = hand.info
            debug_el.textContent = (f"thumb {hand.th or 0:.0f}° peak {hand.th_peak:.0f}°  {'READY' if hand.cocked else 'fired'}\n"
                                    f"idx {i['idx']:.2f} mid {i['mid']:.2f} ring {i['ring']:.2f} pky {i['pky']:.2f}\n"
                                    f"together {i['together']:.2f}")
