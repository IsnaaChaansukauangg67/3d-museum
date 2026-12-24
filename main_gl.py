import math
import random
import struct
import sys
from array import array
import pygame
import moderngl

# ============================================================
# 1. KONFIGURASI
# ============================================================
WIDTH, HEIGHT = 960, 600
FPS = 60

ROOM_X0, ROOM_X1 = -8.0, 8.0
ROOM_Z0, ROOM_Z1 = 0.0, 20.0
ROOM_H = 4.0
EYE_H = 1.7
MOVE_SPEED = 4.0
TURN_SPEED = 1.8
AUTO_SPEED = 0.35                # radian per detik (rotasi otomatis)
FAR = 60.0
COLLIDE_MARGIN = 0.6

DOOR_R = 1.2                     # setengah lebar pintu lengkung
DOOR_H = 2.2                     # tinggi bagian tegak pintu (lengkungan di atasnya)
WALL_T = 0.4                     # tebal dinding
ANNEX_W = 4.0                    # setengah lebar ruang di balik pintu
ANNEX_D = 10.0                   # panjang ruang di balik pintu

NLAMP = 10                       # jumlah lampu titik di shader
ATLAS_W, ATLAS_H = 2048, 1024    # ukuran gambar gabungan semua lukisan

BG = (0.05, 0.055, 0.09)

# warna (0..1)
FLOOR_A = (0.80, 0.76, 0.68)
FLOOR_B = (0.50, 0.45, 0.40)
WALL_UP = (0.92, 0.88, 0.78)
WALL_LOW = (0.48, 0.32, 0.28)
CEILING_C = (0.90, 0.86, 0.76)
MARBLE = (0.93, 0.91, 0.86)
PEDESTAL = (0.40, 0.36, 0.34)
STONE = (0.55, 0.53, 0.50)
STONE_L = (0.74, 0.72, 0.68)
WOOD = (0.55, 0.34, 0.18)
WOOD_D = (0.32, 0.20, 0.11)
GOLD = (0.85, 0.68, 0.25)
BRONZE = (0.62, 0.47, 0.24)
BRONZE_D = (0.46, 0.34, 0.17)
BRONZE_L = (0.70, 0.54, 0.29)
PECI = (0.17, 0.13, 0.09)
BOOK = (0.35, 0.12, 0.10)
PAGE = (0.92, 0.88, 0.75)
CARPET = (0.58, 0.10, 0.12)
FLAG_R = (0.82, 0.08, 0.10)
FLAG_W = (0.97, 0.96, 0.93)
WARM = (1.0, 0.93, 0.72)
VASE_BANDS = [(0.88, 0.48, 0.28), (0.40, 0.65, 0.68), (0.93, 0.82, 0.64)]

# warna untuk denah (0..255)
MAP_COLORS = {'col': (60, 200, 150), 'ped': (230, 120, 70)}

# target orbit: (nama, titik pusat, jarak awal)
TARGETS = {
    pygame.K_1: ('Ruangan', (0.0, 1.4, 10.0), 8.0),
    pygame.K_2: ('Patung Bung Karno', (0.0, 1.75, 10.0), 3.2),
    pygame.K_3: ('Vas kiri', (-6.0, 1.7, 10.0), 2.4),
    pygame.K_4: ('Vas kanan', (6.0, 1.7, 10.0), 2.4),
}

# daerah yang boleh dijelajahi (sudah dikurangi margin): museum, dua pintu, dua ruang di balik pintu
_m = COLLIDE_MARGIN
WALK_RECTS = [
    (ROOM_X0 + _m, ROOM_X1 - _m, ROOM_Z0 + _m, ROOM_Z1 - _m),
    (-DOOR_R + _m, DOOR_R - _m, ROOM_Z1 - _m - 0.05, ROOM_Z1 + WALL_T + _m + 0.05),
    (-DOOR_R + _m, DOOR_R - _m, ROOM_Z0 - WALL_T - _m - 0.05, ROOM_Z0 + _m + 0.05),
    (-ANNEX_W + _m, ANNEX_W - _m, ROOM_Z1 + WALL_T + _m, ROOM_Z1 + WALL_T + ANNEX_D - _m),
    (-ANNEX_W + _m, ANNEX_W - _m, ROOM_Z0 - WALL_T - ANNEX_D + _m, ROOM_Z0 - WALL_T - _m),
]


# ============================================================
# 2. VEKTOR DAN MATRIKS 4x4 (dihitung sendiri)
# ============================================================
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def unit(a):
    ln = math.sqrt(dot(a, a))
    return (a[0] / ln, a[1] / ln, a[2] / ln)


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)]


def to_gl(m):
    """Matriks baris-demi-baris -> byte kolom-demi-kolom (urutan yang dibaca GPU)."""
    return struct.pack('16f', *[m[r][c] for c in range(4) for r in range(4)])


# ============================================================
# 3. VIEWING dan 4. PROYEKSI (sama dengan versi wireframe)
# ============================================================
def view_matrix(pos, yaw, pitch):
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    f = (cp * sy, sp, cp * cy)
    r = (cy, 0.0, -sy)
    u = cross(f, r)
    return [[r[0], r[1], r[2], -dot(r, pos)],
            [u[0], u[1], u[2], -dot(u, pos)],
            [f[0], f[1], f[2], -dot(f, pos)],
            [0.0, 0.0, 0.0, 1.0]]


def perspective(fov_deg, aspect, near, far):
    t = math.tan(math.radians(fov_deg) / 2)
    a = (far + near) / (far - near)
    b = -2 * far * near / (far - near)
    return [[1 / (aspect * t), 0, 0, 0],
            [0, 1 / t, 0, 0],
            [0, 0, a, b],
            [0, 0, 1, 0]]


def orthographic(half_h, aspect, near, far):
    return [[1 / (aspect * half_h), 0, 0, 0],
            [0, 1 / half_h, 0, 0],
            [0, 0, 2 / (far - near), -(far + near) / (far - near)],
            [0, 0, 0, 1]]


def half_height(cam):
    return 6 * math.tan(math.radians(cam.fov) / 2)


# ============================================================
# 5. LUKISAN DAN PAJANGAN (digambar sendiri dengan Pygame jadi tekstur)
# ============================================================
# bentuk pulau (koordinat 0..1) untuk peta
ISLANDS = [
    [(0.03, 0.28), (0.10, 0.22), (0.20, 0.33), (0.30, 0.45), (0.33, 0.52), (0.28, 0.55), (0.18, 0.47), (0.08, 0.36)],
    [(0.30, 0.64), (0.40, 0.60), (0.52, 0.63), (0.50, 0.67), (0.38, 0.67)],
    [(0.37, 0.30), (0.45, 0.22), (0.55, 0.25), (0.60, 0.37), (0.55, 0.50), (0.44, 0.52), (0.38, 0.44)],
    [(0.62, 0.33), (0.67, 0.28), (0.70, 0.36), (0.66, 0.42), (0.72, 0.50), (0.67, 0.52), (0.63, 0.45)],
    [(0.78, 0.34), (0.88, 0.30), (0.98, 0.38), (0.97, 0.52), (0.88, 0.53), (0.80, 0.46)],
    [(0.54, 0.69), (0.72, 0.68), (0.74, 0.72), (0.55, 0.72)],
    [(0.71, 0.36), (0.74, 0.36), (0.74, 0.41), (0.71, 0.41)],
    [(0.74, 0.46), (0.78, 0.46), (0.78, 0.51), (0.74, 0.51)],
]


def _r(*v):
    return tuple(int(i) for i in v)


def _vgrad(s, top, bot, y0=0, y1=None):
    w, h = s.get_size()
    y1 = h if y1 is None else y1
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0 - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        pygame.draw.line(s, c, (0, y), (w, y))


def _caption(s, text, size=24, bg=(30, 22, 16), fg=(240, 225, 180), band=34):
    w, h = s.get_size()
    pygame.draw.rect(s, bg, (0, h - band, w, band))
    f = pygame.font.SysFont(None, size)
    t = f.render(text, True, fg)
    s.blit(t, ((w - t.get_width()) // 2, h - band + (band - t.get_height()) // 2))
    pygame.draw.rect(s, (50, 36, 20), (0, 0, w, h), 4)


def _islands(s, rect, fill, outline):
    x, y, w, h = rect
    for poly in ISLANDS:
        pts = [(x + px * w, y + py * h) for px, py in poly]
        pygame.draw.polygon(s, fill, pts)
        pygame.draw.polygon(s, outline, pts, 2)


def _bust(s, cx, cy, sc, kind):
    """Siluet tokoh sederhana dengan penutup kepala yang berbeda-beda."""
    skin = (196, 150, 108)
    k = kind % 6
    cloth = [(40, 40, 48), (120, 45, 40), (60, 80, 110), (95, 75, 45), (210, 205, 195), (70, 60, 90)][k]
    pygame.draw.ellipse(s, cloth, _r(cx - 30 * sc, cy + 16 * sc, 60 * sc, 50 * sc))
    pygame.draw.rect(s, skin, _r(cx - 6 * sc, cy + 10 * sc, 12 * sc, 12 * sc))
    pygame.draw.circle(s, skin, _r(cx, cy), int(18 * sc))
    if k in (0, 5):
        pygame.draw.rect(s, (20, 20, 22), _r(cx - 16 * sc, cy - 26 * sc, 32 * sc, 13 * sc))
    elif k == 1:
        pygame.draw.ellipse(s, (130, 85, 40), _r(cx - 18 * sc, cy - 24 * sc, 36 * sc, 18 * sc))
    elif k == 2:
        pygame.draw.ellipse(s, (30, 25, 25), _r(cx - 18 * sc, cy - 24 * sc, 36 * sc, 14 * sc))
        pygame.draw.rect(s, (170, 30, 30), _r(cx - 18 * sc, cy - 16 * sc, 36 * sc, 7 * sc))
    elif k == 3:
        pygame.draw.ellipse(s, (35, 28, 26), _r(cx - 19 * sc, cy - 25 * sc, 38 * sc, 20 * sc))
    else:
        pygame.draw.ellipse(s, (235, 232, 225), _r(cx - 21 * sc, cy - 28 * sc, 42 * sc, 22 * sc))
    pygame.draw.circle(s, (40, 30, 25), _r(cx - 6 * sc, cy - 1 * sc), max(1, int(2 * sc)))
    pygame.draw.circle(s, (40, 30, 25), _r(cx + 6 * sc, cy - 1 * sc), max(1, int(2 * sc)))


def _paint_proklamasi(w, h):
    s = pygame.Surface((w, h))
    _vgrad(s, (95, 150, 205), (250, 200, 130), 0, 250)
    pygame.draw.rect(s, (88, 128, 72), (0, 250, w, h - 250))
    pygame.draw.rect(s, (238, 226, 198), (150, 150, 230, 110))
    pygame.draw.polygon(s, (165, 78, 52), [(135, 152), (265, 92), (395, 152)])
    for x in (165, 225, 305, 355):
        pygame.draw.rect(s, (250, 246, 235), (x, 162, 14, 98))
    pygame.draw.rect(s, (70, 50, 35), (250, 190, 30, 70))
    pygame.draw.rect(s, (120, 100, 80), (120, 258, 290, 8))
    pygame.draw.line(s, (110, 80, 45), (70, 70), (70, 262), 6)
    pygame.draw.rect(s, (210, 25, 35), (73, 74, 70, 22))
    pygame.draw.rect(s, (250, 250, 250), (73, 96, 70, 22))
    pygame.draw.rect(s, (60, 50, 40), (73, 74, 70, 44), 1)
    rng = random.Random(3)
    for i in range(30):
        x = 12 + i * 17
        y = 268 + (i % 3) * 8
        col = rng.choice([(40, 36, 46), (90, 60, 45), (200, 196, 186), (60, 80, 110), (130, 40, 40)])
        pygame.draw.circle(s, (205, 160, 120), (x, y - 12), 6)
        pygame.draw.rect(s, col, (x - 7, y - 6, 14, 26))
        if i % 4 == 0:
            pygame.draw.rect(s, (25, 25, 25), (x - 6, y - 19, 12, 5))
    _caption(s, 'PROKLAMASI 17 AGUSTUS 1945')
    return s


def _paint_borobudur(w, h):
    s = pygame.Surface((w, h))
    _vgrad(s, (70, 60, 125), (250, 175, 100), 0, 260)
    for r, col in ((74, (255, 200, 120)), (52, (255, 225, 150)), (36, (255, 244, 190))):
        pygame.draw.circle(s, col, (380, 190), r)
    pygame.draw.polygon(s, (80, 80, 120), [(0, 230), (70, 170), (150, 215), (230, 160), (330, 220), (420, 175), (512, 225), (512, 270), (0, 270)])
    pygame.draw.polygon(s, (45, 70, 70), [(0, 250), (90, 210), (200, 245), (330, 215), (440, 245), (512, 230), (512, 280), (0, 280)])
    y = 285
    for wd, hg in ((330, 30), (280, 30), (230, 28), (180, 26)):
        pygame.draw.rect(s, (130, 118, 105), (256 - wd // 2, y - hg, wd, hg))
        pygame.draw.rect(s, (95, 85, 75), (256 - wd // 2, y - hg, wd, hg), 2)
        for xx in range(256 - wd // 2 + 14, 256 + wd // 2 - 10, 24):
            pygame.draw.rect(s, (88, 78, 68), (xx, y - hg + 8, 10, 12))
        y -= hg
    for dx in (-60, -30, 0, 30, 60):
        pygame.draw.ellipse(s, (140, 128, 114), (256 + dx - 11, y - 20, 22, 24))
        pygame.draw.ellipse(s, (95, 85, 75), (256 + dx - 11, y - 20, 22, 24), 2)
    pygame.draw.ellipse(s, (150, 138, 122), (256 - 22, y - 56, 44, 52))
    pygame.draw.ellipse(s, (95, 85, 75), (256 - 22, y - 56, 44, 52), 2)
    pygame.draw.line(s, (95, 85, 75), (256, y - 56), (256, y - 72), 3)
    for tx, ty in ((60, 300), (450, 300)):
        pygame.draw.line(s, (90, 60, 35), (tx, ty), (tx + 8, ty - 85), 6)
        for ang in (-150, -110, -70, -30, 10, 40):
            ex = tx + 8 + 40 * math.cos(math.radians(ang))
            ey = ty - 85 + 30 * math.sin(math.radians(ang))
            pygame.draw.line(s, (40, 110, 50), (tx + 8, ty - 85), (ex, ey), 4)
    pygame.draw.rect(s, (30, 60, 40), (0, 288, w, 20))
    _caption(s, 'CANDI BOROBUDUR - WARISAN DUNIA')
    return s


def _paint_perjuangan(w, h):
    s = pygame.Surface((w, h))
    _vgrad(s, (120, 25, 30), (250, 150, 70), 0, 306)
    pygame.draw.circle(s, (255, 210, 120), (256, 230), 80)
    pygame.draw.circle(s, (255, 235, 160), (256, 230), 52)
    pygame.draw.line(s, (60, 40, 25), (40, 30), (40, 210), 5)
    pygame.draw.polygon(s, (210, 25, 35), [(42, 36), (120, 30), (210, 44), (208, 64), (120, 52), (42, 58)])
    pygame.draw.polygon(s, (250, 250, 250), [(42, 58), (120, 52), (208, 64), (206, 84), (120, 74), (42, 80)])
    for i, x in enumerate(range(60, 500, 55)):
        pygame.draw.circle(s, (20, 14, 14), (x, 215), 9)
        pygame.draw.polygon(s, (20, 14, 14), [(x - 12, 225), (x + 12, 225), (x + 16, 292), (x - 16, 292)])
        pygame.draw.line(s, (20, 14, 14), (x + 8, 232), (x + 22, 192), 5)
        top = 110 + (i % 3) * 16
        pygame.draw.line(s, (20, 14, 14), (x + 22, 205), (x + 30, top), 3)
        pygame.draw.polygon(s, (20, 14, 14), [(x + 25, top + 4), (x + 35, top + 4), (x + 30, top - 14)])
    pygame.draw.rect(s, (25, 16, 16), (0, 290, w, 16))
    _caption(s, 'PERJUANGAN KEMERDEKAAN - BAMBU RUNCING')
    return s


def _paint_peta(w, h):
    """Lemari kayu dengan peta di tengah dan potret di sekelilingnya (seperti kantung peta di museum)."""
    s = pygame.Surface((w, h))
    s.fill((92, 58, 34))
    pygame.draw.rect(s, (60, 38, 22), (0, 0, w, h), 6)
    for i in range(6):
        _tile(s, (96 + i * 54, 14, 52, 64), i)
        _tile(s, (96 + i * 54, 306, 52, 64), i + 3)
    for i in range(3):
        _tile(s, (24, 92 + i * 70, 52, 64), i + 1)
        _tile(s, (436, 92 + i * 70, 52, 64), i + 4)
    pygame.draw.rect(s, (176, 196, 204), (96, 88, 320, 208))
    _islands(s, (96, 100, 320, 192), (206, 176, 112), (110, 90, 50))
    pygame.draw.rect(s, (70, 48, 28), (96, 88, 320, 208), 4)
    f = pygame.font.SysFont(None, 20)
    t = f.render('PETA BUMI - SEBARAN RAS DI INDONESIA', True, (70, 45, 25))
    s.blit(t, (96 + (320 - t.get_width()) // 2, 92))
    return s


def _tile(s, rect, kind):
    r = pygame.Rect(rect)
    s.set_clip(r)
    pygame.draw.rect(s, (190, 165, 125), r)
    _bust(s, r.centerx, r.centery - 8, r.h / 70.0, kind)
    s.set_clip(None)
    pygame.draw.rect(s, (58, 36, 20), r, 2)


def _paint_tokoh(w, h):
    s = pygame.Surface((w, h))
    s.fill((205, 195, 175))
    for yy in range(0, h, 16):
        pygame.draw.line(s, (196, 186, 165), (0, yy), (w, yy))
    for row in range(2):
        for i in range(4):
            x, y = 24 + i * 122, 16 + row * 140
            pygame.draw.ellipse(s, (140, 105, 35), (x - 6, y - 6, 108, 132))
            pygame.draw.ellipse(s, (215, 175, 70), (x - 3, y - 3, 102, 126), 3)
            inner = pygame.Rect(x + 4, y + 4, 88, 112)
            s.set_clip(inner)
            _vgrad(s, (190, 165, 125), (150, 125, 90), inner.y, inner.bottom)
            _bust(s, inner.centerx, inner.centery - 14, 1.5, row * 4 + i)
            s.set_clip(None)
            pygame.draw.ellipse(s, (60, 45, 25), (x + 4, y + 4, 88, 112), 2)
    _caption(s, 'PARA TOKOH NUSANTARA')
    return s


def _paint_fosil(w, h):
    """Lemari kaca berisi gigi hiu purba dan fosil batu."""
    s = pygame.Surface((w, h))
    s.fill((16, 16, 20))
    pygame.draw.rect(s, (40, 40, 50), (0, 0, w, h), 6)
    board = pygame.Rect(34, 36, 316, 176)
    pygame.draw.ellipse(s, (236, 228, 208), board)
    pygame.draw.ellipse(s, (170, 160, 140), board, 3)
    cx, cy, rx, ry = 192, 124, 134, 70
    for k in range(20):
        a = 2 * math.pi * k / 20
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        tip = (cx + (rx - 40) * math.cos(a), cy + (ry - 34) * math.sin(a))
        px, py = -math.sin(a) * 11, math.cos(a) * 11
        pygame.draw.polygon(s, (214, 176, 122), [(x + px, y + py), (x - px, y - py), tip])
        pygame.draw.polygon(s, (110, 80, 50), [(x + px, y + py), (x - px, y - py), tip], 1)
    pygame.draw.rect(s, (250, 250, 245), (cx - 52, cy - 12, 104, 24))
    pygame.draw.rect(s, (60, 100, 150), (cx - 52, cy - 12, 104, 24), 2)
    for px0 in (22, 198):
        pygame.draw.rect(s, (232, 224, 204), (px0, 236, 164, 122))
        for r in range(3):
            for c in range(8):
                x0, y0 = px0 + 12 + c * 18, 250 + r * 30
                pygame.draw.polygon(s, (214, 176, 122), [(x0, y0), (x0 + 12, y0), (x0 + 6, y0 + 20)])
                pygame.draw.polygon(s, (110, 80, 50), [(x0, y0), (x0 + 12, y0), (x0 + 6, y0 + 20)], 1)
        pygame.draw.rect(s, (60, 110, 160), (px0 + 12, 340, 140, 10))
    pygame.draw.rect(s, (28, 28, 36), (0, 376, w, 136))
    for x, sz in ((74, 30), (180, 26), (298, 34)):
        pygame.draw.rect(s, (236, 236, 232), (x - 26, 456, 52, 22))
        pygame.draw.ellipse(s, (214, 184, 140), (x - sz, 430 - sz // 2, sz * 2, sz + 10))
        pygame.draw.ellipse(s, (170, 140, 100), (x - sz // 2, 430 - sz // 3, sz, sz // 2))
        pygame.draw.polygon(s, (240, 215, 170), [(x - 6, 424 - sz // 3), (x + 6, 424 - sz // 3), (x, 404 - sz // 3)])
    pygame.draw.line(s, (90, 90, 100), (0, 478), (w, 478), 3)
    f = pygame.font.SysFont(None, 22)
    t = f.render('GIGI HIU PURBA', True, (230, 220, 190))
    s.blit(t, ((w - t.get_width()) // 2, 488))
    return s


def _dashed(s, color, p0, p1, dash=10):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy)
    n = max(2, int(ln // dash))
    for i in range(0, n, 2):
        a = (p0[0] + dx * i / n, p0[1] + dy * i / n)
        b = (p0[0] + dx * (i + 1) / n, p0[1] + dy * (i + 1) / n)
        pygame.draw.line(s, color, a, b, 3)


def _paint_rempah(w, h):
    s = pygame.Surface((w, h))
    s.fill((232, 212, 160))
    mp = (20, 46, w - 40, 240)
    _islands(s, mp, (196, 170, 110), (120, 90, 50))
    routes = [[(0.74, 0.42), (0.62, 0.58), (0.50, 0.74), (0.34, 0.72), (0.20, 0.55), (0.05, 0.36)],
              [(0.70, 0.60), (0.56, 0.78), (0.40, 0.82)]]
    for route in routes:
        pts = [(mp[0] + px * mp[2], mp[1] + py * mp[3]) for px, py in route]
        for a, b in zip(pts, pts[1:]):
            _dashed(s, (170, 40, 40), a, b)
        sx, sy = pts[len(pts) // 2]
        pygame.draw.polygon(s, (90, 55, 30), [(sx - 14, sy), (sx + 14, sy), (sx + 8, sy + 8), (sx - 8, sy + 8)])
        pygame.draw.line(s, (90, 55, 30), (sx, sy), (sx, sy - 22), 3)
        pygame.draw.polygon(s, (250, 245, 235), [(sx + 2, sy - 22), (sx + 2, sy - 3), (sx + 16, sy - 3)])
    f = pygame.font.SysFont(None, 20)
    for (px, py), col, name in (((0.75, 0.42), (150, 40, 40), 'Cengkih'), ((0.70, 0.61), (200, 140, 60), 'Pala'),
                                ((0.13, 0.36), (40, 40, 40), 'Lada')):
        x, y = mp[0] + px * mp[2], mp[1] + py * mp[3]
        pygame.draw.circle(s, col, (int(x), int(y)), 8)
        pygame.draw.circle(s, (60, 40, 20), (int(x), int(y)), 8, 2)
        s.blit(f.render(name, True, (60, 35, 15)), (x + 10, y - 8))
    pygame.draw.circle(s, (120, 80, 40), (460, 250), 22, 2)
    pygame.draw.polygon(s, (170, 40, 40), [(460, 224), (466, 250), (460, 276), (454, 250)])
    t = pygame.font.SysFont(None, 28).render('JALUR REMPAH NUSANTARA', True, (90, 55, 25))
    s.blit(t, ((w - t.get_width()) // 2, 12))
    pygame.draw.rect(s, (120, 80, 40), (0, 0, w, h), 8)
    _caption(s, 'PERDAGANGAN REMPAH ABAD KE-15', bg=(70, 45, 25))
    return s


def _hand(s, cx, cy, sc, bg, rng):
    for _ in range(14):
        ox, oy = rng.randint(-14, 14) * sc, rng.randint(-14, 14) * sc
        pygame.draw.circle(s, (150, 45, 32), _r(cx + ox, cy + oy), int(24 * sc))
    pygame.draw.circle(s, bg, _r(cx, cy + 8 * sc), int(13 * sc))
    for ang, ln in ((-62, 20), (-30, 28), (0, 31), (28, 28), (55, 22)):
        a = math.radians(ang)
        tx = cx + math.sin(a) * ln * sc
        ty = cy + 4 * sc - math.cos(a) * ln * sc
        pygame.draw.line(s, bg, _r(cx, cy + 6 * sc), _r(tx, ty), max(3, int(7 * sc)))


def _paint_gua(w, h):
    rng = random.Random(7)
    s = pygame.Surface((w, h))
    bg = (122, 82, 56)
    s.fill(bg)
    for _ in range(260):
        c = rng.choice([(104, 68, 46), (140, 98, 68), (96, 62, 42), (132, 90, 62)])
        pygame.draw.circle(s, c, (rng.randint(0, w), rng.randint(0, h)), rng.randint(6, 26))
    for x, y, sc in ((90, 90, 1.2), (180, 150, 1.0), (60, 200, 0.9), (400, 80, 1.1), (440, 190, 1.0)):
        _hand(s, x, y, sc, bg, rng)
    red = (150, 45, 32)
    pygame.draw.ellipse(s, red, (230, 120, 120, 56))
    pygame.draw.polygon(s, red, [(340, 128), (372, 120), (386, 146), (356, 160)])
    pygame.draw.polygon(s, bg, [(372, 148), (392, 140), (380, 156)])
    for lx in (244, 262, 318, 336):
        pygame.draw.line(s, red, (lx, 170), (lx - 2, 206), 6)
    pygame.draw.arc(s, red, (368, 130, 28, 36), 3.4, 5.6, 4)
    pygame.draw.arc(s, red, (212, 118, 40, 40), 0.2, 2.8, 4)
    _caption(s, 'LUKISAN GUA PRASEJARAH - MAROS', bg=(60, 36, 24))
    return s


def _paint_plakat(w, h):
    s = pygame.Surface((w, h))
    s.fill((140, 108, 46))
    pygame.draw.rect(s, (200, 165, 80), (0, 0, w, h), 5)
    pygame.draw.rect(s, (90, 66, 26), (10, 10, w - 20, h - 20), 2)
    f1 = pygame.font.SysFont(None, 44)
    f2 = pygame.font.SysFont(None, 24)
    t1 = f1.render('BUNG KARNO', True, (40, 26, 8))
    t2 = f2.render('Proklamator Kemerdekaan Republik Indonesia', True, (50, 34, 12))
    s.blit(t1, ((w - t1.get_width()) // 2, 20))
    s.blit(t2, ((w - t2.get_width()) // 2, 62))
    return s


ATLAS_ITEMS = [('proklamasi', 512, 340, _paint_proklamasi), ('borobudur', 512, 340, _paint_borobudur),
               ('perjuangan', 512, 340, _paint_perjuangan), ('peta', 512, 384, _paint_peta),
               ('tokoh', 512, 340, _paint_tokoh), ('rempah', 512, 340, _paint_rempah),
               ('gua', 512, 340, _paint_gua), ('fosil', 384, 512, _paint_fosil),
               ('plakat', 384, 96, _paint_plakat)]


def build_atlas():
    """Gambar semua lukisan, tempelkan jadi satu gambar besar. Hasil: (gambar, {nama: (x, y, w, h)})."""
    atlas = pygame.Surface((ATLAS_W, ATLAS_H))
    atlas.fill((0, 0, 0))
    regions = {}
    x = y = rowh = 0
    for name, w, h, fn in ATLAS_ITEMS:
        if x + w > ATLAS_W:
            x, y, rowh = 0, y + rowh, 0
        atlas.blit(fn(w, h), (x, y))
        regions[name] = (x, y, w, h)
        x += w
        rowh = max(rowh, h)
    return atlas, regions


# ============================================================
# 6. SCENE: KUMPULAN SEGITIGA BERWARNA / BERTEKSTUR
#    Tiap titik: posisi(3) normal(3) warna(3) [glow, tekstur](2) uv(2) = 13 angka
# ============================================================
class Scene:
    def __init__(self, regions):
        self.regions = regions
        self.data = array('f')
        self.solids = []         # (x, z, setengah lebar, jenis) untuk tabrakan dan denah
        self.lamps = []          # posisi lampu titik untuk shader
        self.glow = 0.0          # 1.0 = permukaan menyala sendiri (bohlam)
        self.build()

    # ---- primitif dasar ----
    def tri(self, p0, p1, p2, color, center=None, hint=None):
        n = cross(sub(p1, p0), sub(p2, p0))
        self._emit((p0, p1, p2), n, color, center, hint)

    def quad(self, p0, p1, p2, p3, color, center=None, hint=None):
        n = cross(sub(p2, p0), sub(p3, p1))
        self._emit((p0, p1, p2), n, color, center, hint)
        self._emit((p0, p2, p3), n, color, center, hint)

    def tquad(self, p0, p1, p2, p3, name, hint, glow=0.15):
        """Segi empat bertekstur. Urutan titik: kiri-bawah, kanan-bawah, kanan-atas, kiri-atas (dari sisi pengamat)."""
        x, y, w, h = self.regions[name]

        def uv(s, t):
            return ((x + s * w) / ATLAS_W, 1.0 - (y + t * h) / ATLAS_H)
        c = [uv(0, 1), uv(1, 1), uv(1, 0), uv(0, 0)]
        n = cross(sub(p2, p0), sub(p3, p1))
        self._emit((p0, p1, p2), n, (1, 1, 1), None, hint, (c[0], c[1], c[2]), 1.0, glow)
        self._emit((p0, p2, p3), n, (1, 1, 1), None, hint, (c[0], c[2], c[3]), 1.0, glow)

    def _emit(self, pts, n, color, center, hint, uvs=None, tex=0.0, glow=None):
        ln = math.sqrt(dot(n, n))
        if ln < 1e-9:
            return
        n = (n[0] / ln, n[1] / ln, n[2] / ln)
        if hint is not None:
            if dot(n, hint) < 0:
                n = (-n[0], -n[1], -n[2])
        elif center is not None:
            cx = sum(p[0] for p in pts) / 3 - center[0]
            cy = sum(p[1] for p in pts) / 3 - center[1]
            cz = sum(p[2] for p in pts) / 3 - center[2]
            if dot(n, (cx, cy, cz)) < 0:
                n = (-n[0], -n[1], -n[2])
        g = self.glow if glow is None else glow
        for i, p in enumerate(pts):
            u, v = uvs[i] if uvs else (0.0, 0.0)
            self.data.extend((p[0], p[1], p[2], n[0], n[1], n[2],
                              color[0], color[1], color[2], g, tex, u, v))

    # ---- bentuk dasar ----
    def aabb(self, x0, x1, y0, y1, z0, z1, color):
        c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        v = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
             (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        for a, b, c2, d in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                            (3, 2, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5)):
            self.quad(v[a], v[b], v[c2], v[d], color, center=c)

    def box(self, cx, cz, sx, sz, h, color, y0=0.0):
        self.aabb(cx - sx / 2, cx + sx / 2, y0, y0 + h, cz - sz / 2, cz + sz / 2, color)

    def lathe(self, cx, cz, profile, color, n=24, y0=0.0):
        colors = color if isinstance(color, list) else [color]
        for k in range(n):
            a1 = 2 * math.pi * k / n
            a2 = 2 * math.pi * (k + 1) / n
            for s, ((r1, h1), (r2, h2)) in enumerate(zip(profile, profile[1:])):
                p0 = (cx + r1 * math.cos(a1), y0 + h1, cz + r1 * math.sin(a1))
                p1 = (cx + r1 * math.cos(a2), y0 + h1, cz + r1 * math.sin(a2))
                p2 = (cx + r2 * math.cos(a2), y0 + h2, cz + r2 * math.sin(a2))
                p3 = (cx + r2 * math.cos(a1), y0 + h2, cz + r2 * math.sin(a1))
                axis = (cx, y0 + (h1 + h2) / 2, cz)
                self.quad(p0, p1, p2, p3, colors[s % len(colors)], center=axis)

    def ball(self, c, r, color, n=14):
        half = n // 2
        prof = [(r * math.sin(i * math.pi / half), r - r * math.cos(i * math.pi / half)) for i in range(half + 1)]
        self.lathe(c[0], c[2], prof, color, n, c[1] - r)

    def tube(self, a, b, ra, rb, color, n=10):
        """Tabung / kerucut terpotong dari titik a ke titik b (untuk lengan, kaki, leher)."""
        w = unit(sub(b, a))
        ref = (0.0, 1.0, 0.0) if abs(w[1]) < 0.9 else (1.0, 0.0, 0.0)
        u = unit(cross(w, ref))
        v = cross(w, u)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)

        def rp(base, r, t):
            c, s = math.cos(t), math.sin(t)
            return (base[0] + r * (c * u[0] + s * v[0]),
                    base[1] + r * (c * u[1] + s * v[1]),
                    base[2] + r * (c * u[2] + s * v[2]))
        for k in range(n):
            t1, t2 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            p0, p1, p2, p3 = rp(a, ra, t1), rp(a, ra, t2), rp(b, rb, t2), rp(b, rb, t1)
            self.quad(p0, p1, p2, p3, color, center=mid)
            self.tri(a, p0, p1, color, hint=(-w[0], -w[1], -w[2]))
            self.tri(b, p3, p2, color, hint=w)

    # ---- perabot dan pajangan ----
    def vase(self, cx, cz, y0=0.0):
        self.lathe(cx, cz, [(0.0, 0), (0.25, 0), (0.3, 0.15), (0.4, 0.4), (0.42, 0.6),
                            (0.3, 0.8), (0.15, 0.95), (0.2, 1.05)], VASE_BANDS, 24, y0)

    def column(self, cx, cz, h):
        self.box(cx, cz, 1.0, 1.0, 0.25, MARBLE)
        self.lathe(cx, cz, [(0.32, 0.25), (0.32, h - 0.25)], MARBLE, 24)
        self.box(cx, cz, 1.0, 1.0, 0.25, MARBLE, h - 0.25)

    def bench(self, cx, cz):
        self.box(cx, cz, 2.0, 0.6, 0.1, WOOD, 0.4)
        for dx in (-0.85, 0.85):
            self.box(cx + dx, cz, 0.1, 0.5, 0.4, WOOD)

    def statue(self, cx, cz):
        """Patung perunggu Bung Karno duduk di kursi kayu, memegang buku, kaki bersilang, bertopi peci.
        Menghadap ke arah -z (ke pintu masuk)."""
        # alas batu bertingkat
        self.aabb(cx - 0.85, cx + 0.85, 0.0, 0.1, cz - 0.85, cz + 0.85, STONE_L)
        self.aabb(cx - 0.75, cx + 0.75, 0.1, 0.9, cz - 0.75, cz + 0.75, STONE)
        self.aabb(cx - 0.82, cx + 0.82, 0.9, 1.0, cz - 0.82, cz + 0.82, STONE_L)
        self.tquad((cx - 0.5, 0.35, cz - 0.752), (cx + 0.5, 0.35, cz - 0.752),
                   (cx + 0.5, 0.65, cz - 0.752), (cx - 0.5, 0.65, cz - 0.752), 'plakat', (0, 0, -1), 0.1)
        y0 = 1.0

        def P(x, y, z):
            return (cx + x, y0 + y, cz + z)
        # kursi kayu
        self.aabb(cx - 0.34, cx + 0.34, y0 + 0.46, y0 + 0.52, cz - 0.27, cz + 0.37, WOOD)
        for lx in (-0.30, 0.30):
            for lz in (-0.22, 0.32):
                self.aabb(cx + lx - 0.03, cx + lx + 0.03, y0, y0 + 0.46, cz + lz - 0.03, cz + lz + 0.03, WOOD_D)
        for lx in (-0.30, 0.30):
            self.aabb(cx + lx - 0.03, cx + lx + 0.03, y0 + 0.52, y0 + 1.25, cz + 0.31, cz + 0.37, WOOD_D)
        self.aabb(cx - 0.32, cx + 0.32, y0 + 1.18, y0 + 1.26, cz + 0.30, cz + 0.38, WOOD_D)
        self.aabb(cx - 0.28, cx + 0.28, y0 + 0.64, y0 + 1.10, cz + 0.33, cz + 0.36, WOOD)
        # badan
        self.aabb(cx - 0.20, cx + 0.20, y0 + 0.52, y0 + 0.72, cz - 0.16, cz + 0.16, BRONZE_D)
        self.aabb(cx - 0.25, cx + 0.25, y0 + 0.72, y0 + 1.14, cz - 0.14, cz + 0.14, BRONZE)
        self.aabb(cx - 0.03, cx + 0.03, y0 + 0.74, y0 + 1.12, cz - 0.145, cz - 0.14, BRONZE_L)   # lajur kancing
        self.tube(P(0, 1.14, 0), P(0, 1.24, -0.01), 0.06, 0.055, BRONZE_L)
        self.ball(P(0, 1.35, -0.01), 0.115, BRONZE_L)
        self.aabb(cx - 0.015, cx + 0.015, y0 + 1.31, y0 + 1.36, cz - 0.14, cz - 0.115, BRONZE_L)   # hidung
        self.lathe(cx, cz - 0.005, [(0.118, 0.0), (0.124, 0.04), (0.112, 0.11), (0.0, 0.11)], PECI, 18, y0 + 1.40)
        # lengan memegang buku
        for sx in (-1, 1):
            self.tube(P(sx * 0.27, 1.08, 0), P(sx * 0.30, 0.82, -0.10), 0.058, 0.05, BRONZE)
            self.tube(P(sx * 0.30, 0.82, -0.10), P(sx * 0.09, 0.80, -0.30), 0.05, 0.04, BRONZE)
            self.ball(P(sx * 0.08, 0.80, -0.31), 0.045, BRONZE_L, 8)
        self.aabb(cx - 0.12, cx + 0.12, y0 + 0.77, y0 + 0.80, cz - 0.41, cz - 0.21, BOOK)
        self.aabb(cx - 0.10, cx + 0.10, y0 + 0.80, y0 + 0.83, cz - 0.39, cz - 0.23, PAGE)
        # kaki kiri: lurus ke depan
        self.tube(P(-0.12, 0.60, 0.0), P(-0.14, 0.62, -0.40), 0.085, 0.07, BRONZE_D)
        self.tube(P(-0.14, 0.62, -0.40), P(-0.14, 0.12, -0.44), 0.07, 0.052, BRONZE_D)
        self.aabb(cx - 0.20, cx - 0.08, y0, y0 + 0.12, cz - 0.64, cz - 0.38, PECI)
        # kaki kanan: bersilang di atas kaki kiri
        self.tube(P(0.12, 0.60, 0.0), P(0.14, 0.76, -0.40), 0.085, 0.07, BRONZE_D)
        self.tube(P(0.14, 0.76, -0.40), P(-0.12, 0.54, -0.52), 0.07, 0.05, BRONZE_D)
        self.tube(P(-0.12, 0.54, -0.52), P(-0.12, 0.50, -0.68), 0.055, 0.05, PECI)

    def pendant(self, x, z, y=3.2):
        """Lampu gantung: rantai, kap emas, dan bohlam yang menyala."""
        self.aabb(x - 0.02, x + 0.02, y + 0.3, ROOM_H, z - 0.02, z + 0.02, WOOD_D)
        self.lathe(x, z, [(0.32, 0.0), (0.07, 0.30)], GOLD, 16, y)
        self.glow = 1.0
        self.ball((x, y - 0.02, z), 0.15, WARM, 12)
        self.glow = 0.0
        self.lamps.append((x, y - 0.1, z))

    def ceiling_panels(self, positions, y=ROOM_H):
        self.glow = 1.0
        for x, z in positions:
            self.quad((x - 0.25, y - 0.01, z - 0.25), (x + 0.25, y - 0.01, z - 0.25),
                      (x + 0.25, y - 0.01, z + 0.25), (x - 0.25, y - 0.01, z + 0.25), WARM, hint=(0, -1, 0))
        self.glow = 0.0

    def wall(self, xa, za, xb, zb, hint):
        """Dinding dua pita: bawah gelap (0-1 m), atas terang (1-tinggi)."""
        self.quad((xa, 0, za), (xb, 0, zb), (xb, 1.0, zb), (xa, 1.0, za), WALL_LOW, hint=hint)
        self.quad((xa, 1.0, za), (xb, 1.0, zb), (xb, ROOM_H, zb), (xa, ROOM_H, za), WALL_UP, hint=hint)

    def hang(self, name, c, nrm, w, h, frame=GOLD, depth=0.1, glow=0.15):
        """Pasang lukisan/pajangan di dinding. c = titik tengah di bidang dinding, nrm = arah ke dalam ruangan."""
        f = (-nrm[0], -nrm[1], -nrm[2])
        right = cross((0.0, 1.0, 0.0), f)
        hw, hh, fm = w / 2, h / 2, 0.1

        def pt(sx, sy, off, m=0.0):
            return (c[0] + right[0] * sx * (hw + m) + nrm[0] * off,
                    c[1] + sy * (hh + m),
                    c[2] + right[2] * sx * (hw + m) + nrm[2] * off)
        cs = [pt(sx, sy, off, fm) for sx in (-1, 1) for sy in (-1, 1) for off in (0, depth)]
        self.aabb(min(p[0] for p in cs), max(p[0] for p in cs), min(p[1] for p in cs), max(p[1] for p in cs),
                  min(p[2] for p in cs), max(p[2] for p in cs), frame)
        o = depth + 0.012
        self.tquad(pt(-1, -1, o), pt(1, -1, o), pt(1, 1, o), pt(-1, 1, o), name, nrm, glow)

    # ---- pintu lengkung dan ruang di baliknya ----
    def _arc(self, n=14):
        return [(DOOR_R * math.cos(math.pi * i / n), DOOR_H + DOOR_R * math.sin(math.pi * i / n)) for i in range(n + 1)]

    def door_wall(self, z, hint_z, xa, xb):
        """Dinding dengan lubang pintu lengkung di tengahnya."""
        self.wall(xa, z, -DOOR_R, z, (0, 0, hint_z))
        self.wall(DOOR_R, z, xb, z, (0, 0, hint_z))
        pts = self._arc()
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            self.quad((a[0], a[1], z), (b[0], b[1], z), (b[0], ROOM_H, z), (a[0], ROOM_H, z),
                      WALL_UP, hint=(0, 0, hint_z))

    def door_frame(self, zz, hint_z, t=0.18):
        r, h = DOOR_R, DOOR_H
        pts = self._arc()
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            ao = (a[0] * (r + t) / r, h + (a[1] - h) * (r + t) / r)
            bo = (b[0] * (r + t) / r, h + (b[1] - h) * (r + t) / r)
            self.quad((a[0], a[1], zz), (b[0], b[1], zz), (bo[0], bo[1], zz), (ao[0], ao[1], zz),
                      GOLD, hint=(0, 0, hint_z))
        for sx in (-1, 1):
            xi, xo = sx * r, sx * (r + t)
            self.quad((xi, 0, zz), (xo, 0, zz), (xo, h, zz), (xi, h, zz), GOLD, hint=(0, 0, hint_z))

    def door(self, z, d):
        """Pintu pada dinding z. d=+1: ruang lain di sisi +z, d=-1: di sisi -z."""
        r, h = DOOR_R, DOOR_H
        zb = z + d * WALL_T
        self.door_wall(z, -d, ROOM_X0, ROOM_X1)
        self.door_wall(zb, d, -ANNEX_W, ANNEX_W)
        for sx in (-1, 1):
            self.quad((sx * r, 0, z), (sx * r, 0, zb), (sx * r, h, zb), (sx * r, h, z), WALL_UP, hint=(-sx, 0, 0))
        pts = self._arc()
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            self.quad((a[0], a[1], z), (b[0], b[1], z), (b[0], b[1], zb), (a[0], a[1], zb),
                      WALL_UP, hint=(-mx, h * 0.4 - my, 0))
        self.quad((-r, 0, z), (r, 0, z), (r, 0, zb), (-r, 0, zb), FLOOR_A, hint=(0, 1, 0))
        self.door_frame(z - d * 0.01, -d)
        self.door_frame(zb + d * 0.01, d)

    def annex(self, d, left, right):
        """Ruang di balik pintu: lantai karpet merah, lampu gantung, bendera Merah Putih di dinding ujung."""
        zb = (ROOM_Z1 if d > 0 else ROOM_Z0) + d * WALL_T
        zf = zb + d * ANNEX_D
        za, zz = min(zb, zf), max(zb, zf)
        zr, j = za, 0                                  # lantai papan catur, tepat sepanjang ruangan
        while zr < zz - 1e-6:
            z2 = min(zr + 2.0, zz)
            for i, x in enumerate(range(-4, 4, 2)):
                col = FLOOR_A if (i + j) % 2 == 0 else FLOOR_B
                self.quad((x, 0, zr), (x + 2, 0, zr), (x + 2, 0, z2), (x, 0, z2), col, hint=(0, 1, 0))
            zr, j = z2, j + 1
        self.quad((-0.9, 0.012, za), (0.9, 0.012, za), (0.9, 0.012, zz), (-0.9, 0.012, zz), CARPET, hint=(0, 1, 0))
        self.quad((-ANNEX_W, ROOM_H, za), (ANNEX_W, ROOM_H, za), (ANNEX_W, ROOM_H, zz), (-ANNEX_W, ROOM_H, zz),
                  CEILING_C, hint=(0, -1, 0))
        self.wall(-ANNEX_W, zb, -ANNEX_W, zf, (1, 0, 0))
        self.wall(ANNEX_W, zb, ANNEX_W, zf, (-1, 0, 0))
        self.wall(-ANNEX_W, zf, ANNEX_W, zf, (0, 0, -d))
        zm = (zb + zf) / 2
        self.pendant(0, zm - d * 1.0)
        self.pendant(0, zm + d * 3.0)
        self.hang(left, (-ANNEX_W, 2.2, zm), (1, 0, 0), 3.4, 2.2)
        self.hang(right, (ANNEX_W, 2.2, zm), (-1, 0, 0), 3.4, 2.2)
        # bendera Merah Putih di dinding ujung
        self.aabb(-1.75, 1.75, 1.0, 3.1, min(zf, zf - d * 0.1), max(zf, zf - d * 0.1), GOLD)
        for y0, y1, col in ((2.05, 3.0, FLAG_R), (1.1, 2.05, FLAG_W)):
            self.quad((-1.65, y0, zf - d * 0.115), (1.65, y0, zf - d * 0.115),
                      (1.65, y1, zf - d * 0.115), (-1.65, y1, zf - d * 0.115), col, hint=(0, 0, -d))

    def build(self):
        # lantai papan catur museum
        for i, x in enumerate(range(-8, 8, 2)):
            for j, z in enumerate(range(0, 20, 2)):
                col = FLOOR_A if (i + j) % 2 == 0 else FLOOR_B
                self.quad((x, 0, z), (x + 2, 0, z), (x + 2, 0, z + 2), (x, 0, z + 2), col, hint=(0, 1, 0))
        # plafon krem dengan balok kayu dan panel lampu
        self.quad((-8, ROOM_H, 0), (8, ROOM_H, 0), (8, ROOM_H, 20), (-8, ROOM_H, 20), CEILING_C, hint=(0, -1, 0))
        for z in (1.0, 7.0, 13.0, 19.0):
            self.aabb(-8, 8, ROOM_H - 0.28, ROOM_H, z - 0.15, z + 0.15, WOOD_D)
        self.ceiling_panels([(x, z) for x in (-6.5, -2.5, 2.5, 6.5) for z in (4.0, 10.0, 16.0)])
        # dinding samping
        self.wall(-8, 0, -8, 20, (1, 0, 0))
        self.wall(8, 0, 8, 20, (-1, 0, 0))
        # pintu depan dan belakang (menuju ruang lain)
        self.door(ROOM_Z1, +1)
        self.door(ROOM_Z0, -1)
        self.annex(+1, 'borobudur', 'perjuangan')
        self.annex(-1, 'proklamasi', 'rempah')
        # tiang klasik
        for x in (-4, 4):
            for z in (6, 14):
                self.column(x, z, ROOM_H)
                self.solids.append((x, z, 0.5, 'col'))
        # patung Bung Karno di tengah dan dua vas
        self.statue(0, 10)
        self.solids.append((0, 10, 0.85, 'ped'))
        for x in (-6, 6):
            self.box(x, 10, 1.2, 1.2, 1.2, PEDESTAL)
            self.vase(x, 10, 1.2)
            self.solids.append((x, 10, 0.6, 'ped'))
        self.bench(-3, 16)
        self.bench(3, 16)
        # lampu gantung
        for x, z in ((0, 4), (0, 16), (-5.5, 6), (5.5, 6), (-5.5, 14), (5.5, 14)):
            self.pendant(x, z)
        # lukisan dan pajangan sejarah
        self.hang('proklamasi', (-4.4, 2.3, 20.0), (0, 0, -1), 3.4, 2.25)
        self.hang('borobudur', (4.4, 2.3, 20.0), (0, 0, -1), 3.4, 2.25)
        self.hang('perjuangan', (-8.0, 2.3, 4.0), (1, 0, 0), 3.2, 2.1)
        self.hang('peta', (-8.0, 2.3, 10.0), (1, 0, 0), 3.6, 2.7, frame=WOOD_D, depth=0.25, glow=0.1)
        self.hang('tokoh', (-8.0, 2.3, 16.0), (1, 0, 0), 3.4, 2.25)
        self.hang('fosil', (8.0, 2.2, 4.0), (-1, 0, 0), 1.9, 2.5, frame=(0.12, 0.12, 0.15), depth=0.25, glow=0.1)
        self.hang('rempah', (8.0, 2.3, 10.0), (-1, 0, 0), 3.6, 2.35)
        self.hang('gua', (8.0, 2.3, 16.0), (-1, 0, 0), 3.4, 2.25)
        # kuota lampu shader: pakai NLAMP pertama, isi sisanya dengan lampu "jauh" bila kurang
        while len(self.lamps) < NLAMP:
            self.lamps.append((0.0, -50.0, 0.0))
        self.lamps = self.lamps[:NLAMP]


# ============================================================
# 7. KAMERA: MODE JALAN dan MODE ORBIT
# ============================================================
class Camera:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x, self.y, self.z = 0.0, EYE_H, 1.5
        self.yaw = 0.0
        self.pitch = 0.0
        self.fov = 70.0
        self.near = 0.5
        self.ortho = False
        self.mode = 'walk'
        self.target_name = 'Ruangan'
        self.target = (0.0, 1.4, 10.0)
        self.dist = 8.0

    def pos(self):
        return (self.x, self.y, self.z)

    def toggle_mode(self):
        if self.mode == 'walk':
            self.mode = 'orbit'
        else:
            self.mode = 'walk'
            self.y = EYE_H
            self.pitch = clamp(self.pitch, -1.2, 1.2)

    def focus(self, key):
        name, target, dist = TARGETS[key]
        self.mode = 'orbit'
        self.target_name, self.target, self.dist = name, target, dist
        self.pitch = -0.25

    def zoom(self, steps):
        if self.mode == 'orbit':
            self.dist = clamp(self.dist - steps * 0.6, 0.8, 12.0)
        else:
            self.fov = clamp(self.fov - steps * 4, 30, 110)

    def update(self, keys, dt, auto_on):
        shift = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        if self.mode == 'walk':
            speed = MOVE_SPEED * (2.0 if shift else 1.0)
            fx, fz = math.sin(self.yaw), math.cos(self.yaw)
            rx, rz = math.cos(self.yaw), -math.sin(self.yaw)
            if keys[pygame.K_w]:
                self.x += fx * speed * dt
                self.z += fz * speed * dt
            if keys[pygame.K_s]:
                self.x -= fx * speed * dt
                self.z -= fz * speed * dt
            if keys[pygame.K_d]:
                self.x += rx * speed * dt
                self.z += rz * speed * dt
            if keys[pygame.K_a]:
                self.x -= rx * speed * dt
                self.z -= rz * speed * dt
            self.y = EYE_H
        else:
            if keys[pygame.K_w]:
                self.dist -= 3.0 * (2.0 if shift else 1.0) * dt
            if keys[pygame.K_s]:
                self.dist += 3.0 * (2.0 if shift else 1.0) * dt
            self.dist = clamp(self.dist, 0.8, 12.0)
            if keys[pygame.K_d]:
                self.yaw += TURN_SPEED * dt
            if keys[pygame.K_a]:
                self.yaw -= TURN_SPEED * dt

        if keys[pygame.K_RIGHT]:
            self.yaw += TURN_SPEED * dt
        if keys[pygame.K_LEFT]:
            self.yaw -= TURN_SPEED * dt
        if keys[pygame.K_UP]:
            self.pitch += TURN_SPEED * dt
        if keys[pygame.K_DOWN]:
            self.pitch -= TURN_SPEED * dt
        if auto_on:
            self.yaw += AUTO_SPEED * dt
        if self.mode == 'orbit':
            self.pitch = clamp(self.pitch, -1.3, 0.5)
        else:
            self.pitch = clamp(self.pitch, -1.2, 1.2)

        if keys[pygame.K_EQUALS]:
            self.fov += 40 * dt
        if keys[pygame.K_MINUS]:
            self.fov -= 40 * dt
        self.fov = clamp(self.fov, 30, 110)
        if keys[pygame.K_RIGHTBRACKET]:
            self.near += 1.5 * dt
        if keys[pygame.K_LEFTBRACKET]:
            self.near -= 1.5 * dt
        self.near = clamp(self.near, 0.1, 6.0)

        if self.mode == 'orbit':
            cp, sp = math.cos(self.pitch), math.sin(self.pitch)
            f = (cp * math.sin(self.yaw), sp, cp * math.cos(self.yaw))
            self.x = clamp(self.target[0] - self.dist * f[0], ROOM_X0 + 0.3, ROOM_X1 - 0.3)
            self.y = clamp(self.target[1] - self.dist * f[1], 0.3, ROOM_H - 0.3)
            self.z = clamp(self.target[2] - self.dist * f[2], ROOM_Z0 + 0.3, ROOM_Z1 - 0.3)


def walkable(x, z):
    return any(r[0] <= x <= r[1] and r[2] <= z <= r[3] for r in WALK_RECTS)


def resolve_collisions(cam, scene, ox, oz):
    """Tabrakan mode jalan: tetap di daerah yang boleh dilalui (museum, pintu, ruang di baliknya)."""
    if not walkable(cam.x, cam.z):
        nx, nz = cam.x, cam.z
        if walkable(nx, oz):
            cam.z = oz
        elif walkable(ox, nz):
            cam.x = ox
        elif walkable(ox, oz):
            cam.x, cam.z = ox, oz
        else:
            r = WALK_RECTS[0]
            cam.x, cam.z = clamp(cam.x, r[0], r[1]), clamp(cam.z, r[2], r[3])
    for cx, cz, half, _ in scene.solids:
        dx, dz = cam.x - cx, cam.z - cz
        lim = half + COLLIDE_MARGIN
        if abs(dx) < lim and abs(dz) < lim:
            if lim - abs(dx) < lim - abs(dz):
                cam.x = cx + math.copysign(lim, dx if dx != 0 else 1)
            else:
                cam.z = cz + math.copysign(lim, dz if dz != 0 else 1)


# ============================================================
# 8. SHADER (program kecil yang berjalan di GPU)
# ============================================================
VERTEX_SHADER = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
in vec3 in_normal;
in vec3 in_color;
in vec2 in_fx;
in vec2 in_uv;
out vec3 v_pos;
out vec3 v_normal;
out vec3 v_color;
out vec2 v_fx;
out vec2 v_uv;
void main() {
    v_pos = in_pos;
    v_normal = in_normal;
    v_color = in_color;
    v_fx = in_fx;
    v_uv = in_uv;
    gl_Position = mvp * vec4(in_pos, 1.0);
}
"""

FRAGMENT_SHADER = """
#version 330
#define NLAMP %d
uniform vec3 cam_pos;
uniform vec3 fog_color;
uniform vec3 lamps[NLAMP];
uniform sampler2D atlas;
in vec3 v_pos;
in vec3 v_normal;
in vec3 v_color;
in vec2 v_fx;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec3 base = v_color;
    if (v_fx.y > 0.5) base = texture(atlas, v_uv).rgb;      // lukisan / pajangan
    vec3 n = normalize(v_normal);
    vec3 L = normalize(vec3(0.35, 1.0, 0.25));
    float sun = max(dot(n, L), 0.0);
    vec3 to_cam = cam_pos - v_pos;
    float d = length(to_cam);
    float head = max(dot(n, to_cam / d), 0.0) / (1.0 + 0.05 * d);
    float fill = max(-n.y, 0.0) * 0.30;                    // pantulan ke plafon
    vec3 light = vec3(0.26 + 0.14 * sun + 0.26 * head + fill);
    for (int i = 0; i < NLAMP; i++) {                      // lampu gantung
        vec3 Lv = lamps[i] - v_pos;
        float dl = length(Lv);
        float nd = max(dot(n, Lv / dl), 0.0);
        light += vec3(1.0, 0.86, 0.62) * nd * 1.1 / (1.0 + 0.15 * dl + 0.08 * dl * dl);
    }
    vec3 col = base * light;
    col = 1.0 - exp(-col * 1.25);                          // tone mapping: cegah warna terbakar putih
    col = mix(col, base, v_fx.x);                          // bohlam menyala sendiri
    float fog = clamp(d / 45.0, 0.0, 1.0);
    f_color = vec4(mix(col, fog_color, fog * 0.7), 1.0);
}
""" % NLAMP

OVERLAY_VS = """
#version 330
in vec2 in_pos;
out vec2 uv;
void main() {
    uv = in_pos * 0.5 + 0.5;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

OVERLAY_FS = """
#version 330
uniform sampler2D tex;
in vec2 uv;
out vec4 f_color;
void main() {
    f_color = texture(tex, uv);
}
"""


# ============================================================
# 9. OVERLAY: DENAH + HUD (digambar dengan Pygame, lalu jadi tekstur)
# ============================================================
def make_overlay(ctx):
    prog = ctx.program(vertex_shader=OVERLAY_VS, fragment_shader=OVERLAY_FS)
    vbo = ctx.buffer(struct.pack('8f', -1, -1, 1, -1, -1, 1, 1, 1))
    vao = ctx.vertex_array(prog, [(vbo, '2f', 'in_pos')])
    tex = ctx.texture((WIDTH, HEIGHT), 4)
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    prog['tex'].value = 0
    return prog, vao, tex


def make_scene_gpu(ctx, prog):
    """Gambar semua lukisan, bangun scene, kirim ke GPU."""
    atlas_surf, regions = build_atlas()
    atlas_tex = ctx.texture(atlas_surf.get_size(), 3, pygame.image.tobytes(atlas_surf, 'RGB', True))
    atlas_tex.build_mipmaps()
    atlas_tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
    try:
        atlas_tex.anisotropy = 4.0
    except Exception:
        pass
    scene = Scene(regions)
    vbo = ctx.buffer(scene.data.tobytes())
    vao = ctx.vertex_array(prog, [(vbo, '3f 3f 3f 2f 2f', 'in_pos', 'in_normal', 'in_color', 'in_fx', 'in_uv')])
    prog['atlas'].value = 1
    flat = [c for lamp in scene.lamps for c in lamp]
    prog['lamps'].write(struct.pack('%df' % (3 * NLAMP), *flat))
    return scene, vao, atlas_tex


def draw_text(surf, font, text, pos, color=(215, 220, 230)):
    surf.blit(font.render(text, True, (0, 0, 0)), (pos[0] + 1, pos[1] + 1))
    surf.blit(font.render(text, True, color), pos)


def draw_minimap(surf, font, cam, scene):
    """Denah dari atas: museum, dua ruang di balik pintu, kamera, frustum (biru), near plane (oranye)."""
    px, py, pw, ph, sc = WIDTH - 150, 10, 140, 190, 4.0
    mx = lambda x: px + pw / 2 + x * sc
    mz = lambda z: py + ph - 10 - (z + 10) * sc
    pygame.draw.rect(surf, (24, 28, 42, 225), (px, py, pw, ph))
    surf.set_clip((px, py, pw, ph))
    pygame.draw.rect(surf, (120, 135, 165), (mx(ROOM_X0), mz(ROOM_Z1), 16 * sc, 20 * sc), 2)
    for z0 in (ROOM_Z1 + WALL_T, ROOM_Z0 - WALL_T - ANNEX_D):
        pygame.draw.rect(surf, (80, 92, 118), (mx(-ANNEX_W), mz(z0 + ANNEX_D), 2 * ANNEX_W * sc, ANNEX_D * sc), 1)
    for z in (ROOM_Z1, ROOM_Z0):
        pygame.draw.line(surf, (24, 28, 42), (mx(-DOOR_R), mz(z)), (mx(DOOR_R), mz(z)), 3)
    for cx, cz, half, kind in scene.solids:
        pygame.draw.rect(surf, MAP_COLORS[kind],
                         (mx(cx - half), mz(cz + half), half * 2 * sc, half * 2 * sc), 1)
    aspect = WIDTH / HEIGHT
    sn, cs = math.sin(cam.yaw), math.cos(cam.yaw)
    th = math.tan(math.radians(cam.fov) / 2)

    def fp(d, sg):
        lat = half_height(cam) * aspect if cam.ortho else d * th * aspect
        return (mx(cam.x + d * sn + sg * lat * cs), mz(cam.z + d * cs - sg * lat * sn))

    n_l, n_r, f_l, f_r = fp(cam.near, -1), fp(cam.near, 1), fp(10, -1), fp(10, 1)
    pygame.draw.line(surf, (90, 170, 250), n_l, f_l)
    pygame.draw.line(surf, (90, 170, 250), n_r, f_r)
    pygame.draw.line(surf, (90, 170, 250), f_l, f_r)
    pygame.draw.line(surf, (240, 130, 70), n_l, n_r, 3)
    pygame.draw.circle(surf, (90, 170, 250), (int(mx(cam.x)), int(mz(cam.z))), 4)
    if cam.mode == 'orbit':
        tx, tz = int(mx(cam.target[0])), int(mz(cam.target[2]))
        pygame.draw.line(surf, (255, 230, 90), (tx - 4, tz), (tx + 4, tz), 2)
        pygame.draw.line(surf, (255, 230, 90), (tx, tz - 4), (tx, tz + 4), 2)
    surf.set_clip(None)
    pygame.draw.rect(surf, (90, 100, 120), (px, py, pw, ph), 1)
    surf.blit(font.render('Denah', True, (200, 205, 215)), (px + 6, py + 5))


def draw_overlay(surf, font, cam, scene, fps, wire_on, collide_on, auto_on, show_map, show_help):
    surf.fill((0, 0, 0, 0))
    ok, bad = (120, 225, 150), (245, 115, 105)
    mode = 'ORBIT: ' + cam.target_name if cam.mode == 'orbit' else 'JALAN'
    draw_text(surf, font, f'Mode: {mode}   Tampilan: {"WIREFRAME" if wire_on else "SOLID"}   FPS {fps:.0f}', (10, 8))
    draw_text(surf, font, f'Posisi ({cam.x:.1f}, {cam.z:.1f})   Yaw {math.degrees(cam.yaw) % 360:.0f}   '
                          f'Pitch {math.degrees(cam.pitch):.0f}', (10, 28))
    extra = f'   Jarak {cam.dist:.1f}' if cam.mode == 'orbit' else ''
    draw_text(surf, font, f'Proyeksi: {"Ortografik" if cam.ortho else "Perspektif"}   '
                          f'FOV {cam.fov:.0f}   Near {cam.near:.1f}{extra}', (10, 48))
    draw_text(surf, font, f'Rotasi otomatis: {"AKTIF" if auto_on else "mati"}', (10, 68), ok if auto_on else bad)
    draw_text(surf, font, f'Tabrakan: {"aktif" if collide_on else "mati"}', (200, 68), ok if collide_on else bad)
    if show_map:
        draw_minimap(surf, font, cam, scene)
    if show_help:
        c = (170, 178, 195)
        draw_text(surf, font, 'Tab mode | Spasi rotasi otomatis | 1-4 fokus objek | W/S maju-mundur atau zoom | '
                              'A/D geser atau putar', (10, HEIGHT - 44), c)
        draw_text(surf, font, 'Mouse seret putar | Scroll zoom | F wireframe | P proyeksi | X tabrakan | '
                              '-/= FOV | [/] near | M denah | R reset | H bantuan', (10, HEIGHT - 24), c)


# ============================================================
# 10. PROGRAM UTAMA
# ============================================================
def main():
    pygame.init()
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
    pygame.display.set_mode((WIDTH, HEIGHT), pygame.OPENGL | pygame.DOUBLEBUF)
    pygame.display.set_caption('Museum Sejarah Virtual - Viewing, Kamera, Proyeksi, Clipping 3D')
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 22)

    ctx = moderngl.create_context()
    prog = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)
    scene, vao, atlas_tex = make_scene_gpu(ctx, prog)
    ov_prog, ov_vao, ov_tex = make_overlay(ctx)
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    print('Jumlah segitiga:', len(scene.data) // 13 // 3)

    cam = Camera()
    collide_on, wire_on, auto_on, show_map, show_help = True, False, False, True, True
    aspect = WIDTH / HEIGHT

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.MOUSEMOTION and e.buttons[0]:
                cam.yaw += e.rel[0] * 0.005
                cam.pitch -= e.rel[1] * 0.005
            elif e.type == pygame.MOUSEWHEEL:
                cam.zoom(e.y)
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_TAB:
                    cam.toggle_mode()
                elif e.key == pygame.K_SPACE:
                    auto_on = not auto_on
                elif e.key in TARGETS:
                    cam.focus(e.key)
                elif e.key == pygame.K_p:
                    cam.ortho = not cam.ortho
                elif e.key == pygame.K_x:
                    collide_on = not collide_on
                elif e.key == pygame.K_f:
                    wire_on = not wire_on
                elif e.key == pygame.K_m:
                    show_map = not show_map
                elif e.key == pygame.K_h:
                    show_help = not show_help
                elif e.key == pygame.K_r:
                    cam.reset()
                    auto_on = False

        ox, oz = cam.x, cam.z
        cam.update(pygame.key.get_pressed(), dt, auto_on)
        if collide_on and cam.mode == 'walk':
            resolve_collisions(cam, scene, ox, oz)

        # --- viewing + proyeksi dihitung sendiri, lalu dikirim ke GPU ---
        V = view_matrix(cam.pos(), cam.yaw, cam.pitch)
        if cam.ortho:
            P = orthographic(half_height(cam), aspect, cam.near, FAR)
        else:
            P = perspective(cam.fov, aspect, cam.near, FAR)
        prog['mvp'].write(to_gl(mat_mul(P, V)))
        prog['cam_pos'].value = cam.pos()
        prog['fog_color'].value = BG

        ctx.wireframe = wire_on
        if wire_on:
            ctx.disable(moderngl.DEPTH_TEST)
        else:
            ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        ctx.clear(BG[0], BG[1], BG[2], 1.0)
        atlas_tex.use(1)
        vao.render(moderngl.TRIANGLES)

        # --- overlay denah + HUD ---
        draw_overlay(overlay, font, cam, scene, clock.get_fps(), wire_on, collide_on, auto_on, show_map, show_help)
        ov_tex.write(pygame.image.tobytes(overlay, 'RGBA', True))
        ctx.wireframe = False
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        ov_tex.use(0)
        ov_vao.render(moderngl.TRIANGLE_STRIP)

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == '__main__':
    main()