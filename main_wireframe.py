import math
import sys
import pygame

# ============================================================
# 1. KONFIGURASI
# ============================================================
WIDTH, HEIGHT = 960, 600
FPS = 60

ROOM_X0, ROOM_X1 = -8.0, 8.0     # batas ruangan (sumbu x)
ROOM_Z0, ROOM_Z1 = 0.0, 20.0     # batas ruangan (sumbu z)
ROOM_H = 4.0                     # tinggi dinding
EYE_H = 1.7                      # tinggi mata kamera
MOVE_SPEED = 4.0                 # satuan dunia per detik
TURN_SPEED = 1.8                 # radian per detik
FAR = 60.0                       # jarak far plane
COLLIDE_MARGIN = 0.6             # jarak aman kamera dari dinding/objek

BG = (12, 14, 22)
COLORS = {
    'floor': (70, 80, 100),
    'wall': (120, 135, 165),
    'col': (60, 200, 150),
    'ped': (230, 120, 70),
    'statue': (150, 140, 240),
    'frame': (90, 170, 250),
    'door': (240, 200, 80),
}
WIDTHS = {'floor': 1, 'wall': 1}   # lainnya digambar tebal 2


# ============================================================
# 2. VEKTOR DAN MATRIKS 4x4
# ============================================================
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def mat_mul(a, b):
    """Perkalian dua matriks 4x4 (menggabungkan transformasi)."""
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)]


def transform_all(m, verts):
    """Kalikan matriks m dengan semua titik (x, y, z, 1). Hasil: (x, y, z, w)."""
    r0, r1, r2, r3 = m
    out = []
    for x, y, z in verts:
        out.append((r0[0] * x + r0[1] * y + r0[2] * z + r0[3],
                    r1[0] * x + r1[1] * y + r1[2] * z + r1[3],
                    r2[0] * x + r2[1] * y + r2[2] * z + r2[3],
                    r3[0] * x + r3[1] * y + r3[2] * z + r3[3]))
    return out


# ============================================================
# 3. VIEWING: MATRIKS KAMERA
# ============================================================
def view_matrix(pos, yaw, pitch):
    """Matriks viewing: memindahkan dunia ke 'ruang kamera'.
    Di ruang kamera: x = kanan, y = atas, z = depan (searah pandangan)."""
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    f = (cp * sy, sp, cp * cy)          # arah pandang (forward)
    r = (cy, 0.0, -sy)                  # arah kanan (right)
    u = cross(f, r)                     # arah atas (up)
    return [[r[0], r[1], r[2], -dot(r, pos)],
            [u[0], u[1], u[2], -dot(u, pos)],
            [f[0], f[1], f[2], -dot(f, pos)],
            [0.0, 0.0, 0.0, 1.0]]


# ============================================================
# 4. PROYEKSI
# ============================================================
def perspective(fov_deg, aspect, near, far):
    """Proyeksi perspektif: benda jauh tampak lebih kecil (w = jarak z)."""
    t = math.tan(math.radians(fov_deg) / 2)
    a = (far + near) / (far - near)
    b = -2 * far * near / (far - near)
    return [[1 / (aspect * t), 0, 0, 0],
            [0, 1 / t, 0, 0],
            [0, 0, a, b],
            [0, 0, 1, 0]]


def orthographic(half_h, aspect, near, far):
    """Proyeksi ortografik: ukuran benda tidak bergantung jarak (w = 1)."""
    return [[1 / (aspect * half_h), 0, 0, 0],
            [0, 1 / half_h, 0, 0],
            [0, 0, 2 / (far - near), -(far + near) / (far - near)],
            [0, 0, 0, 1]]


# ============================================================
# 5. CLIPPING 3D (Liang-Barsky di ruang clip, sebelum pembagian w)
# ============================================================
PLANES = ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1))   # kiri, kanan, bawah, atas, near, far


def lerp4(p, q, t):
    return tuple(p[i] + (q[i] - p[i]) * t for i in range(4))


def clip_line(p0, p1):
    """Potong garis p0-p1 terhadap 6 bidang frustum (-w <= x,y,z <= w).
    Mengembalikan (a, b, terpotong) atau None bila garis sepenuhnya di luar."""
    t0, t1 = 0.0, 1.0
    for axis, sign in PLANES:
        d0 = p0[3] + sign * p0[axis]    # jarak titik 0 ke bidang (>= 0 berarti di dalam)
        d1 = p1[3] + sign * p1[axis]
        if d0 < 0 and d1 < 0:
            return None                  # kedua ujung di luar: buang
        if d0 < 0:
            t0 = max(t0, d0 / (d0 - d1))  # ujung awal di luar: majukan titik awal
        elif d1 < 0:
            t1 = min(t1, d0 / (d0 - d1))  # ujung akhir di luar: mundurkan titik akhir
    if t0 > t1:
        return None
    return lerp4(p0, p1, t0), lerp4(p0, p1, t1), (t0 > 0.0 or t1 < 1.0)


def to_screen(p):
    """Pembagian w (perspective divide) lalu viewport: koordinat NDC -> piksel."""
    w = p[3] if abs(p[3]) > 1e-3 else 1e-3
    x = (p[0] / w + 1) / 2 * WIDTH
    y = (1 - p[1] / w) / 2 * HEIGHT
    return int(clamp(x, -1e5, 1e5)), int(clamp(y, -1e5, 1e5))


# ============================================================
# 6. SCENE: RUANGAN MUSEUM (kumpulan titik dan sisi)
# ============================================================
class Scene:
    def __init__(self):
        self.verts = []        # daftar titik (x, y, z)
        self.index = {}        # untuk menghindari titik ganda
        self.edges = []        # daftar sisi: (indeks titik 1, indeks titik 2, jenis)
        self.solids = []       # objek padat untuk tabrakan & denah: (x, z, setengah lebar, jenis)
        self.build()

    def vert(self, x, y, z):
        key = (round(x, 4), round(y, 4), round(z, 4))
        if key not in self.index:
            self.index[key] = len(self.verts)
            self.verts.append(key)
        return self.index[key]

    def line(self, a, b, kind):
        self.edges.append((self.vert(*a), self.vert(*b), kind))

    def box(self, cx, cz, sx, sz, h, kind, y0=0.0):
        x0, x1, z0, z1, y1 = cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2, y0 + h
        b = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]
        t = [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        for i in range(4):
            j = (i + 1) % 4
            self.line(b[i], b[j], kind)
            self.line(t[i], t[j], kind)
            self.line(b[i], t[i], kind)

    def pyramid(self, cx, cz, s, h, kind, y0=0.0):
        hf = s / 2
        b = [(cx - hf, y0, cz - hf), (cx + hf, y0, cz - hf),
             (cx + hf, y0, cz + hf), (cx - hf, y0, cz + hf)]
        apex = (cx, y0 + h, cz)
        for i in range(4):
            self.line(b[i], b[(i + 1) % 4], kind)
            self.line(b[i], apex, kind)

    def frame(self, pts, kind):
        for i in range(4):
            self.line(pts[i], pts[(i + 1) % 4], kind)

    # ---------- bentuk-bentuk museum ----------
    def ring(self, cx, y, cz, r, kind, n=12):
        """Lingkaran datar (dari n garis) pada ketinggian y."""
        pts = [(cx + r * math.cos(2 * math.pi * i / n), y,
                cz + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        for i in range(n):
            self.line(pts[i], pts[(i + 1) % n], kind)

    def lathe(self, cx, cz, profile, kind, n=12, y0=0.0):
        """Benda bundar (vas, tiang, kepala) dari profil [(radius, tinggi), ...]."""
        for r, y in profile:
            if r > 0:
                self.ring(cx, y0 + y, cz, r, kind, n)
        for k in range(n):
            a = 2 * math.pi * k / n
            for (r1, y1), (r2, y2) in zip(profile, profile[1:]):
                self.line((cx + r1 * math.cos(a), y0 + y1, cz + r1 * math.sin(a)),
                          (cx + r2 * math.cos(a), y0 + y2, cz + r2 * math.sin(a)), kind)

    def vase(self, cx, cz, kind, y0=0.0):
        self.lathe(cx, cz, [(0.0, 0), (0.25, 0), (0.3, 0.15), (0.4, 0.5),
                            (0.3, 0.8), (0.15, 0.95), (0.2, 1.05)], kind, 10, y0)

    def bust(self, cx, cz, kind, y0=0.0):
        """Patung dada: bahu (kerucut terpotong), leher, kepala bulat."""
        self.lathe(cx, cz, [(0.35, 0), (0.3, 0.3), (0.12, 0.45)], kind, 10, y0)
        R, hy = 0.2, y0 + 0.45
        head = [(R * math.sin(a), R - R * math.cos(a)) for a in
                [i * math.pi / 6 for i in range(7)]]
        self.lathe(cx, cz, head, kind, 10, hy)

    def column(self, cx, cz, h, kind):
        """Tiang klasik: alas, batang bundar, kepala tiang."""
        self.box(cx, cz, 1.0, 1.0, 0.25, kind)
        self.lathe(cx, cz, [(0.32, 0.25), (0.32, h - 0.25)], kind, 12)
        self.box(cx, cz, 1.0, 1.0, 0.25, kind, h - 0.25)

    def bench(self, cx, cz, kind):
        self.box(cx, cz, 2.0, 0.6, 0.1, kind, 0.4)           # dudukan
        for dx in (-0.85, 0.85):
            self.box(cx + dx, cz, 0.1, 0.5, 0.4, kind)       # kaki

    def arch(self, cx, z, r, h, kind, n=10):
        """Pintu lengkung: dua sisi tegak dan setengah lingkaran di atas."""
        self.line((cx - r, 0, z), (cx - r, h, z), kind)
        self.line((cx + r, 0, z), (cx + r, h, z), kind)
        pts = [(cx + r * math.cos(math.pi * i / n), h + r * math.sin(math.pi * i / n), z)
               for i in range(n + 1)]
        for i in range(n):
            self.line(pts[i], pts[i + 1], kind)

    def build(self):
        for x in range(-8, 9, 2):                       # lantai
            self.line((x, 0, 0), (x, 0, 20), 'floor')
        for z in range(0, 21, 2):
            self.line((-8, 0, z), (8, 0, z), 'floor')
        for zz in (0.0, 20.0):                          # dinding depan & belakang
            for x in range(-8, 9, 2):
                self.line((x, 0, zz), (x, ROOM_H, zz), 'wall')
            for y in (0, 2, 4):
                self.line((-8, y, zz), (8, y, zz), 'wall')
        for xx in (-8.0, 8.0):                          # dinding kiri & kanan
            for z in range(0, 21, 2):
                self.line((xx, 0, z), (xx, ROOM_H, z), 'wall')
            for y in (0, 2, 4):
                self.line((xx, y, 0), (xx, y, 20), 'wall')
        for x in (-4, 4):                               # 4 tiang klasik
            for z in (6, 14):
                self.column(x, z, ROOM_H, 'col')
                self.solids.append((x, z, 0.5, 'col'))
        for x, shape in ((-6, 'vase'), (0, 'bust'), (6, 'vase')):   # 3 pajangan
            self.box(x, 10, 1.2, 1.2, 1.2, 'ped')       # alas tetap
            if shape == 'vase':
                self.vase(x, 10, 'statue', 1.2)
            else:
                self.bust(x, 10, 'statue', 1.2)
            self.solids.append((x, 10, 0.6, 'ped'))
        self.bench(-3, 16, 'ped')                       # bangku pengunjung
        self.bench(3, 16, 'ped')
        self.arch(0, 19.98, 1.2, 2.2, 'door')           # pintu lengkung di dinding belakang
        self.frame([(-5, 1.2, 19.98), (-2, 1.2, 19.98), (-2, 3.2, 19.98), (-5, 3.2, 19.98)], 'frame')
        self.frame([(2, 1.2, 19.98), (5, 1.2, 19.98), (5, 3.2, 19.98), (2, 3.2, 19.98)], 'frame')
        self.frame([(-7.98, 1.2, 8), (-7.98, 1.2, 12), (-7.98, 3.2, 12), (-7.98, 3.2, 8)], 'frame')
        self.frame([(7.98, 1.2, 8), (7.98, 1.2, 12), (7.98, 3.2, 12), (7.98, 3.2, 8)], 'frame')
        self.frame([(-1, 0, 0.02), (1, 0, 0.02), (1, 2.6, 0.02), (-1, 2.6, 0.02)], 'door')


# ============================================================
# 7. KAMERA
# ============================================================
class Camera:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x, self.y, self.z = 0.0, EYE_H, 1.5
        self.yaw = 0.0          # menoleh kiri/kanan (radian)
        self.pitch = 0.0        # mendongak atas/bawah (radian)
        self.fov = 70.0         # sudut pandang (derajat)
        self.near = 0.5         # jarak near plane
        self.ortho = False

    def pos(self):
        return (self.x, self.y, self.z)

    def update(self, keys, dt):
        speed = MOVE_SPEED * (2.0 if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] else 1.0)
        fx, fz = math.sin(self.yaw), math.cos(self.yaw)     # maju (arah horizontal)
        rx, rz = math.cos(self.yaw), -math.sin(self.yaw)    # kanan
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
        if keys[pygame.K_RIGHT]:
            self.yaw += TURN_SPEED * dt
        if keys[pygame.K_LEFT]:
            self.yaw -= TURN_SPEED * dt
        if keys[pygame.K_UP]:
            self.pitch += TURN_SPEED * dt
        if keys[pygame.K_DOWN]:
            self.pitch -= TURN_SPEED * dt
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


def resolve_collisions(cam, scene):
    """Tabrakan sederhana: tahan kamera di dalam ruangan dan di luar objek padat."""
    m = COLLIDE_MARGIN
    cam.x = clamp(cam.x, ROOM_X0 + m, ROOM_X1 - m)
    cam.z = clamp(cam.z, ROOM_Z0 + m, ROOM_Z1 - m)
    for cx, cz, half, _ in scene.solids:
        dx, dz = cam.x - cx, cam.z - cz
        lim = half + m
        if abs(dx) < lim and abs(dz) < lim:
            if lim - abs(dx) < lim - abs(dz):
                cam.x = cx + math.copysign(lim, dx if dx != 0 else 1)
            else:
                cam.z = cz + math.copysign(lim, dz if dz != 0 else 1)


# ============================================================
# 8. RENDER: SELURUH PIPELINE DIJALANKAN DI SINI
# ============================================================
def half_height(cam):
    """Setengah tinggi pandang untuk proyeksi ortografik (disamakan dengan FOV)."""
    return 6 * math.tan(math.radians(cam.fov) / 2)


def render_scene(screen, scene, cam, clip_on):
    aspect = WIDTH / HEIGHT
    V = view_matrix(cam.pos(), cam.yaw, cam.pitch)                   # 1. viewing
    if cam.ortho:                                                    # 2. proyeksi
        P = orthographic(half_height(cam), aspect, cam.near, FAR)
    else:
        P = perspective(cam.fov, aspect, cam.near, FAR)
    clipv = transform_all(mat_mul(P, V), scene.verts)                # titik di ruang clip
    clipped = culled = 0
    for i, j, kind in scene.edges:
        p0, p1 = clipv[i], clipv[j]
        if clip_on:                                                  # 3. clipping
            res = clip_line(p0, p1)
            if res is None:
                culled += 1
                continue
            p0, p1, was_cut = res
            if was_cut:
                clipped += 1
        a, b = to_screen(p0), to_screen(p1)                          # 4. w + viewport
        fade = 1.0 if cam.ortho else clamp(1.15 - (p0[3] + p1[3]) / 2 / 30, 0.3, 1.0)
        base = COLORS[kind]
        color = (int(base[0] * fade), int(base[1] * fade), int(base[2] * fade))
        pygame.draw.line(screen, color, a, b, WIDTHS.get(kind, 2))
    return len(scene.edges), clipped, culled


def draw_minimap(screen, font, cam, scene):
    """Denah dari atas: posisi kamera, frustum, dan near plane (garis oranye)."""
    px, py, pw, ph, sc = WIDTH - 150, 10, 140, 172, 6.0
    mx = lambda x: px + pw / 2 + x * sc
    mz = lambda z: py + ph - 12 - z * sc
    pygame.draw.rect(screen, (24, 28, 42), (px, py, pw, ph))
    screen.set_clip((px, py, pw, ph))
    pygame.draw.rect(screen, (120, 135, 165), (mx(ROOM_X0), mz(ROOM_Z1), 16 * sc, 20 * sc), 2)
    for cx, cz, half, kind in scene.solids:
        pygame.draw.rect(screen, COLORS[kind], (mx(cx - half), mz(cz + half), half * 2 * sc, half * 2 * sc), 1)
    aspect = WIDTH / HEIGHT
    sn, cs = math.sin(cam.yaw), math.cos(cam.yaw)
    th = math.tan(math.radians(cam.fov) / 2)

    def fp(d, sg):
        lat = half_height(cam) * aspect if cam.ortho else d * th * aspect
        return (mx(cam.x + d * sn + sg * lat * cs), mz(cam.z + d * cs - sg * lat * sn))

    n_l, n_r, f_l, f_r = fp(cam.near, -1), fp(cam.near, 1), fp(10, -1), fp(10, 1)
    pygame.draw.line(screen, (90, 170, 250), n_l, f_l)
    pygame.draw.line(screen, (90, 170, 250), n_r, f_r)
    pygame.draw.line(screen, (90, 170, 250), f_l, f_r)
    pygame.draw.line(screen, (240, 130, 70), n_l, n_r, 3)
    pygame.draw.circle(screen, (90, 170, 250), (int(mx(cam.x)), int(mz(cam.z))), 4)
    screen.set_clip(None)
    pygame.draw.rect(screen, (90, 100, 120), (px, py, pw, ph), 1)
    screen.blit(font.render('Denah', True, (200, 205, 215)), (px + 6, py + 5))


def draw_text(screen, font, text, pos, color=(215, 220, 230)):
    screen.blit(font.render(text, True, (0, 0, 0)), (pos[0] + 1, pos[1] + 1))
    screen.blit(font.render(text, True, color), pos)


def draw_hud(screen, font, cam, clock, clip_on, collide_on, stats, show_help):
    total, clipped, culled = stats
    mode = 'Ortografik' if cam.ortho else 'Perspektif'
    draw_text(screen, font, f'Posisi ({cam.x:.1f}, {cam.z:.1f})  Yaw {math.degrees(cam.yaw) % 360:.0f}   '
                            f'Pitch {math.degrees(cam.pitch):.0f}   FPS {clock.get_fps():.0f}', (10, 8))
    draw_text(screen, font, f'Proyeksi: {mode}   FOV {cam.fov:.0f}   Near {cam.near:.1f}', (10, 28))
    ok, bad = (120, 225, 150), (245, 115, 105)
    draw_text(screen, font, f"Clipping: {'AKTIF' if clip_on else 'MATI'}", (10, 48), ok if clip_on else bad)
    draw_text(screen, font, f"Tabrakan: {'aktif' if collide_on else 'mati'}", (150, 48), ok if collide_on else bad)
    if clip_on:
        info = f'Garis: {total} | terpotong {clipped} | dibuang {culled}'
    else:
        info = f'Garis: {total} | tanpa clipping (garis di belakang kamera ikut tergambar)'
    draw_text(screen, font, info, (10, 68))
    if show_help:
        draw_text(screen, font, 'WASD jalan | Panah menoleh | P proyeksi | C clipping | X tabrakan | '
                                '-/= FOV | [/] near | M denah | R reset | H bantuan',
                  (10, HEIGHT - 24), (170, 178, 195))


# ============================================================
# 9. PROGRAM UTAMA
# ============================================================
def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption('Museum Virtual Wireframe - Viewing, Kamera, Proyeksi, Clipping 3D')
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 22)

    scene, cam = Scene(), Camera()
    clip_on, collide_on, show_map, show_help = True, True, True, True

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_p:
                    cam.ortho = not cam.ortho
                elif e.key == pygame.K_c:
                    clip_on = not clip_on
                elif e.key == pygame.K_x:
                    collide_on = not collide_on
                elif e.key == pygame.K_m:
                    show_map = not show_map
                elif e.key == pygame.K_h:
                    show_help = not show_help
                elif e.key == pygame.K_r:
                    cam.reset()

        cam.update(pygame.key.get_pressed(), dt)
        if collide_on:
            resolve_collisions(cam, scene)

        screen.fill(BG)
        stats = render_scene(screen, scene, cam, clip_on)
        if show_map:
            draw_minimap(screen, font, cam, scene)
        draw_hud(screen, font, cam, clock, clip_on, collide_on, stats, show_help)
        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == '__main__':
    main()