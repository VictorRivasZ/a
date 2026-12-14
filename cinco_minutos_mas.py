#!/usr/bin/env python3
"""
"Cinco minutos más": animación 2D de 10 segundos de un niño que se levanta con pereza.

Requisitos: Python 3.8+, Pillow (pip install pillow) y FFmpeg instalado
(o pip install imageio-ffmpeg como alternativa).

Uso:
    python cinco_minutos_mas.py             -> genera cinco_minutos_mas.mp4
    python cinco_minutos_mas.py --preview   -> guarda 4 cuadros PNG de prueba

Planos:
    0-3 s   Plano cenital: suena la alarma, se tapa con la almohada (dolly-in).
    3-6 s   Plano lateral: apaga la alarma a manotazos, se sienta dormido.
    6-8 s   Primer plano: bosteza y se talla el ojo (cambio de enfoque).
    8-10 s  Plano general bajo: pisa el suelo frío, tiembla y sale arrastrando los pies.
"""
import math
import random
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, DUR = 1280, 720, 24, 10
SS = 2  # supersampling: dibuja al doble y reduce, para bordes suaves
OUT = "cinco_minutos_mas.mp4"

# Paleta
WALL = (246, 224, 186)
FLOOR = (196, 150, 104)
PLANK = (180, 135, 92)
BED = (120, 86, 60)
SHEET = (250, 244, 230)
PILLOW = (222, 230, 245)
BLANKET = (232, 160, 90)
BLANKET_D = (200, 128, 68)
SKIN = (242, 196, 160)
CHEEK = (240, 160, 140)
HAIR = (90, 60, 35)
PJ = (110, 150, 210)
STRIPE = (235, 240, 250)
SLIPPER = (150, 200, 120)
DARK = (40, 30, 25)
MOUTH = (120, 40, 50)
CLOCK = (220, 60, 60)
SUN = (255, 236, 170)


# ---------- utilidades ----------
def clamp(t):
    return max(0.0, min(1.0, t))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def seg(t, a, b):
    """Progreso suavizado de 0 a 1 entre los instantes a y b."""
    return ease((t - a) / (b - a))


def lerp(a, b, t):
    return a + (b - a) * t


def rot(px, py, cx, cy, ang):
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    dx, dy = px - cx, py - cy
    return cx + dx * c - dy * s, cy + dx * s + dy * c


_fonts = {}


def font(size):
    if size not in _fonts:
        f = None
        for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            try:
                f = ImageFont.truetype(name, size)
                break
            except OSError:
                pass
        if f is None:
            try:
                f = ImageFont.load_default(size=size)
            except TypeError:
                f = ImageFont.load_default()
        _fonts[size] = f
    return _fonts[size]


class Cam:
    """Dibuja en coordenadas de escena (1280x720) aplicando zoom y temblor de cámara."""

    def __init__(self, img, zoom=1.0, cx=W / 2, cy=H / 2, sx=0.0, sy=0.0):
        self.img, self.d = img, ImageDraw.Draw(img)
        self.zoom, self.cx, self.cy, self.sx, self.sy = zoom, cx, cy, sx, sy

    def P(self, x, y):
        return (((x - self.cx) * self.zoom + W / 2 + self.sx) * SS,
                ((y - self.cy) * self.zoom + H / 2 + self.sy) * SS)

    def S(self, v):
        return max(1, int(v * self.zoom * SS))

    def poly(self, pts, fill):
        self.d.polygon([self.P(*p) for p in pts], fill=fill)

    def oval(self, x, y, rx, ry, fill, ang=0):
        n = 48
        pts = [rot(x + rx * math.cos(2 * math.pi * i / n),
                   y + ry * math.sin(2 * math.pi * i / n), x, y, ang) for i in range(n)]
        self.poly(pts, fill)

    def circle(self, x, y, r, fill):
        self.oval(x, y, r, r, fill)

    def rect(self, x0, y0, x1, y1, fill):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill)

    def line(self, pts, fill, w):
        self.d.line([self.P(*p) for p in pts], fill=fill, width=self.S(w), joint="curve")

    def limb(self, a, b, w, fill):
        self.line([a, b], fill, w)
        self.circle(*a, w / 2, fill)
        self.circle(*b, w / 2, fill)

    def text(self, x, y, s, size, fill):
        self.d.text(self.P(x, y), s, fill=fill, font=font(int(size * self.zoom * SS)),
                    anchor="mm", stroke_width=self.S(3), stroke_fill=(255, 255, 255))

    def glow(self, pts, color, alpha):
        """Polígono translúcido (rayos de sol)."""
        layer = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon([self.P(*p) for p in pts], fill=color + (int(alpha),))
        self.img.alpha_composite(layer)


# ---------- personajes y objetos ----------
def head(cam, x, y, r, rot_deg=0, eyes="closed", mouth=0.0):
    """Cabeza del niño. rot_deg gira toda la cabeza (0 = pelo hacia arriba)."""
    R = lambda lx, ly: rot(x + lx * r, y + ly * r, x, y, rot_deg)
    for lx, ly, rr in [(-0.7, -0.5, 0.45), (-0.25, -0.8, 0.5), (0.25, -0.8, 0.5),
                       (0.7, -0.5, 0.45), (0, -0.95, 0.4)]:
        cam.circle(*R(lx, ly), rr * r, HAIR)
    for lx, ly, tx, ty in [(-0.35, -0.9, -0.65, -1.45), (0.05, -1.0, 0.1, -1.6),
                           (0.45, -0.85, 0.85, -1.35)]:
        cam.poly([R(lx - 0.18, ly), R(lx + 0.18, ly), R(tx, ty)], HAIR)
    cam.circle(*R(-0.98, 0.05), 0.18 * r, SKIN)
    cam.circle(*R(0.98, 0.05), 0.18 * r, SKIN)
    cam.circle(x, y, r, SKIN)
    cam.oval(*R(-0.3, -0.72), 0.5 * r, 0.26 * r, HAIR, rot_deg - 15)
    cam.oval(*R(0.32, -0.75), 0.42 * r, 0.22 * r, HAIR, rot_deg + 12)
    cam.circle(*R(-0.55, 0.25), 0.14 * r, CHEEK)
    cam.circle(*R(0.55, 0.25), 0.14 * r, CHEEK)
    for sx in (-1, 1):
        ex = sx * 0.35
        if eyes == "closed":
            cam.line([R(ex - 0.16, -0.05), R(ex, 0.04), R(ex + 0.16, -0.05)], DARK, 0.05 * r)
        elif eyes == "half":
            cam.circle(*R(ex, -0.02), 0.11 * r, DARK)
            cam.poly([R(ex - 0.2, -0.3), R(ex + 0.2, -0.3), R(ex + 0.2, -0.04), R(ex - 0.2, -0.04)], SKIN)
            cam.line([R(ex - 0.17, -0.04), R(ex + 0.17, -0.04)], DARK, 0.05 * r)
        else:
            cam.circle(*R(ex, -0.05), 0.13 * r, (255, 255, 255))
            cam.circle(*R(ex, -0.03), 0.07 * r, DARK)
    if mouth > 0.05:
        cam.oval(*R(0, 0.45), (0.12 + 0.1 * mouth) * r, (0.05 + 0.3 * mouth) * r, MOUTH, rot_deg)
        cam.oval(*R(0, 0.45 + 0.2 * mouth), 0.1 * mouth * r, 0.07 * mouth * r, (220, 110, 120), rot_deg)
    else:
        cam.line([R(-0.12, 0.45), R(0, 0.5), R(0.12, 0.45)], DARK, 0.04 * r)


def alarm_clock(cam, x, y, r, ang=0, ringing=False):
    R = lambda lx, ly: rot(x + lx * r, y + ly * r, x, y, ang)
    cam.circle(*R(-0.65, -0.8), 0.35 * r, (200, 200, 60))
    cam.circle(*R(0.65, -0.8), 0.35 * r, (200, 200, 60))
    cam.limb(R(-0.6, 0.8), R(-0.8, 1.15), 0.15 * r, DARK)
    cam.limb(R(0.6, 0.8), R(0.8, 1.15), 0.15 * r, DARK)
    cam.circle(x, y, r, CLOCK)
    cam.circle(x, y, 0.78 * r, (255, 250, 240))
    cam.line([(x, y), R(0, -0.55)], DARK, 0.08 * r)
    cam.line([(x, y), R(0.4, 0.1)], DARK, 0.08 * r)
    if ringing:
        for a in (-50, -20, 20, 50):
            p1 = rot(x, y - 1.35 * r, x, y, a)
            p2 = rot(x, y - 1.75 * r, x, y, a)
            cam.line([p1, p2], (200, 40, 40), 0.1 * r)


def torso(cam, hip, neck, w=70):
    cam.limb(hip, neck, w, PJ)
    for k in (0.3, 0.55, 0.8):
        cx, cy = lerp(hip[0], neck[0], k), lerp(hip[1], neck[1], k)
        dx, dy = neck[0] - hip[0], neck[1] - hip[1]
        n = math.hypot(dx, dy) or 1
        px, py = -dy / n * w * 0.45, dx / n * w * 0.45
        cam.line([(cx - px, cy - py), (cx + px, cy + py)], STRIPE, 6)


# ---------- escenas ----------
def scene1(img, t):
    """0-3 s: plano cenital, dolly-in lento."""
    cam = Cam(img, zoom=lerp(1.0, 1.2, ease(t / 3)), cx=640, cy=330)
    cam.rect(-300, -300, 1580, 1020, FLOOR)
    for i in range(-4, 20):
        cam.line([(i * 90, -300), (i * 90, 1020)], PLANK, 3)
    cam.oval(640, 700, 360, 90, (170, 90, 90))
    cam.rect(330, 60, 950, 650, BED)
    cam.rect(350, 130, 930, 635, SHEET)
    cam.rect(330, 40, 950, 100, (100, 70, 48))
    cam.rect(990, 80, 1150, 240, (150, 105, 70))

    ringing = t > 0.4
    shake = math.sin(t * 90) * 4 if ringing else 0
    alarm_clock(cam, 1070 + shake, 160, 40, ang=shake * 2, ringing=ringing)
    if ringing and (t * 3) % 1 < 0.6:
        cam.text(1070, 275, "¡BIP BIP!", 34, (200, 40, 40))

    breathe = math.sin(t * 2.4) * 6
    cam.oval(640, 185, 170, 55, PILLOW)
    head(cam, 640, 215, 62, rot_deg=0, eyes="closed")
    cam.oval(640, 450, 270 + breathe, 190 + breathe / 2, BLANKET)
    for k in (-1, 0, 1):
        cam.line([(560 + k * 90, 330), (600 + k * 90, 560)], BLANKET_D, 6)

    # Saca el brazo, toma una almohada y se tapa la cabeza.
    g = seg(t, 1.3, 2.1)
    px, py = lerp(830, 640, g), lerp(260, 215, g)
    if t > 1.0:
        reach = seg(t, 1.0, 1.3)
        hand = (lerp(720, px - 40, reach), lerp(330, py + 30, reach))
        cam.limb((720, 330), hand, 30, PJ)
        cam.circle(*hand, 18, SKIN)
    cam.oval(px, py, 120, 62, PILLOW, ang=lerp(25, -5, g))
    cam.oval(px, py, 90, 40, (235, 240, 250), ang=lerp(25, -5, g))
    if t > 2.2:
        cam.text(820, 120, "Mmmff…", 40, DARK)


def scene2(img, u):
    """3-6 s: plano lateral con cámara en mano sutil."""
    cam = Cam(img, sx=math.sin(u * 1.7) * 5, sy=math.sin(u * 2.3) * 4)
    cam.rect(-50, -50, 1330, 560, WALL)
    cam.rect(-50, 560, 1330, 780, FLOOR)
    cam.rect(-50, 550, 1330, 565, (220, 200, 170))
    cam.rect(120, 70, 330, 280, (170, 210, 240))
    cam.line([(225, 70), (225, 280)], (255, 255, 255), 8)
    cam.line([(120, 175), (330, 175)], (255, 255, 255), 8)
    cam.glow([(120, 70), (330, 70), (760, 560), (420, 560)], SUN, 70)

    for lx in (270, 880):
        cam.rect(lx, 460, lx + 20, 560, BED)
    cam.rect(260, 430, 910, 470, BED)
    cam.rect(270, 390, 900, 432, SHEET)
    cam.rect(900, 290, 935, 560, (100, 70, 48))
    cam.oval(840, 382, 62, 20, PILLOW)
    cam.rect(950, 430, 1080, 560, (150, 105, 70))
    cam.rect(945, 420, 1085, 436, (130, 90, 60))

    # Despertador: suena, recibe el manotazo y cae al suelo.
    if u < 1.0:
        sh = math.sin(u * 90) * 3
        alarm_clock(cam, 1012 + sh, 392, 26, ang=sh * 3, ringing=True)
        if (u * 3) % 1 < 0.6:
            cam.text(1015, 320, "¡BIP BIP!", 32, (200, 40, 40))
    else:
        f = clamp((u - 1.0) / 0.45)
        cx = lerp(1012, 1130, f)
        cy = lerp(392, 534, f * f) - 60 * math.sin(math.pi * f) * (1 - f)
        alarm_clock(cam, cx, cy, 26, ang=lerp(0, 200, f) + (u - 1.45) * 30 * (u > 1.45))
        if 1.42 < u < 2.0:
            cam.text(1150, 470, "¡CLONK!", 38, (60, 60, 60))

    hip = (640, 410)
    a = lerp(0, -82, seg(u, 1.6, 2.3)) + lerp(0, -28, seg(u, 2.35, 2.9))
    ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
    neck = (hip[0] + 150 * ca, hip[1] + 150 * sa)
    hc = (hip[0] + 205 * ca, hip[1] + 205 * sa)
    torso(cam, hip, neck)
    head(cam, *hc, 52, rot_deg=a + 90, eyes="closed")

    x_end = hip[0] + 40 + 140 * max(0.0, ca)
    cam.poly([(330, 432), (330, 400), (420, 384), (520, 392), (600, 380),
              (x_end, 388), (x_end + 25, 432)], BLANKET)
    cam.line([(400, 395), (420, 430)], BLANKET_D, 5)
    cam.line([(520, 395), (540, 430)], BLANKET_D, 5)

    shoulder = (hip[0] + 125 * ca, hip[1] + 125 * sa)
    if 0.4 < u < 1.45:
        reach = seg(u, 0.4, 0.95) - seg(u, 1.05, 1.45)
        hand = (lerp(shoulder[0], 1000, reach), lerp(shoulder[1] - 5, 400, reach))
        cam.limb(shoulder, hand, 26, PJ)
        cam.circle(*hand, 16, SKIN)
    elif u > 1.6:
        hand = (hip[0] - 60, hip[1] - 25)
        cam.limb(shoulder, hand, 26, PJ)
        cam.circle(*hand, 16, SKIN)

    if u < 0.4 or u > 2.5:
        for k in range(3):
            fl = (u * 0.8 + k * 0.33) % 1
            cam.text(hc[0] + 40 + fl * 60, hc[1] - 60 - fl * 80, "z", 26 + k * 6, (90, 90, 140))


DUST = [(random.Random(i).uniform(500, 1280), random.Random(i + 99).uniform(0, 720),
         random.Random(i + 7).uniform(2, 6)) for i in range(60)]


def scene3(img, u):
    """6-8 s: primer plano. Cambio de enfoque del polvo a la cara."""
    cam = Cam(img)
    cam.rect(-50, -50, 1330, 780, (236, 210, 170))
    cam.glow([(900, -50), (1330, -50), (700, 780), (250, 780)], SUN, 90)

    face = Image.new("RGBA", img.size, (236, 210, 170, 0))
    fc = Cam(face)
    yawn = seg(u, 0.35, 0.85) - seg(u, 1.15, 1.45)
    sway = math.sin(u * 2.0) * 3 - 8 * yawn
    hx, hy = 640, 370 - 15 * yawn
    fc.oval(640, 860, 420, 260, PJ)
    for k in range(-3, 4):
        fc.line([(640 + k * 110, 620), (640 + k * 125, 780)], STRIPE, 10)
    fc.rect(590, 560, 690, 660, SKIN)
    eyes = "closed" if u < 1.65 else "half"
    head(fc, hx, hy, 230, rot_deg=sway, eyes=eyes, mouth=yawn)

    rub = seg(u, 1.1, 1.4) - seg(u, 1.75, 1.95)
    eye = rot(hx - 0.35 * 230, hy - 0.05 * 230, hx, hy, sway)
    wob = math.sin(u * 40) * 10 * rub
    fist = (lerp(380, eye[0] - 10, rub) + wob, lerp(860, eye[1] + 25, rub))
    fc.limb((300, 900), fist, 90, PJ)
    fc.circle(*fist, 62, SKIN)
    fc.line([(fist[0] - 30, fist[1] - 20), (fist[0] + 25, fist[1] - 25)], (215, 165, 130), 5)
    if 0.5 < u < 1.3:
        fc.text(1010, 150, "Aaaaaauuum…", 54, DARK)

    focus = seg(u, 0.0, 0.6)
    blur_face = 12 * (1 - focus) * SS
    if blur_face > 0.5:
        face = face.filter(ImageFilter.GaussianBlur(blur_face))
    img.alpha_composite(face)

    dust = Image.new("RGBA", img.size, (255, 250, 220, 0))
    dc = Cam(dust)
    for x, y, r in DUST:
        dc.circle(x - u * 25, (y + u * 18) % 720, r * 1.6, (255, 250, 220, 200))
    blur_dust = 7 * focus * SS
    if blur_dust > 0.5:
        dust = dust.filter(ImageFilter.GaussianBlur(blur_dust))
    img.alpha_composite(dust)

    if u > 1.5:
        a = 60 * seg(u, 1.5, 1.8)
        for k, rr in ((0.0, 120), (0.35, 50), (0.6, 30)):
            x, y = lerp(1180, 700, k), lerp(40, 500, k)
            cam.glow([(x + rr * math.cos(i * math.pi / 12), y + rr * math.sin(i * math.pi / 12))
                      for i in range(24)], (255, 240, 200), a)


def scene4(img, u):
    """8-10 s: plano general desde el suelo; sale por la derecha y fundido a negro."""
    cam = Cam(img)
    cam.rect(-50, -50, 1330, 470, WALL)
    cam.poly([(-50, 470), (1330, 470), (1330, 780), (-50, 780)], FLOOR)
    for i in range(-6, 12):
        cam.line([(640 + i * 60, 470), (640 + i * 220, 780)], PLANK, 3)
    cam.rect(-50, 462, 1330, 474, (220, 200, 170))
    cam.glow([(1000, -50), (1250, -50), (900, 470), (600, 470)], SUN, 60)

    cam.rect(-60, 300, 560, 362, SHEET)
    cam.rect(-60, 360, 570, 410, BED)
    cam.rect(530, 410, 560, 470, BED)

    shiver = math.sin(u * 70) * 4 * (seg(u, 0.35, 0.45) - seg(u, 0.85, 0.95))
    stand = seg(u, 0.9, 1.15)
    walk = clamp((u - 1.15) / 0.7)
    hip_x = lerp(500, 610, stand) + lerp(0, 820, walk) + shiver
    phase = (u - 1.15) * 16 if u > 1.15 else 0
    hip_y = lerp(300, 320, stand) - abs(math.sin(phase)) * 5 * (walk > 0)
    shrug = 12 * (seg(u, 0.35, 0.45) - seg(u, 0.85, 0.95))
    neck = (hip_x, hip_y - 130 + shrug)
    hc = (hip_x + 4, hip_y - 190 + shrug * 1.4)

    if stand < 0.05:
        down = seg(u, 0.05, 0.35)
        knee = (hip_x + 85, hip_y + 5)
        feet = [(knee[0] + 5, lerp(420, 465, down)), (knee[0] - 10, lerp(415, 465, down))]
        knees = [knee, (knee[0] - 15, knee[1])]
    else:
        sw = math.sin(phase) * 30
        feet = [(hip_x + sw, 465), (hip_x - sw, 465)]
        knees = [(lerp(hip_x + 85, hip_x + sw * 0.6 + 8, stand), lerp(hip_y + 5, hip_y + 75, stand)),
                 (lerp(hip_x + 70, hip_x - sw * 0.6 + 8, stand), lerp(hip_y + 5, hip_y + 75, stand))]
    for k, f in zip(knees, feet):
        cam.limb((hip_x, hip_y), k, 34, PJ)
        cam.limb(k, f, 30, PJ)
        cam.oval(f[0] + 12, f[1] + 2, 30, 12, SLIPPER)

    cam.poly([(neck[0] - 30, neck[1] + 10), (neck[0] + 20, neck[1] + 5),
              (hip_x - 20 - 40 * walk, 455), (hip_x - 110 - 30 * walk, 462)], BLANKET)
    torso(cam, (hip_x, hip_y), neck, w=66)
    cam.limb((neck[0] + 5, neck[1] + 20), (hip_x + 40, hip_y + 10), 24, PJ)
    cam.circle(hip_x + 40, hip_y + 10, 14, SKIN)
    head(cam, *hc, 58, rot_deg=math.sin(u * 3) * 4, eyes="half")

    if 0.4 < u < 0.95:
        cam.text(hip_x + 140, hc[1] - 30, "¡Brrr!", 40, (60, 110, 190))
    if walk > 0.05:
        for k in range(3):
            cam.line([(hip_x - 60 - k * 30, 470 - k * 4), (hip_x - 40 - k * 30, 470 - k * 4)], (150, 110, 80), 4)

    fade = seg(u, 1.7, 2.0)
    if fade > 0:
        cam.glow([(-100, -100), (1400, -100), (1400, 900), (-100, 900)], (0, 0, 0), 255 * fade)


# ---------- render ----------
def render(i):
    t = i / FPS
    img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 255))
    if t < 3:
        scene1(img, t)
    elif t < 6:
        scene2(img, t - 3)
    elif t < 8:
        scene3(img, t - 6)
    else:
        scene4(img, t - 8)
    return img.resize((W, H), Image.LANCZOS).convert("RGB")


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("No encuentro FFmpeg. Instálalo o ejecuta: pip install imageio-ffmpeg")


def main():
    if "--preview" in sys.argv:
        for s in (1.0, 2.5, 4.2, 5.6, 7.0, 7.5, 8.5, 9.4):
            render(int(s * FPS)).save(f"preview_{s:.1f}s.png")
        print("Cuadros de prueba guardados (preview_*.png)")
        return
    cmd = [find_ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", OUT]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = FPS * DUR
    for i in range(total):
        proc.stdin.write(render(i).tobytes())
        if i % FPS == 0:
            print(f"Renderizando… {i // FPS}/{DUR} s", flush=True)
    proc.stdin.close()
    proc.wait()
    print(f"Listo: {OUT}")


if __name__ == "__main__":
    main()
