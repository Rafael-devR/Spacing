# Cultivo (docs/design/ESTUFA.md): o canteiro, o solo (seco e molhado) e a batata em cada estágio. Um nó por peça, todos na
# origem; o código põe o canteiro numa célula da estufa e mostra o solo e o estágio da planta por cima (spacing-app/src/greenhouse.rs).
# Espaço local, coordenadas do jogo (lib.G): a célula vai de -0.5 a 0.5 em x e z, y = 0 é o topo do piso da estufa.
# A terra fica em y ≈ 0.40 e as plantas nascem dali. A luz de estado do canteiro é a malha `fx_led` (o código pinta).
#   canteiro: bandeja moldada de cantos redondos, pé escuro recuado, aro de metal, mangueira de gotejamento e painel de estado
#   solo:     superfície com leira no meio, sulcos e torrões; o molhado é mais escuro e brilha
#   batata:   hastes curvas com folhas compostas (folíolos dobrados na nervura); as folhas são lâminas de uma face só, que o
#             jogo desenha dos dois lados. Orçamento: canteiro 1400 triângulos, solo 500, planta 2200.
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import lib  # noqa: E402  (primeiro: é ele que traz o bpy, o bmesh e o mathutils)
import bpy  # noqa: E402
from mathutils import Vector, noise  # noqa: E402

out, _ = lib.args()
lib.reset()

WHITE = '#d6d2c8'
GREY = '#8d9097'
METAL = '#b4b8bf'
DARK = '#23262d'
HOSE = '#2b2e35'
ORANGE = '#ff5b1f'
INNER = '#8b8e95'
SOIL_DRY = ('#6b4a34', '#a87a56')  # fundo do sulco, crista
SOIL_WET = ('#3a2416', '#754a2d')
GREENS = ('#3f8a35', '#4f9c3d', '#5dab46', '#37803a')
YOUNG = '#83c255'
OLD = '#a9a83f'
STEM = '#6a9a48'
STEM_LOW = '#5f7a3c'
DRYS = ('#cfae52', '#b88f4a', '#b9b052', '#a57c48')
DRY_STEM = '#a08248'
TUBER = '#cf9f61'
TUBER_D = '#7d5535'
PETAL = '#f4effc'
LILAC = '#b79be0'
POLLEN = '#f5b81f'

UP = Vector((0, 1, 0))
made = []


# ---------------------------------------------------------------- ajudantes
def mix(a, b, t):
    """mistura duas cores (hex ou rgb)"""
    a = lib.hex_rgb(a) if isinstance(a, str) else a
    b = lib.hex_rgb(b) if isinstance(b, str) else b
    t = max(0.0, min(1.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def shade(c, k):
    c = lib.hex_rgb(c) if isinstance(c, str) else c
    return tuple(min(1.0, max(0.0, x * k)) for x in c)


class Malha:
    """junta pedaços com cor por vértice e acabamento por face, e vira um objeto só no fim"""

    def __init__(self):
        self.v, self.c, self.f, self.a = [], [], [], []

    def add(self, verts, colors, faces, fim=lib.FOSCO):
        b = len(self.v)
        self.v += [Vector(p) for p in verts]
        self.c += [mix(c, c, 0) for c in colors]
        self.f += [tuple(b + i for i in f) for f in faces]
        self.a += [fim] * len(faces)

    def tube(self, pts, radii, colors, sides=5, fim=lib.FOSCO, cap=False):
        """tubo por uma lista de pontos, com o raio e a cor de cada um"""
        verts, cols, faces = [], [], []
        ref = None
        n = len(pts)
        for i, p in enumerate(pts):
            d = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            if ref is None:
                ref = d.cross(Vector((0.31, 0.2, 0.93))).normalized()
            ref = (ref - d * ref.dot(d)).normalized()  # leva o mesmo lado ao longo do tubo: não torce
            w = d.cross(ref)
            for k in range(sides):
                a = 2 * math.pi * k / sides
                verts.append(p + (ref * math.cos(a) + w * math.sin(a)) * radii[i])
                cols.append(colors[i])
        for i in range(n - 1):
            for k in range(sides):
                k2 = (k + 1) % sides
                faces.append((i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k))
        if cap:
            faces.append(tuple(range(sides))[::-1])
            faces.append(tuple((n - 1) * sides + k for k in range(sides)))
        self.add(verts, cols, faces, fim)

    def fit(self, half):
        """aperta para dentro da célula o que passou de `half` do centro"""
        m = max(max(abs(p.x), abs(p.z)) for p in self.v)
        return min(1.0, half / m)

    def obj(self, name, angle):
        me = bpy.data.meshes.new(name)
        me.from_pydata([lib.G(*p) for p in self.v], [], self.f)
        me.update()
        col = me.color_attributes.new('Col', 'BYTE_COLOR', 'CORNER')
        for p in me.polygons:
            for li in p.loop_indices:
                col.data[li].color_srgb = (*self.c[me.loops[li].vertex_index], self.a[p.index])
        me.color_attributes.active_color = col
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return lib.smooth(o, angle) if angle else o


def node(name, body, ao=0.0, dist=0.3, extra=()):
    root = lib.gempty(name, 0, 0, 0)
    b = lib.join(f'body_{name}', body)
    if ao:
        lib.bake_ao(b, strength=ao, distance=dist, samples=32)
    bpy.context.view_layer.update()
    for o in [b, *extra]:
        lib.parent(o, root)
        made.append(o)
    print('PARTE', name, lib.stats([b, *extra]))
    return root


def box(name, x0, y0, z0, x1, y1, z1, color, bev=0.012, fim=lib.FOSCO):
    """caixa chanfrada com a luz pegando na quina"""
    return lib.smooth(lib.gbox(name, x0, y0, z0, x1, y1, z1, color, vary=0.0, bev=bev, fim=fim), 50)


def bezier(a, b, c, d, n):
    r = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        r.append(a * u ** 3 + b * 3 * u * u * t + c * 3 * u * t * t + d * t ** 3)
    return r


# ---------------------------------------------------------------- canteiro
def ring(half, rad, y, seg=4):
    """contorno quadrado de cantos redondos, com um ponto no meio de cada lado"""
    pts = []
    c = half - rad
    for q in range(4):
        a0 = q * math.pi / 2
        for k in range(seg + 1):
            a = a0 + k / seg * math.pi / 2
            cx, cz = c * (1 if q in (0, 3) else -1), c * (1 if q in (0, 1) else -1)
            pts.append(Vector((cx + rad * math.cos(a), y, cz + rad * math.sin(a))))
        am = a0 + math.pi / 2
        pts.append(Vector((half * round(math.cos(am)), y, half * round(math.sin(am)))))
    return pts


def loft(name, rows, angle=40, cap=False):
    """casca pelos contornos (meia largura, raio, altura); cada linha dá a cor e o acabamento da faixa que começa nela"""
    m = Malha()
    n = 24
    for r0, r1 in zip(rows, rows[1:]):
        a, b = ring(*r0[:3]), ring(*r1[:3])
        m.add(a + b, [r0[3]] * (2 * n), [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], r0[4])
    if cap:
        last = rows[-1]
        m.add(ring(*last[:3]) + [Vector((0, last[2], 0))], [last[3]] * (n + 1), [(i, n, (i + 1) % n) for i in range(n)], last[4])
    o = m.obj(name, 0)
    # solda as faixas para o liso passar de uma para a outra
    lib.active(o)
    bm = lib.bmesh.new()
    bm.from_mesh(o.data)
    lib.bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bm.to_mesh(o.data)
    bm.free()
    return lib.smooth(o, angle)


satin = lib.tinta(0.35)
aro = lib.metal(0.5)
parts = [loft('tray', [
    (0.415, 0.07, 0.0, DARK, lib.FOSCO),
    (0.415, 0.07, 0.07, DARK, lib.FOSCO),      # pé recuado: a bandeja parece flutuar
    (0.450, 0.09, 0.07, WHITE, satin),
    (0.470, 0.10, 0.09, WHITE, satin),
    (0.476, 0.10, 0.345, DARK, lib.FOSCO),     # junta entre a bandeja e o aro
    (0.462, 0.09, 0.350, DARK, lib.FOSCO),
    (0.462, 0.09, 0.366, METAL, aro),
    (0.480, 0.10, 0.366, METAL, aro),
    (0.490, 0.11, 0.378, METAL, aro),
    (0.490, 0.11, 0.432, METAL, aro),
    (0.478, 0.10, 0.446, METAL, aro),
    (0.424, 0.06, 0.446, METAL, aro),
    (0.412, 0.05, 0.434, INNER, lib.FOSCO),
    (0.402, 0.05, 0.255, INNER, lib.FOSCO),
], cap=True)]

# mangueira de gotejamento: dá a volta por dentro do aro e sai por trás
P = 0.362
hose = [Vector(p) for p in ((-0.10, 0.425, -P), (-P + 0.07, 0.425, -P), (-P + 0.02, 0.425, -P + 0.02), (-P, 0.425, -P + 0.07),
                            (-P, 0.425, P - 0.07), (-P + 0.02, 0.425, P - 0.02), (-P + 0.07, 0.425, P),
                            (P - 0.07, 0.425, P), (P - 0.02, 0.425, P - 0.02), (P, 0.425, P - 0.07),
                            (P, 0.425, -P + 0.07), (P - 0.02, 0.425, -P + 0.02), (P - 0.07, 0.425, -P), (0.10, 0.425, -P))]
m = Malha()
m.tube(hose, [0.017] * len(hose), [HOSE] * len(hose), sides=6, fim=lib.tinta(0.5))
parts.append(m.obj('hose', 70))
# registro atrás, onde a água entra
parts.append(box('valve', -0.12, 0.405, -0.40, 0.12, 0.465, -0.335, GREY, fim=lib.tinta(0.4)))
# gotejadores: luvas na mangueira com o bico virado para a terra
for x, z in ((-P, -0.17), (-P, 0.17), (P, -0.17), (P, 0.17), (-0.18, P), (0.18, P)):
    along = Vector((0, 0, 0.026)) if abs(x) == P else Vector((0.026, 0, 0))
    c = Vector((x, 0.425, z))
    m = Malha()
    m.tube([c - along, c + along], [0.026, 0.026], [GREY, GREY], sides=8, fim=lib.tinta(0.4), cap=True)
    parts.append(m.obj('drip', 50))
# presilhas laranja: mordem o aro e seguram a mangueira
for sx in (-1, 1):
    xs = sorted((sx * 0.466, sx * 0.338))
    parts.append(box('clip', xs[0], 0.434, -0.026, xs[1], 0.461, 0.026, ORANGE, bev=0.008, fim=lib.tinta(0.4)))
parts.append(box('clip', -0.026, 0.434, 0.338, 0.026, 0.461, 0.466, ORANGE, bev=0.008, fim=lib.tinta(0.4)))
# painel de estado na frente, e a placa de encaixe da pega
parts.append(box('panel', 0.10, 0.17, 0.460, 0.36, 0.29, 0.488, DARK, bev=0.010, fim=lib.tinta(0.55)))
for k in range(3):
    parts.append(lib.gbox('bar', 0.135 + k * 0.035, 0.205, 0.482, 0.155 + k * 0.035, 0.225 + k * 0.015, 0.492, GREY, vary=0))
parts.append(box('grip', -0.34, 0.19, 0.460, -0.06, 0.27, 0.484, GREY, bev=0.010, fim=lib.tinta(0.3)))
parts.append(lib.gbox('slot', -0.31, 0.215, 0.478, -0.09, 0.245, 0.488, DARK, vary=0))
led = lib.gbox('fx_led', 0.28, 0.207, 0.482, 0.326, 0.253, 0.498, '#7fe08a', vary=0.0)
node('planter', parts, ao=0.6, extra=(led,))


# ---------------------------------------------------------------- solo
def soil_h(x, z):
    """altura da terra: leira no meio, sulcos em volta dela e um pouco de ruído"""
    r = math.hypot(x, z * 0.8)
    hill = 0.035 * math.exp(-(r / 0.19) ** 2)
    fur = 0.013 * math.cos((x + 0.12 * z + 0.05 * noise.noise(Vector((x * 4, z * 4, 9)))) * 2 * math.pi / 0.19)
    ns = 0.010 * noise.noise(Vector((x * 11, z * 11, 3.1)))
    return 0.396 + hill + fur + ns


def soil(name, colors, fim, seed):
    rnd = random.Random(seed)
    n, a = 12, 0.408
    w = n + 1
    m = Malha()
    verts, cols, faces = [], [], []
    for j in range(w):
        for i in range(w):
            x, z = -a + 2 * a * i / n, -a + 2 * a * j / n
            edge = i in (0, n) or j in (0, n)
            if not edge:
                x += rnd.uniform(-0.02, 0.02)
                z += rnd.uniform(-0.02, 0.02)
            y = soil_h(x, z) + (0 if edge else rnd.uniform(-0.006, 0.006))
            if edge:
                y -= 0.012
            verts.append((x, y, z))
            k = (y - 0.375) / 0.05 * 0.8 + rnd.uniform(-0.15, 0.15)
            cols.append(shade(mix(*colors, k), 0.72 if edge else 1.0))
    for j in range(n):
        for i in range(n):
            q = (j * w + i, (j + 1) * w + i, (j + 1) * w + i + 1, j * w + i + 1)
            faces += [(q[0], q[1], q[2]), (q[0], q[2], q[3])] if (i + j) % 2 else [(q[0], q[1], q[3]), (q[1], q[2], q[3])]
    m.add(verts, cols, faces, fim)
    body = [m.obj(name, 32)]
    for k in range(10):  # torrões
        ang = rnd.uniform(0, 2 * math.pi)
        d = rnd.uniform(0.17, 0.31)
        x, z = math.cos(ang) * d, math.sin(ang) * d
        body.append(clod(x, soil_h(x, z) + 0.004, z, rnd.uniform(0.018, 0.034), mix(*colors, rnd.uniform(0.6, 0.95)), lib.FOSCO, seed * 10 + k))
    return body


def clod(x, y, z, r, color, fim, seed):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r, location=lib.G(x, y, z))
    o = bpy.context.object
    o.scale = (1.15, 1.0, 0.8)
    o.rotation_euler = (0, 0, seed * 1.7)
    lib.apply_all(o)
    lib.jitter(o, r * 0.13, seed=seed)
    h = '#%02x%02x%02x' % tuple(int(c * 255) for c in color)
    return lib.smooth(lib.paint(o, h, vary=0.06, seed=seed, fim=fim), 50)


node('soil_dry', soil('soil', SOIL_DRY, lib.FOSCO, 3))
node('soil_wet', soil('soil', SOIL_WET, lib.tinta(0.28), 4))


# ---------------------------------------------------------------- batata
def leaflet(m, p, d, n, length, width, color, rnd, fold=0.42, curl=0.6, size=1):
    """folíolo oval e pontudo, dobrado na nervura e curvado para baixo; `n` é o lado de cima"""
    d = d.normalized()
    n = (n - d * n.dot(d)).normalized()
    r = d.cross(n)
    # contorno: 0 = pequeno, 1 = médio, 2 = o da ponta, com mais um corte
    ts, ws = (((0, 0.42, 1), (0, 1, 0)), ((0, 0.24, 0.62, 1), (0, 0.86, 0.88, 0)), ((0, 0.14, 0.42, 0.75, 1), (0, 0.66, 1, 0.66, 0)))[size]
    verts, cols, faces = [Vector(p)], [shade(color, 1.18)], []
    pos, ang = Vector(p), -curl * 0.25
    cf, sf = math.cos(fold), math.sin(fold)
    for i in range(1, len(ts)):
        dt = (ts[i] - ts[i - 1]) * length
        ang += curl * (ts[i] - ts[i - 1])
        di = d * math.cos(ang) - n * math.sin(ang)
        ni = n * math.cos(ang) + d * math.sin(ang)
        pos = pos + di * dt
        w = ws[i] * width / 2
        if w:
            for s in (-1, 1):
                wob = rnd.uniform(-0.12, 0.12) * w
                if s > 0:
                    verts.append(pos.copy())
                    cols.append(shade(color, 1.16))
                verts.append(pos + r * (s * w * cf) + ni * (w * sf + wob))
                cols.append(shade(color, rnd.uniform(0.86, 1.0)))
        else:
            verts.append(pos.copy())
            cols.append(shade(color, 0.95))
    # vértices: 0 = base; depois (esquerda, nervura, direita) por estação; o último é a ponta
    k = len(ts) - 2
    faces += [(0, 2, 1), (0, 3, 2)]
    for i in range(k - 1):
        b = 1 + i * 3
        faces += [(b, b + 1, b + 4, b + 3), (b + 1, b + 2, b + 5, b + 4)]
    b, t = 1 + (k - 1) * 3, 1 + k * 3
    faces += [(b, b + 1, t), (b + 1, b + 2, t)]
    m.add(verts, cols, faces, lib.tinta(0.3))


def leaf(ml, p, yaw, pitch, length, color, rnd, bend=0.9, pairs=2, dry=False):
    """folha composta: um pecíolo que arqueia, pares de folíolos que crescem até a ponta e um maior no fim"""
    h = Vector((math.sin(yaw), 0, math.cos(yaw)))
    side = Vector((math.cos(yaw), 0, -math.sin(yaw)))
    pts, dirs = [Vector(p)], []
    a = pitch
    steps = 3
    for _ in range(steps):
        d = h * math.cos(a) + UP * math.sin(a)
        dirs.append(d)
        pts.append(pts[-1] + d * length * 0.62 / steps)
        a -= bend / steps
    dirs.append(h * math.cos(a) + UP * math.sin(a))
    sc = shade(DRY_STEM if dry else mix(STEM, color, 0.35), 1.0)
    r = 0.0045 + length * 0.012
    verts = []  # o talo da folha é uma calha: nervura embaixo e duas abas
    for q, k in ((pts[0], 1.5), (pts[2], 1.2), (pts[3], 0.8)):
        verts += [q - side * r * k, q - UP * r * k, q + side * r * k]
    ml.add(verts, [sc, shade(sc, 0.8), sc] * 3, [(i + j, i + j + 1, i + j + 4, i + j + 3) for i in (0, 3) for j in (0, 1)], lib.tinta(0.2))
    fold, curl = (0.6, 1.1) if dry else (0.36, 0.5)
    wid = 0.62 if dry else 0.8
    droop = 0.35 if dry else -0.02

    def nrm(d):
        return side.cross(d) * (1 if side.cross(d).y >= 0 else -1)

    ll = length * 0.5
    leaflet(ml, pts[3], dirs[3], nrm(dirs[3]), ll, ll * wid, color, rnd, fold, curl, size=2)
    for q, (at, k) in enumerate(((2, 0.82), (1, 0.55))[:pairs]):
        c, d = pts[at] + (pts[at + 1] - pts[at]) * 0.35, dirs[at]
        for s in (-1, 1):
            an = rnd.uniform(0.95, 1.2)
            dd = d * math.cos(an) + side * (s * math.sin(an)) - UP * (droop + rnd.uniform(-0.1, 0.12))
            nn = nrm(d) + side * (s * 0.25)
            leaflet(ml, c, dd, nn, ll * k, ll * k * wid, shade(color, rnd.uniform(0.92, 1.06)), rnd, fold, curl, size=1 - q)


def flower(ml, c, axis, r, rnd):
    """flor em estrela de cinco pontas, lilás no miolo, com o cone amarelo"""
    axis = axis.normalized()
    u = axis.cross(Vector((0.3, 0.1, 0.9))).normalized()
    w = axis.cross(u)
    off = rnd.uniform(0, 2)
    verts, cols, faces = [c - axis * r * 0.12], [LILAC], []
    for k in range(5):
        for kind in range(2):  # vale, ponta
            a = off + (k + kind * 0.5) * 2 * math.pi / 5
            rr, y = ((0.66, 0.10), (1.0, -0.04))[kind]
            verts.append(c + (u * math.cos(a) + w * math.sin(a)) * r * rr + axis * r * y)
            cols.append((mix(PETAL, LILAC, 0.35), PETAL)[kind])
    for k in range(10):
        faces.append((0, 1 + k, 1 + (k + 1) % 10))
    ml.add(verts, cols, faces, lib.tinta(0.1))
    verts = [c + (u * math.cos(a) + w * math.sin(a)) * r * 0.26 + axis * r * 0.0 for a in (k * 2 * math.pi / 5 for k in range(5))]
    ml.add(verts + [c + axis * r * 0.45], [shade(POLLEN, 0.85)] * 5 + [POLLEN], [(k, (k + 1) % 5, 5) for k in range(5)])


def tuber(x, z, r, yaw, seed, y=None, sprouts=0):
    """batata meio enterrada: ovo torto e liso, suja de terra perto do chão"""
    rnd = random.Random(seed)
    m = Malha()
    y = soil_h(x, z) + r * 0.12 if y is None else y
    rings, seg = 4, 8
    ca, sa = math.cos(yaw), math.sin(yaw)

    def at(th, ph):
        q = Vector((math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)))
        k = r * (1 + 0.22 * noise.noise(q * 1.3 + Vector((seed, 0, 0))))
        lx, ly, lz = q.x * k * 1.4 * (1 + 0.12 * q.x), q.y * k * 0.85, q.z * k
        return Vector((x + lx * ca + lz * sa, y + ly, z - lx * sa + lz * ca))

    verts, cols, faces = [at(0, 0)], [shade(TUBER, 1.06)], []
    for i in range(1, rings + 1):
        th = i / rings * 1.95
        for k in range(seg):
            verts.append(at(th, 2 * math.pi * k / seg))
            cols.append(shade(mix(TUBER, TUBER_D, (i / rings) ** 2 * 1.1), rnd.uniform(0.93, 1.06)))
    for k in range(seg):
        faces.append((0, 1 + (k + 1) % seg, 1 + k))
    for i in range(rings - 1):
        for k in range(seg):
            a, b = 1 + i * seg, 1 + (i + 1) * seg
            k2 = (k + 1) % seg
            faces.append((a + k, a + k2, b + k2, b + k))
    m.add(verts, cols, faces, lib.tinta(0.15))
    for s in range(sprouts):  # brotos nascendo dos olhos
        ph = s * 2.3 + 0.5
        p = at(0.45, ph)
        d = (UP + Vector((math.cos(ph), 0, math.sin(ph))) * 0.5).normalized()
        q = p + d * r * 0.55
        m.tube([p - d * 0.008, q, q + UP * r * 0.45], [r * 0.17, r * 0.15, r * 0.03], ['#d9cfa0', '#b7cf7a', YOUNG], sides=5, fim=lib.tinta(0.2))
    return m.obj('tuber', 60)


def plant(seed, stems, height, spread, per_stem, leaf_len, flowers=0, old=0, dry=False, pairs=2):
    """moita: hastes que saem da leira e se abrem em arco, com folhas em espiral ao longo delas"""
    rnd = random.Random(seed)
    ml, ms = Malha(), Malha()
    tops = []
    for s in range(stems):
        yaw = s * 2 * math.pi / stems + rnd.uniform(-0.15, 0.15)
        inner = s % 3 == 1  # uma em cada três hastes sobe quase reta e enche o meio
        h = height * (1.0 if inner else rnd.uniform(0.72, 0.92))
        rr = spread * (0.6 if inner else rnd.uniform(0.85, 1.05))
        o = Vector((math.sin(yaw), 0, math.cos(yaw)))
        b = o * (0.02 + spread * 0.2)
        b.y = soil_h(b.x, b.z) - 0.015
        if dry:
            pts = bezier(b, b + UP * h * 0.8 + o * rr * 0.1, b + UP * h * 1.25 + o * rr * 0.6, b + o * rr + UP * h * 0.55, 6)
        else:
            pts = bezier(b, b + UP * h * 0.45 + o * rr * 0.12, b + UP * h * 0.8 + o * rr * 0.55, b + UP * h + o * rr, 4)
        n = len(pts) - 1
        r0 = 0.007 + height * 0.022 * rnd.uniform(0.8, 1.15)
        c0, c1 = (shade(DRY_STEM, 0.8), DRY_STEM) if dry else (STEM_LOW, STEM)
        ms.tube(pts, [r0 * (1 - 0.6 * i / n) for i in range(n + 1)], [mix(c0, c1, i / n * 1.6) for i in range(n + 1)],
                sides=5, fim=lib.tinta(0.25))
        tops.append((pts[-1], (pts[-1] - pts[-2]).normalized(), yaw))
        for k in range(per_stem):
            t = 0.12 + 0.88 * (k + 1) / per_stem if per_stem > 1 else 1.0
            f = t * n
            i = min(n - 1, int(f))
            p = pts[i].lerp(pts[i + 1], f - i)
            last = k == per_stem - 1
            ly = yaw + rnd.uniform(-0.3, 0.3) if last else yaw + (k + 1) * 2.4 + s * 0.7 + rnd.uniform(-0.3, 0.3)
            ln = leaf_len * (0.95 if last else rnd.uniform(0.88, 1.12))
            if dry:
                col = DRYS[(k * 3 + s) % len(DRYS)]
                pitch, bend = rnd.uniform(-0.15, 0.3), 1.5
            else:
                col = mix(GREENS[(k + s * 2) % len(GREENS)], YOUNG, (t - 0.55) * 0.9)
                col = shade(col, 0.78 + 0.27 * t)  # as de baixo, na sombra da moita, são mais escuras
                if k == 0 and s < old:
                    col = mix(OLD, GREENS[1], 0.25)
                pitch, bend = (0.7 if last else 0.5) + rnd.uniform(-0.15, 0.15), rnd.uniform(0.65, 0.95)
            leaf(ml, p, ly, pitch, ln, col, rnd, bend=bend, pairs=pairs, dry=dry)
    for k in range(flowers):  # cachos acima das folhas
        p, d, yaw = tops[(k * 2 + 1) % len(tops)]
        top = p + UP * 0.07 + d * 0.02
        ms.tube([p, top], [0.007, 0.006], [STEM, STEM], sides=3, fim=lib.tinta(0.2))
        for j in range(3):
            a = yaw + j * 2.1 + k
            q = top + Vector((math.sin(a) * 0.048, 0.022 + 0.014 * j, math.cos(a) * 0.048))
            ms.tube([top, q], [0.005, 0.005], [STEM, STEM], sides=3, fim=lib.tinta(0.2))
            flower(ml, q, Vector((math.sin(a) * 0.35, 1, math.cos(a) * 0.35 + 0.15)), 0.055, rnd)
    lim = 0.33 if dry else 0.495  # a murcha encosta na terra: fica por dentro da mangueira
    k = min(ml.fit(lim), ms.fit(lim))
    for m in (ml, ms):
        for v in m.v:
            v.x *= k
            v.z *= k
    return [ml.obj('leaves', 34), ms.obj('stems', 80)]


AO = dict(ao=0.45, dist=0.2)
node('potato_0', [tuber(0.0, 0.0, 0.055, 0.5, 9, y=soil_h(0, 0) + 0.0, sprouts=3)], **AO)
node('potato_1', plant(11, 4, 0.10, 0.09, 3, 0.14, pairs=1), **AO)
node('potato_2', plant(12, 5, 0.22, 0.18, 4, 0.19), **AO)
node('potato_3', plant(13, 7, 0.34, 0.29, 5, 0.25), **AO)
tubers = [tuber(x, z, r, a, 20 + i) for i, (x, z, r, a) in enumerate(((0.25, 0.25, 0.062, 0.5), (-0.23, 0.27, 0.05, 2.2), (0.27, -0.2, 0.05, 1.2)))]
node('potato_4', plant(13, 7, 0.38, 0.31, 5, 0.26, flowers=3, old=2) + tubers, **AO)
node('potato_dry', plant(14, 6, 0.27, 0.25, 4, 0.22, dry=True), ao=0.35, dist=0.15)

print('TRIANGULOS', lib.stats(made))
lib.export(out)
