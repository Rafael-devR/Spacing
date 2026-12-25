# Módulo de pouso e bandeira da missão (docs/design/MODELOS.md). Pés num raio de 1,66, altura ~4. O corpo sai numa malha
# só ("lander"); as luzes de dentro das janelas, numa peça "glow_windows" (o jogo dá brilho próprio a ela). As luzes de status
# e o feixe continuam no código, nos pontos marcados pelos vazios "lamp_*" (em cima dos faroletes) e "beam" (foco da antena).
# Inspirado nos módulos lunares de verdade, sem copiar emblema nenhum:
#   - descida: octógono embrulhado em mantas térmicas amassadas (ouro, âmbar, preto, prata), baia de equipamentos aberta,
#     quatro pernas com amortecedor telescópico, escada, sondas de contato e o sino do motor;
#   - subida: cabine facetada de placas parafusadas, janelas triangulares fundas nas faces inclinadas, escotilha, varanda com
#     corrimão, túnel de acoplamento, tanques (diferentes de cada lado), propulsores, radar e antena de prato;
#   - bandeira: mastro telescópico, haste em cima e pano com dobras. O desenho do pano é recortado na própria malha.
# O módulo é montado com a frente (a escada) em +X e girado no fim para FRONT; a bandeira já nasce no lugar.
# Direções: no jogo (Y para cima) um ponto (x, y, z) do Blender vira (x, z, -y).
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import lib  # noqa: E402
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Matrix, Vector, noise  # noqa: E402
from mathutils.geometry import delaunay_2d_cdt  # noqa: E402

out, _ = lib.args()
lib.reset()

GOLD, AMBER = '#eab04a', '#d08a35'
WHITE, PALE = '#e9e6df', '#cfcfd0'
SILVER, GREY = '#c6c9d0', '#8f929b'
SLATE, DARK, BLACK = '#5c5f69', '#33353d', '#1d1f26'
ORANGE = '#ff5b1f'
PANO = '#ff6d2c'         # o laranja do tecido, um pouco mais claro: na sombra ele ainda se lê como laranja
GLASS = '#1a2a52'
SATIN = lib.tinta(0.3)
# a perna da escada aponta para onde o astronauta nasce (+x, +z no jogo = +x, -y aqui)
FRONT = math.radians(-45)
TAU = math.tau
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
parts = []    # módulo, com a frente em +X
glows = []    # luz de dentro das janelas
flag = []     # bandeira, já no lugar


# ---------- ajudantes de malha ----------
def mk(verts, faces, color, fim=lib.FOSCO, vary=0.0, liso=None, seed=1, fn=None, to=None, fix=True):
    """malha de vértices e faces, já pintada; `liso`: ângulo do sombreamento suave (None = facetado)"""
    me = bpy.data.meshes.new('p')
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if fix:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    o = bpy.data.objects.new('p', me)
    bpy.context.scene.collection.objects.link(o)
    lib.paint(o, color, vary=vary, seed=seed, fn=fn, fim=fim)
    if liso:
        lib.smooth(o, liso)
    (parts if to is None else to).append(o)
    return o


def frame(at, axis, ref=Z):
    """matriz com a origem em `at` e o Z local em `axis`; o Y local fica o mais perto possível de `ref`"""
    w = Vector(axis).normalized()
    ref = Vector(ref)
    if abs(w.dot(ref)) > 0.98:
        ref = X
    u = ref.cross(w).normalized()
    v = w.cross(u)
    return Matrix.Translation(Vector(at)) @ Matrix((u, v, w)).transposed().to_4x4()


def lathe(profile, n, color, M=None, fim=lib.FOSCO, liso=40, fn=None, to=None, vary=0.0, fechado=False):
    """peça torneada em volta do Z local. `profile`: [(raio, z)]; raio 0 vira ponta. `fechado`: liga o fim no começo"""
    M = M or Matrix()
    verts, rings = [], []
    for r, z in profile:
        if r < 1e-5:
            rings.append([len(verts)])
            verts.append(M @ Vector((0, 0, z)))
        else:
            rings.append(list(range(len(verts), len(verts) + n)))
            verts += [M @ Vector((math.cos(TAU * i / n) * r, math.sin(TAU * i / n) * r, z)) for i in range(n)]
    faces = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if fechado else [])
    for a, b in pairs:
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                faces.append((a[0], b[j], b[i]))
            elif len(b) == 1:
                faces.append((a[i], a[j], b[0]))
            else:
                faces.append((a[i], a[j], b[j], b[i]))
    return mk(verts, faces, color, fim, vary, liso, fn=fn, to=to)


def tube(pts, r, color, n=8, fim=SATIN, bend=0.0, to=None):
    """cano por uma linha de pontos; `bend`: arredonda os cantos com esse raio"""
    pts = [Vector(p) for p in pts]
    if bend:
        res = [pts[0]]
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            p0, p1 = b + (a - b).normalized() * bend, b + (c - b).normalized() * bend
            res += [p0.lerp(b, t).lerp(b.lerp(p1, t), t) for t in (0, 0.33, 0.67, 1)]
        pts = res + [pts[-1]]
    tang = [(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(len(pts))]
    u = tang[0].cross(Z if abs(tang[0].z) < 0.95 else X).normalized()
    verts, faces = [], []
    for k, (p, t) in enumerate(zip(pts, tang)):
        if k:   # leva a referência junto na curva, sem torcer nem achatar o cano
            u = tang[k - 1].rotation_difference(t) @ u
        u = (u - t * u.dot(t)).normalized()
        w = t.cross(u)
        verts += [p + (u * math.cos(TAU * i / n) + w * math.sin(TAU * i / n)) * r for i in range(n)]
        if k:
            b = (k - 1) * n
            faces += [(b + i, b + (i + 1) % n, b + n + (i + 1) % n, b + n + i) for i in range(n)]
    faces += [tuple(range(n)), tuple(range(len(verts) - n, len(verts)))]
    return mk(verts, faces, color, fim, liso=50, to=to)


def rbox(size, M, color, bev=0.02, fim=SATIN, to=None, vary=0.0):
    """caixa chanfrada centrada na origem de `M`"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bev:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=1, affect='EDGES', profile=0.5)
    bm.verts.index_update()
    vs, fs = [M @ v.co for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return mk(vs, fs, color, fim, vary, 50 if bev else None, to=to)


def T(x, y, z):
    return Matrix.Translation((x, y, z))


def clip(poly, planes):
    """recorta um polígono 2D convexo: cada plano (nx, ny, d) guarda o lado nx*x + ny*y <= d"""
    for nx, ny, d in planes:
        res = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            da, db = nx * a[0] + ny * a[1] - d, nx * b[0] + ny * b[1] - d
            if da <= 0:
                res.append(a)
            if da * db < 0:
                k = da / (da - db)
                res.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
        poly = res
    clean = []
    for p in poly:
        if not clean or math.dist(p, clean[-1]) > 1e-3:
            clean.append(p)
    if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= 1e-3:
        clean.pop()
    return clean


def inset(poly, g):
    """encolhe (g > 0) ou cresce um polígono convexo anti-horário"""
    n = len(poly)
    res = []
    for i in range(n):
        p, a, b = Vector(poly[i]), Vector(poly[i - 1]), Vector(poly[(i + 1) % n])
        e0, e1 = (p - a).normalized(), (b - p).normalized()
        n0, n1 = Vector((-e0.y, e0.x)), Vector((-e1.y, e1.x))
        m = n0 + n1
        res.append(tuple(p + m * (g * 2 / m.length_squared)))
    return res


def shrink(poly, g):
    """encolhe recortando: arestas curtas somem em vez de virar do avesso"""
    planes = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        e = (Vector(b) - Vector(a)).normalized()
        planes.append((e.y, -e.x, e.y * a[0] - e.x * a[1] - g))
    return clip(poly, planes)


def loft(loops, M, color, fim=SATIN, liso=50, cap0=False, cap1=True, to=None, fn=None):
    """liga contornos [(polígono 2D, altura)] com o mesmo número de pontos"""
    n = len(loops[0][0])
    verts = [M @ Vector((p[0], p[1], h)) for poly, h in loops for p in poly]
    faces = []
    for k in range(len(loops) - 1):
        b = k * n
        faces += [(b + i, b + (i + 1) % n, b + n + (i + 1) % n, b + n + i) for i in range(n)]
    if cap0:
        faces.append(tuple(reversed(range(n))))
    if cap1:
        faces.append(tuple(range(len(verts) - n, len(verts))))
    return mk(verts, faces, color, fim, liso=liso, to=to, fn=fn, fix=cap0 and cap1)


def rounded(poly, r, seg=3):
    """arredonda os cantos de um polígono convexo"""
    res = []
    n = len(poly)
    for i in range(n):
        p, a, b = Vector(poly[i]), Vector(poly[i - 1]), Vector(poly[(i + 1) % n])
        p0, p1 = p + (a - p).normalized() * r, p + (b - p).normalized() * r
        for k in range(seg + 1):
            t = k / seg
            res.append(tuple(p0.lerp(p, t).lerp(p.lerp(p1, t), t)))
    return res


def solid(box, planes):
    """caixa (x0, x1, y0, y1, z0, z1) cortada por planos (normal, ponto): devolve as faces como listas de pontos, com a normal"""
    x0, x1, y0, y1, z0, z1 = box
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    for n, p in planes:
        res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=p, plane_no=Vector(n).normalized(),
                                     clear_outer=True)
        bmesh.ops.holes_fill(bm, edges=[e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge)], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    faces = [([v.co.copy() for v in f.verts], f.normal.copy()) for f in bm.faces]
    bm.free()
    return faces


def skin(faces, estilo, core=SLATE, gap=0.011, t=0.022, c=0.010):
    """casco: um miolo escuro e, por cima de cada faceta, placas chanfradas com uma fresta entre elas.
    `estilo(normal, centro)` devolve (cor, acabamento, [cortes (eixo, posição)]) ou None (faceta sem placa)"""
    for pts, n in faces:
        k = len(pts)
        mk(pts, [tuple(range(k))], core, fix=False)
        cen = sum(pts, Vector()) / k
        st = estilo(n, cen)
        if not st:
            continue
        M = frame(cen, n)
        inv = M.inverted()
        poly = [tuple((inv @ p).xy) for p in pts]
        polys = [(poly, 0)]
        for ax, pos in st[2]:
            d = inv.to_3x3() @ ax
            off = pos - cen.dot(ax)
            polys = [(q, i * 2 + s) for q, i in polys for s, q in ((0, clip(q, [(d.x, d.y, off)])), (1, clip(q, [(-d.x, -d.y, -off)])))]
        for q, i in polys:
            if len(q) < 3:
                continue
            a = shrink(q, gap)
            b = inset(a, c)
            if len(a) < 3:
                continue
            col = st[0][i % len(st[0])] if isinstance(st[0], (list, tuple)) else st[0]
            loft([(a, -0.004), (a, t - c), (b, t)], M, col, st[1])


def quilt(M, w, h, color, seed, amp=0.024, puff=0.03, fim=None, cell=0.105):
    """manta térmica amassada (w x h, centrada em `M`): borda presa no casco, meio estufado, vincos ao acaso"""
    nu, nv = max(4, round(w / cell)), max(3, round(h / cell))
    rnd = random.Random(seed)
    verts, faces = [], []
    for j in range(nv + 1):
        for i in range(nu + 1):
            u, v = i / nu, j / nv
            e = min(i, nu - i, j, nv - j)
            x, y = (u - 0.5) * w, (v - 0.5) * h
            z = 0.0
            if e:
                x += rnd.uniform(-1, 1) * w / nu * 0.3
                y += rnd.uniform(-1, 1) * h / nv * 0.3
                p = Vector((x * 5, y * 5, seed * 3.7))
                z = puff + (noise.noise(p) * 1.2 + rnd.uniform(-0.6, 0.6)) * amp
            verts.append(M @ Vector((x, y, max(z, 0.0) if not e else max(z, 0.008))))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            q = (a, a + 1, a + nu + 2, a + nu + 1)
            faces += [(q[0], q[1], q[2]), (q[0], q[2], q[3])] if rnd.random() < 0.5 else [(q[0], q[1], q[3]), (q[1], q[2], q[3])]
    return mk(verts, faces, color, fim if fim is not None else lib.metal(0.62), vary=0.10, seed=seed, fix=False)


# ---------- emblema da missão: um planeta e a órbita dele, recortados na malha ----------
def emblem(contour, grid, R, cx, cy, hoist=None, tilt=math.radians(24), baixo=1):
    """triangula o desenho em 2D. Devolve pontos, triângulos e a cor de cada um. `baixo`: -1 se o y do desenho cresce para baixo"""
    ct, st = math.cos(tilt), math.sin(tilt)
    A, B = R * 2.0, R * 0.56
    s = R * 0.115     # meia largura da faixa da órbita
    g = R * 0.13      # contorno laranja onde ela passa na frente do planeta

    def ell(k, n=40):
        return [(cx + ct * math.cos(a) * (A + k) - st * math.sin(a) * (B + k), cy + st * math.cos(a) * (A + k) + ct * math.sin(a) * (B + k))
                for a in (TAU * i / n for i in range(n))]

    def circ(x, y, r, n=30):
        return [(x + math.cos(TAU * i / n) * r, y + math.sin(TAU * i / n) * r) for i in range(n)]

    a0 = math.radians(38)  # o satélite, em cima da órbita
    sx, sy = cx + ct * math.cos(a0) * A - st * math.sin(a0) * B, cy + st * math.cos(a0) * A + ct * math.sin(a0) * B
    loops = [circ(cx, cy, R), ell(s), ell(-s), ell(s + g), ell(-s - g), circ(sx, sy, R * 0.25, 14), circ(sx, sy, R * 0.40, 16)]
    pts, edges, lines = [], [], []

    def add(loop, closed=True):
        b, n = len(pts), len(loop)
        pts.extend(loop)
        for i in range(n if closed else n - 1):
            edges.append((b + i, b + (i + 1) % n))
        lines.extend(loop)

    add(contour)
    for lp in loops:
        add(lp)
    if hoist:
        add(hoist, False)
    pts += [p for p in grid if all(math.dist(p, q) > 0.017 for q in lines)]
    v2, _, tris, *_ = delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 0, 1e-5)

    def inside(p, loop):
        r = False
        for a, b in zip(loop, loop[1:] + loop[:1]):
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
                r = not r
        return r

    cols = []
    for t in tris:
        p = (sum(v2[i].x for i in t) / 3, sum(v2[i].y for i in t) / 3)
        planet, o1, o0, g1, g0, sat, satg = (inside(p, lp) for lp in loops)
        frente = (-(p[0] - cx) * st + (p[1] - cy) * ct) * baixo < 0  # metade de baixo da órbita: na frente do planeta
        white = hoist is not None and p[0] < hoist[0][0]
        if sat:
            white = True
        elif satg:
            white = False
        elif o1 and not o0 and (frente or not planet):
            white = True
        elif planet:
            white = not (frente and g1 and not g0)
        cols.append('#f3eee2' if white else PANO)
    return v2, tris, cols


# ---------- estágio de descida ----------
AP, HW = 1.08, 0.42           # distância das faces das pernas ao centro, e meia largura delas
Z0, Z1 = 1.04, 1.98
octo = [(AP, -HW), (AP, HW), (HW, AP), (-HW, AP), (-AP, HW), (-AP, -HW), (-HW, -AP), (HW, -AP)]
# o miolo tem um vão fundo na face da frente à direita de quem sai (a baia de equipamentos)
BAY = math.radians(-45)
bn, bt = Vector((math.cos(BAY), math.sin(BAY), 0)), Vector((-math.sin(BAY), math.cos(BAY), 0))
BD = (AP + HW) / math.sqrt(2)   # distância da face diagonal ao centro
BW = 0.31                       # meia largura do vão
notch = [bn * BD - bt * BW, bn * (BD - 0.34) - bt * BW, bn * (BD - 0.34) + bt * BW, bn * BD + bt * BW]
core = octo[7:] + [tuple(p.xy) for p in notch] + octo[:7]
nc = len(core)
mk([(x, y, z) for z in (Z0, Z1) for x, y in core],
   [(i, (i + 1) % nc, nc + (i + 1) % nc, nc + i) for i in range(nc)] + [tuple(reversed(range(nc))), tuple(range(nc, 2 * nc))], DARK)


def face_frame(ang, z, off=0.0):
    """matriz de uma face do octógono: X local para o lado, Y para cima, Z para fora"""
    d = Vector((math.cos(ang), math.sin(ang), 0))
    dist = AP if round(math.degrees(ang)) % 90 == 0 else BD
    return frame(d * (dist + off) + Z * z, d)


# saia de baixo, cinta de cima e colunas nos cantos: as mantas ficam presas entre elas
for z, h, ex in ((Z0 - 0.01, 0.07, 0.035), (Z1 - 0.03, 0.075, 0.05)):
    outer = inset(octo, -ex)
    loft([(inset(outer, 0.02), z - h / 2), (outer, z - h / 2 + 0.018), (outer, z + h / 2 - 0.018), (inset(outer, 0.02), z + h / 2)],
         Matrix(), GREY if z > 1.5 else SLATE, lib.tinta(0.35), cap0=True, liso=30)
for x, y in octo:
    d = Vector((x, y, 0)).normalized()
    tube([(x, y, Z0), (x, y, Z1 - 0.05)], 0.028, SLATE, 6, lib.metal(0.3))

FW, DW = 2 * HW - 0.05, 0.66 * math.sqrt(2) - 0.05
black = dict(color='#5b5e69', fim=lib.metal(0.5), amp=0.016)
silver = dict(color='#d5d8df', fim=lib.metal(0.6), amp=0.016)
gold = dict(color=GOLD)
amber = dict(color=AMBER)
# (ângulo, x, z do centro, largura, altura, manta)
ZB, ZT = Z0 + 0.03, Z1 - 0.07
mid = ZB + 0.50
mantas = []
for ang, hi, lo in ((0, black, gold), (90, gold, amber), (180, silver, gold), (270, gold, gold)):
    mantas += [(ang, 0, (mid + ZT) / 2, FW, ZT - mid - 0.012, hi), (ang, 0, (ZB + mid) / 2, FW, mid - ZB - 0.012, lo)]
q = DW / 2
mantas += [
    (45, -q / 2, (ZB + mid) / 2, q - 0.012, mid - ZB - 0.012, gold), (45, q / 2, (ZB + mid) / 2, q - 0.012, mid - ZB - 0.012, amber),
    (45, 0, (mid + ZT) / 2, DW, ZT - mid - 0.012, gold),
    (135, 0, (ZB + mid) / 2, DW, mid - ZB - 0.012, gold), (135, -q / 2, (mid + ZT) / 2, q - 0.012, ZT - mid - 0.012, gold),
    (135, q / 2, (mid + ZT) / 2, q - 0.012, ZT - mid - 0.012, black),
    (225, 0, (mid + ZT) / 2, DW, ZT - mid - 0.012, amber), (225, -q / 2, (ZB + mid) / 2, q - 0.012, mid - ZB - 0.012, silver),
    (225, q / 2, (ZB + mid) / 2, q - 0.012, mid - ZB - 0.012, gold),
]
for i, (ang, x, z, w, h, st) in enumerate(mantas):
    quilt(face_frame(math.radians(ang), z, 0.004) @ T(x, 0, 0), w, h, seed=11 + i, **st)

# baia de equipamentos: moldura de manta, prateleiras, caixas e a bandeja abaixada
bz0, bz1 = 1.22, 1.78
B = face_frame(BAY, 0)          # X para o lado, Y para cima, Z para fora
sw = DW / 2 - BW
for s in (-1, 1):
    quilt(B @ T(s * (BW + sw / 2 + 0.005), (ZB + ZT) / 2, 0.004), sw, ZT - ZB, GOLD, 40 + s, cell=0.08)
for z0, z1, st in ((ZB, bz0, gold), (bz1, ZT, black)):
    rbox((2 * BW, z1 - z0, 0.33), B @ T(0, (z0 + z1) / 2, -0.17), DARK, 0)
    quilt(B @ T(0, (z0 + z1) / 2, 0.004), 2 * BW, z1 - z0, seed=51, cell=0.08, **st)
rbox((2 * BW, 0.03, 0.30), B @ T(0, 1.50, -0.18), GREY, 0.008)
rbox((0.24, 0.20, 0.20), B @ T(-0.14, 1.63, -0.13), WHITE, 0.018)
rbox((0.25, 0.045, 0.21), B @ T(-0.14, 1.655, -0.13), ORANGE, 0.01)
rbox((0.19, 0.15, 0.20), B @ T(0.15, 1.60, -0.14), SLATE, 0.018)
lathe([(0, -0.1), (0.07, -0.085), (0.095, -0.03), (0.095, 0.03), (0.07, 0.085), (0, 0.1)], 14, GOLD, B @ T(-0.17, 1.35, -0.14), lib.metal(0.7))
rbox((0.30, 0.19, 0.20), B @ T(0.10, 1.33, -0.14), PALE, 0.018)
rbox((0.05, 0.06, 0.03), B @ T(0.10, 1.33, -0.035), DARK, 0.008)
rbox((2 * BW - 0.03, 0.035, 0.36), B @ T(0, 1.205, 0.23), PALE, 0.012, lib.metal(0.35))
for s in (-1, 1):
    tube([B @ Vector((s * (BW - 0.03), 1.22, 0.38)), B @ Vector((s * (BW - 0.03), 1.62, 0.04))], 0.015, SILVER, 6, lib.metal(0.6))
rbox((0.22, 0.10, 0.16), B @ T(-0.10, 1.274, 0.24), WHITE, 0.015)
rbox((0.225, 0.03, 0.165), B @ T(-0.10, 1.282, 0.24), ORANGE, 0.008)

# emblema na face da frente do outro lado
R = 0.17
contour = [(math.cos(TAU * i / 28) * R, math.sin(TAU * i / 28) * R) for i in range(28)]
v2, tris, cols = emblem(contour, [], 0.066, 0, 0)
E = face_frame(math.radians(45), (mid + ZT) / 2, 0.075)
lathe([(R + 0.012, -0.05), (R + 0.024, -0.04), (R + 0.024, 0.0), (R + 0.012, 0.010), (R, 0.010), (R, 0.0)], 28, '#f3eee2', E, SATIN)
o = mk([E @ Vector((v.x, v.y, 0.002)) for v in v2], [tuple(t) for t in tris], ORANGE, lib.tinta(0.25), fix=False)
lib.paint(o, ORANGE, fim=lib.tinta(0.25), fn=lambda p: cols[p.index])

# convés: placas em volta do estágio de subida
deck = inset(octo, 0.0)
for i in range(8):
    a, b = deck[i], deck[(i + 1) % 8]
    ka, kb = [(p[0] * 0.55, p[1] * 0.55) for p in (a, b)]
    qd = shrink([ka, a, b, kb], 0.012)
    loft([(qd, Z1 + 0.0), (qd, Z1 + 0.02), (inset(qd, 0.01), Z1 + 0.03)], Matrix(), PALE if i % 2 else GREY, lib.tinta(0.3))

# motor: berço escuro e sino com a parede de dentro
lathe([(0.66, 1.03), (0.60, 0.95), (0.30, 0.90), (0, 0.90)], 16, SLATE, fim=SATIN)
sino = [(0.15, 0.93), (0.17, 0.88), (0.235, 0.80), (0.315, 0.69), (0.385, 0.57), (0.44, 0.44), (0.455, 0.44)]
sino_out = [(0.52 - 0.02, 0.42), (0.505, 0.445), (0.435, 0.58), (0.36, 0.71), (0.275, 0.83), (0.205, 0.91)]
lathe([(0, 0.93)] + sino, 22, BLACK, fim=lib.tinta(0.2), liso=60)
lathe([sino[-1]] + sino_out, 22, '#a3a5ad', fim=lib.metal(0.55), liso=50)
for r, z in ((0.452, 0.555), (0.345, 0.745)):
    lathe([(r - 0.02, z - 0.022), (r + 0.016, z - 0.016), (r + 0.010, z + 0.016), (r - 0.03, z + 0.022)], 22, SLATE, fim=lib.metal(0.4))

# ---------- pernas ----------
FOOT = 1.66
for k in range(4):
    Rk = Matrix.Rotation(math.radians(90 * k), 4, 'Z')

    def P(x, y, z):
        return Rk @ Vector((x, y, z))

    top, foot = P(1.24, 0, 1.84), P(FOOT, 0, 0.19)
    ax = (foot - top).normalized()
    L = (foot - top).length
    F = frame(top, ax, P(1, 0, 0))
    # amortecedor: camisa grossa, anel e a parte telescópica prateada
    lathe([(0, -0.05), (0.06, -0.05), (0.08, -0.03), (0.08, L * 0.55)], 12, WHITE, F, SATIN)
    lathe([(0.075, L * 0.50), (0.098, L * 0.51), (0.098, L * 0.555), (0.050, L * 0.565)], 12, SLATE, F, lib.metal(0.4))
    lathe([(0.078, L * 0.095), (0.094, L * 0.105), (0.094, L * 0.135), (0.078, L * 0.145)], 12, SLATE, F, lib.metal(0.4))
    lathe([(0.052, L * 0.55), (0.052, L * 0.96)], 12, '#dfe1e6', F, lib.metal(0.8))
    lathe([(0.050, L * 0.88), (0.072, L * 0.89), (0.072, L * 0.95), (0.045, L * 0.965)], 12, SLATE, F, lib.metal(0.4))
    knee = top + ax * L * 0.53
    for s in (-1, 1):
        # cavalete de cima e braços de baixo, com as buchas nas pontas
        tube([P(AP - 0.03, s * 0.36, 1.88), top], 0.032, SILVER, 6, lib.metal(0.5))
        tube([P(AP - 0.03, s * 0.36, 1.36), top + ax * 0.10], 0.028, SILVER, 6, lib.metal(0.5))
        a, b = P(AP - 0.02, s * 0.38, 1.08), knee + P(0, s * 0.07, 0)
        tube([a, a.lerp(b, 0.55)], 0.042, PALE, 7, SATIN)
        tube([a.lerp(b, 0.5), b], 0.028, SILVER, 6, lib.metal(0.7))
        rbox((0.10, 0.10, 0.11), Rk @ T(AP + 0.02, s * 0.38, 1.09), SLATE, 0.02, lib.metal(0.35))
    # sapata: prato de borda virada, com a junta esférica
    pad = Rk @ T(FOOT, 0, 0)
    lathe([(0, 0.015), (0.22, 0.015), (0.32, 0.05), (0.375, 0.115), (0.362, 0.130), (0.24, 0.075), (0.10, 0.075)], 20, PALE, pad, lib.metal(0.45), liso=38,
          fn=lambda p: GOLD if p.normal.z < -0.2 and p.center.z > 0.02 else None)
    lathe([(0.12, 0.074), (0.066, 0.10), (0.088, 0.16), (0.070, 0.22), (0, 0.245)], 12, SLATE, pad, lib.metal(0.4))
    # sonda de contato, dobrada no pouso (a perna da escada não tem)
    if k:
        s = 1 if k != 2 else -1
        tube([P(FOOT + 0.30, s * 0.10, 0.085), P(FOOT + 0.41, s * 0.16, 0.06), P(FOOT + 0.52, s * 0.34, 0.03), P(FOOT + 0.58, s * 0.62, 0.02)],
             0.016, SILVER, 6, lib.metal(0.5))

# ---------- escada e varanda ----------
def ladder(z):
    return 1.40 + (1.98 - z) * (FOOT - 1.24) / 1.65


zb = 0.46
for s in (-1, 1):
    tube([(ladder(1.99), s * 0.18, 1.99), (ladder(zb), s * 0.18, zb)], 0.026, PALE, 8)
    for z in (1.62, 0.95):
        x = 1.24 + (1.84 - z) * (FOOT - 1.24) / 1.65
        tube([(x, s * 0.05, z), (ladder(z), s * 0.18, z)], 0.018, SLATE, 6, lib.metal(0.4))
for i in range(8):
    z = zb + 0.07 + i * 0.187
    tube([(ladder(z), -0.18, z), (ladder(z), 0.18, z)], 0.021, SILVER, 8, lib.metal(0.55))
px0, px1, PW = 0.86, 1.42, 0.31
rbox((px1 - px0, 2 * PW, 0.05), T((px0 + px1) / 2, 0, 2.035), SLATE, 0.014)
for i in range(6):  # réguas do piso
    rbox((0.066, 2 * PW - 0.07, 0.022), T(px0 + 0.075 + i * 0.085, 0, 2.066), PALE, 0)
rbox((0.035, 2 * PW, 0.056), T(px1 - 0.004, 0, 2.04), ORANGE, 0.010)
for s in (-1, 1):
    tube([(px1 - 0.05, s * (PW - 0.02), 2.05), (px1 - 0.05, s * (PW - 0.02), 2.50), (0.80, s * (PW + 0.03), 2.50)], 0.022, WHITE, 8, bend=0.09)
    tube([(1.12, s * (PW - 0.01), 2.05), (1.12, s * (PW + 0.002), 2.49)], 0.018, WHITE, 8)
    tube([(px1 - 0.05, s * (PW - 0.02), 2.28), (0.84, s * (PW + 0.02), 2.28)], 0.016, SILVER, 6, lib.metal(0.5))

# ---------- estágio de subida ----------
lathe([(0.80, 2.0), (0.74, 2.12), (0, 2.12)], 8, BLACK, Matrix.Rotation(math.radians(22.5), 4, 'Z'), liso=None)
CH = Vector((0.72, 0.62, 0.20)).normalized()   # face da janela
CP = Vector((0.86, 0.31, 2.50))
cabin = solid((-0.32, 0.86, -0.76, 0.76, 2.10, 3.14), [
    ((0, 1, 0.95), (0, 0.76, 2.84)), ((0, -1, 0.95), (0, -0.76, 2.84)),
    ((0, 1, -0.9), (0, 0.76, 2.36)), ((0, -1, -0.9), (0, -0.76, 2.36)),
    (tuple(CH), tuple(CP)), ((CH.x, -CH.y, CH.z), (CP.x, -CP.y, CP.z)),
    ((0.78, 0, 0.62), (0.86, 0, 2.74)),
])


def est_cabin(n, c):
    if n.x < -0.9 or n.z < -0.9:
        return None
    if n.z > 0.9:
        return WHITE, SATIN, [(X, 0.20)]
    if n.x > 0.95:
        return WHITE, SATIN, []
    if n.x > 0.6 and abs(n.y) < 0.1:
        return (PALE, WHITE), SATIN, [(Z, 3.0)]
    if n.x > 0.5:
        return (PALE, WHITE), SATIN, [(Z, 2.265)]
    if n.z > 0.4:
        return (WHITE, SLATE) if n.y < 0 else (PALE, WHITE), SATIN, [(X, 0.12)]
    if n.z < -0.4:
        return GREY, SATIN, []
    return (WHITE, PALE), SATIN, [(X, 0.06)]


skin(cabin, est_cabin)
aft = solid((-0.86, -0.30, -0.60, 0.60, 2.10, 3.06), [
    ((0, 1, 1), (0, 0.60, 2.82)), ((0, -1, 1), (0, -0.60, 2.82)), ((-1, 0, 1), (-0.86, 0, 2.94))])
skin(aft, lambda n, c: None if n.x > 0.9 or n.z < -0.9 or n.x < -0.9 else ((PALE, WHITE), SATIN, [(X, -0.58)] if n.x > -0.3 else []))
# parede de aparelhos atrás: caixas eletrônicas, aletas do radiador e manta
rbox((0.10, 1.10, 0.76), T(-0.89, 0, 2.50), SLATE, 0.02)
for i in range(6):
    rbox((0.10, 0.028, 0.60), T(-0.97, 0.07 + i * 0.082, 2.50), SILVER, 0, lib.metal(0.4))
rbox((0.12, 0.40, 0.27), T(-0.98, -0.28, 2.67), WHITE, 0.025)
rbox((0.03, 0.12, 0.05), T(-1.045, -0.36, 2.72), ORANGE, 0.008)
rbox((0.03, 0.10, 0.10), T(-1.045, -0.20, 2.67), DARK, 0.008)
quilt(frame((-0.945, -0.28, 2.32), (-1, 0, 0)), 0.42, 0.34, seed=71, cell=0.08, **black)
tube([(-0.95, -0.02, 2.62), (-1.02, 0.02, 2.62), (-1.03, 0.02, 2.24), (-0.95, -0.02, 2.24)], 0.022, GOLD, 8, lib.metal(0.7), bend=0.05)

# escotilha, na face da frente: moldura funda, porta de cantos redondos, dobradiças e alavanca
H = frame((0.882, 0, 2.375), X)     # X local = +Y do módulo
hw, hh = 0.205, 0.225


def rr(w, h, r):
    return rounded([(-w, -h), (w, -h), (w, h), (-w, h)], r, 3)


loft([(rr(hw + 0.045, hh + 0.045, 0.09), -0.02), (rr(hw + 0.045, hh + 0.045, 0.09), 0.018), (rr(hw + 0.033, hh + 0.033, 0.08), 0.030),
      (rr(hw + 0.012, hh + 0.012, 0.07), 0.030), (rr(hw + 0.012, hh + 0.012, 0.07), 0.004)], H, SLATE, lib.metal(0.4), cap1=False)
loft([(rr(hw, hh, 0.06), 0.0), (rr(hw, hh, 0.06), 0.028), (rr(hw - 0.015, hh - 0.015, 0.05), 0.042), (rr(hw - 0.055, hh - 0.055, 0.035), 0.042),
      (rr(hw - 0.066, hh - 0.066, 0.03), 0.030)], H, PALE, lib.tinta(0.35))
for y in (-0.12, 0.12):
    rbox((0.10, 0.05, 0.030), H @ T(hw - 0.005, y, 0.045), SLATE, 0.008, lib.metal(0.4))
tube([H @ Vector((-0.115, -0.07, 0.03)), H @ Vector((-0.115, -0.07, 0.085)), H @ Vector((-0.115, 0.07, 0.085)), H @ Vector((-0.115, 0.07, 0.03))],
     0.016, ORANGE, 8, bend=0.02)
lathe([(0.042, 0.02), (0.042, 0.045), (0.030, 0.052), (0, 0.052)], 14, SLATE, H @ T(0.03, 0.06, 0), lib.metal(0.45))

# janelas triangulares nas faces inclinadas: moldura grossa, vidro escuro no fundo
for s in (-1, 1):
    n = Vector((CH.x, s * CH.y, CH.z))
    W = frame(Vector((CP.x, s * CP.y, CP.z)) + n * 0.02, n)   # X local: horizontal, +X = lado +Y
    tri = [(0.035, 0.225), (0.165, -0.165), (0.575, 0.335)]
    if s < 0:
        tri = [(-x, y) for x, y in reversed(tri)]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(tri, tri[1:] + tri[:1])) < 0:
        tri.reverse()
    rt = rounded(tri, 0.055, 3)
    fr = [(inset(rt, -0.030), -0.01), (inset(rt, -0.030), 0.034), (inset(rt, -0.018), 0.048), (rt, 0.048), (inset(rt, 0.012), 0.010)]
    loft(fr, W, DARK, lib.tinta(0.5), cap1=False)
    loft([(inset(rt, 0.008), 0.006), (inset(rt, 0.010), 0.012)], W, GLASS, lib.tinta(1.0), liso=None)

# janela de acoplamento, retangular e fora do centro, na testa: é a que fica acesa
fn_ = Vector((0.78, 0, 0.62)).normalized()
V = frame(Vector((0.86, 0, 2.74)) + fn_ * 0.02, fn_) @ T(-0.06, 0.175, 0)
fr = [(rr(0.105 + d, 0.052 + d, 0.03 + d / 2), h) for d, h in ((0.024, -0.01), (0.024, 0.026), (0.014, 0.036), (0.0, 0.036), (-0.008, 0.008))]
loft(fr, V, GREY, lib.metal(0.45), cap1=False)
loft([(rr(0.099, 0.046, 0.025), 0.006), (rr(0.098, 0.045, 0.025), 0.012)], V, '#1a2140', lib.tinta(0.9), liso=None, to=glows)

# túnel de acoplamento, com o cone de encaixe
TU = T(-0.10, 0.06, 0)
lathe([(0.34, 3.13), (0.34, 3.18), (0.305, 3.20), (0.305, 3.30), (0.345, 3.315), (0.345, 3.365), (0.33, 3.38), (0.262, 3.37)], 20,
      WHITE, TU, SATIN, fn=lambda p: SLATE if p.center.z > 3.302 or p.center.z < 3.182 else None)
lathe([(0.262, 3.37), (0.22, 3.34), (0.07, 3.22), (0.05, 3.22), (0, 3.22)], 20, GREY, TU, lib.metal(0.45), fn=lambda p: BLACK if p.center.z < 3.225 else None)
for i in range(3):
    a = TAU * (i / 3 + 0.08)
    rbox((0.05, 0.07, 0.035), TU @ Matrix.Rotation(a, 4, 'Z') @ T(0.312, 0, 3.392), ORANGE if i == 0 else SILVER, 0.008)

# tanques: um grande de um lado, dois pequenos dourados do outro
ico = [(math.sin(math.pi * i / 8), -math.cos(math.pi * i / 8)) for i in range(9)]
MT = T(-0.42, 0.66, 2.52)
lathe([(math.sin(math.pi * i / 10) * 0.35, -math.cos(math.pi * i / 10) * 0.35) for i in range(11)], 20, WHITE, MT, lib.tinta(0.35))
lathe([(0.33, -0.035), (0.368, -0.028), (0.368, 0.028), (0.33, 0.035)], 20, SLATE, MT, lib.metal(0.4))
MS = T(-0.60, -0.76, 2.46)
lathe([(a * 0.25, b * 0.25) for a, b in ico], 18, GOLD, MS, lib.metal(0.72))
lathe([(0.23, -0.026), (0.264, -0.020), (0.264, 0.020), (0.23, 0.026)], 18, SLATE, MS, lib.metal(0.4))
MC = T(-0.20, -0.76, 2.17)      # garrafa de hélio, em pé
lathe([(0, 0), (0.07, 0.015), (0.105, 0.07), (0.105, 0.42), (0.07, 0.475), (0.03, 0.49), (0.03, 0.54), (0, 0.54)], 14, WHITE, MC, SATIN,
      fn=lambda p: ORANGE if p.center.z > 2.64 else None)
for z in (0.13, 0.35):
    lathe([(0.10, z - 0.022), (0.116, z - 0.016), (0.116, z + 0.016), (0.10, z + 0.022)], 14, SLATE, MC, lib.metal(0.4))
tube([(-0.20, -0.76, 2.69), (-0.20, -0.76, 2.76), (-0.20, -0.70, 2.86)], 0.024, GOLD, 8, lib.metal(0.7), bend=0.04)
rbox((0.70, 0.18, 0.05), T(-0.42, -0.70, 2.17), SLATE, 0.014)


# ---------- propulsores de manobra: quatro conjuntos em braços, com bocais cônicos ----------
def nozzle(p, d):
    lathe([(0.030, 0.045), (0.022, 0.075), (0.038, 0.115), (0.056, 0.170), (0.020, 0.10), (0, 0.10)], 10, '#9a9ca4', frame(p, d),
          lib.metal(0.45), liso=50)


for x, y, hx, hy in ((0.30, 0.98, 0.24, 0.72), (0.30, -0.98, 0.24, -0.72), (-0.98, 0.80, -0.78, 0.55), (-0.98, -0.80, -0.78, -0.55)):
    p = Vector((x, y, 2.68))
    sx, sy = math.copysign(1, x), math.copysign(1, y)
    rbox((0.13, 0.13, 0.13), T(*p), WHITE, 0.028)
    lathe([(0.052, 0.05), (0.052, 0.078), (0.03, 0.082)], 12, ORANGE, frame(p, (0, 0, 1)), SATIN)
    for d in ((0, 0, 1), (0, 0, -1), (sx, 0, 0), (0, sy, 0)):
        nozzle(p, d)
    tube([(hx, hy, 2.68), p - Vector((0, sy * 0.05, 0))], 0.034, GREY, 8)
    tube([(hx - 0.02 * sx, hy, 2.46), p - Vector((sx * 0.02, sy * 0.055, 0.05))], 0.018, SLATE, 6, lib.metal(0.4))

# ---------- antenas ----------
# prato grande, inclinado para o céu, com nervuras atrás e tripé do alimentador
ma = Vector((-0.42, -0.36, 3.02))
lathe([(0.085, 0), (0.085, 0.05), (0.045, 0.075), (0.036, 0.40), (0, 0.40)], 12, SLATE, T(*ma), lib.metal(0.4))
aim = Vector((0.50, -0.30, 0.80)).normalized()
hub = ma + Vector((0, 0, 0.46))
rbox((0.12, 0.10, 0.13), T(*hub), PALE, 0.022)
DI = frame(hub + aim * 0.10, aim)
DR = 0.39


def dish(r):
    return 0.13 * (r / DR) ** 2


rs = [0.0, 0.09, 0.18, 0.27, 0.34, DR]
lathe([(r, dish(r)) for r in rs] + [(DR + 0.012, dish(DR) - 0.004), (DR, dish(DR) - 0.026)] + [(r, dish(r) - 0.022) for r in reversed(rs[1:-1])] + [(0, -0.022)],
      24, WHITE, DI, lib.tinta(0.3), liso=50, fechado=False)
lathe([(0.075, -0.09), (0.095, -0.012), (0.095, 0.0)], 14, SLATE, DI, lib.metal(0.4))
for i in range(8):
    a = TAU * (i + 0.5) / 8
    c, s = math.cos(a), math.sin(a)
    vs = []
    for r in (0.08, 0.18, 0.28, 0.375):
        zt = dish(r) - 0.015
        depth = 0.05 * (1 - (r - 0.08) / 0.40)
        for side in (-0.012, 0.012):
            for z in (zt, zt - 0.018 - depth):
                vs.append(DI @ Vector((c * r - s * side, s * r + c * side, z)))
    fs = []
    for j in range(3):
        b = j * 4
        fs += [(b, b + 1, b + 5, b + 4), (b + 2, b + 6, b + 7, b + 3), (b + 1, b + 3, b + 7, b + 5)]
    fs.append((12, 13, 15, 14))
    mk(vs, fs, SLATE, SATIN)
focus = 0.33
for i in range(3):
    a = TAU * i / 3 + 0.5
    tube([DI @ Vector((math.cos(a) * 0.27, math.sin(a) * 0.27, dish(0.27))), DI @ Vector((0, 0, focus))], 0.013, SLATE, 6, SATIN)
lathe([(0, focus - 0.055), (0.038, focus - 0.05), (0.046, focus + 0.01), (0.024, focus + 0.04), (0, focus + 0.04)], 12, ORANGE, DI, SATIN)
beam = DI @ Vector((0, 0, focus + 0.06))

# radar de encontro, na testa da cabine, fora do centro
ra = Vector((0.33, 0.13, 3.15))
lathe([(0.085, 0), (0.085, 0.03), (0.05, 0.05), (0.05, 0.12), (0, 0.12)], 12, SLATE, T(*ra), lib.metal(0.4))
RA = frame(ra + Vector((0.02, 0, 0.21)), (0.93, 0.12, 0.34))
for s in (-1, 1):
    rbox((0.028, 0.10, 0.13), T(ra.x, ra.y + s * 0.085, ra.z + 0.17), PALE, 0.01)
rbox((0.028 * 5, 0.10, 0.10), RA @ T(0, 0, -0.03), PALE, 0.02)
lathe([(0, 0.035), (0.08, 0.045), (0.15, 0.085), (0.158, 0.078), (0.15, 0.06), (0.08, 0.015), (0, 0.01)], 20, WHITE, RA, lib.tinta(0.3), liso=50)
lathe([(0.012, 0.03), (0.012, 0.13), (0.03, 0.135), (0.03, 0.155), (0, 0.155)], 8, SLATE, RA, SATIN)

# antenas de haste
for x, y, h in ((-0.70, 0.36, 0.62), (0.02, -0.40, 0.40)):
    z = 3.05 if x < -0.3 else 3.14
    lathe([(0.04, 0), (0.04, 0.05), (0.020, 0.08), (0.0165, h), (0.028, h + 0.005), (0.028, h + 0.045), (0, h + 0.055)], 8, PALE, T(x, y, z), SATIN)

# ---------- faroletes (o jogo acende uma luz em cada vazio) ----------
Rf = Matrix.Rotation(FRONT, 4, 'Z')
for i, (x, y, z) in enumerate(((0.62, 0.40, 3.02), (-0.43, -0.80, 2.80), (-0.86, 0.02, 3.02))):
    if i == 1:   # num suporte por cima dos tanques pequenos
        tube([(x, -0.56, z - 0.06), (x, y, z - 0.06), (x, y, z + 0.01)], 0.022, SLATE, 8, lib.metal(0.4), bend=0.03)
    if i == 0:
        x, y, z = 0.42, 0.47, 3.17
    if i == 2:
        x, z = -0.78, 3.05
    lathe([(0.055, -0.05), (0.060, 0.0), (0.060, 0.025), (0.040, 0.035), (0, 0.035)], 12, SLATE, T(x, y, z), lib.metal(0.4))
    lib.empty(f'lamp_{i}', Rf @ Vector((x, y, z + 0.085)))
lib.empty('beam', Rf @ beam)

# ---------- bandeira, ao lado ----------
FX, FY = 2.4, -1.2
FP = T(FX, FY, 0)
F = dict(to=flag)
# base: prato chanfrado, três garras fincadas e o soquete do mastro
lathe([(0.20, 0.0), (0.20, 0.03), (0.17, 0.05), (0.075, 0.06), (0.065, 0.17), (0.045, 0.19), (0, 0.19)], 20, GREY, FP, lib.metal(0.4), **F)
for i in range(3):
    Q = FP @ Matrix.Rotation(TAU * i / 3 + 0.5, 4, 'Z')
    tube([Q @ Vector((0.05, 0, 0.17)), Q @ Vector((0.33, 0, 0.012))], 0.020, SILVER, 8, lib.metal(0.5), **F)
    lathe([(0.055, 0.0), (0.055, 0.016), (0.03, 0.03), (0, 0.03)], 10, SLATE, Q @ T(0.33, 0, 0), lib.metal(0.4), **F)
# mastro em duas partes, com o anel da junta e a ponteira
ROD = 2.03
lathe([(0.037, 0.17), (0.037, 1.18), (0.030, 1.19)], 14, '#c3c5cc', FP, lib.metal(0.45), **F)
lathe([(0.030, 1.10), (0.050, 1.105), (0.054, 1.12), (0.054, 1.20), (0.046, 1.215), (0.024, 1.22)], 14, SLATE, FP, lib.metal(0.4), **F)
rbox((0.045, 0.03, 0.045), FP @ T(-0.06, 0, 1.16), ORANGE, 0.010, **F)
lathe([(0.027, 1.2), (0.027, 2.09)], 14, '#cfd1d6', FP, lib.metal(0.55), **F)
lathe([(0.024, 2.07), (0.040, 2.08), (0.040, 2.105), (0.030, 2.13), (0, 2.14)], 14, GOLD, FP, lib.metal(0.7), **F)
rbox((0.09, 0.085, 0.075), FP @ T(0.005, 0, ROD), SLATE, 0.016, lib.metal(0.4), **F)
CW, CH_ = 1.05, 0.68
tube([(FX + 0.03, FY, ROD), (FX + 0.05 + CW, FY, ROD)], 0.018, '#cfd1d6', 8, lib.metal(0.5), **F)
lathe([(0.018, 0), (0.028, 0.004), (0.028, 0.035), (0, 0.045)], 10, GOLD, frame((FX + 0.05 + CW, FY, ROD), X), lib.metal(0.7), **F)

C0 = FX + 0.055


def cloth(u, v):
    """pano: u ao longo da haste, v para baixo. Dobras em pé que abrem embaixo, um vinco ou outro atravessado e a barra encolhida"""
    k, d = max(0.0, u / CW), max(0.0, v / CH_)
    pin = min(1.0, k / 0.10)                       # preso no mastro
    a = (0.012 + 0.034 * d ** 0.8) * pin
    ph = u * TAU / 0.29 + 0.55 * math.sin(d * 2.1 + 0.6) + 0.35 * noise.noise(Vector((u * 3.1, v * 2.3, 4.0)))
    y = a * (math.sin(ph) * (0.78 + 0.3 * math.sin(u * 7.3 + 1.0)) + 0.28 * math.sin(ph * 2.13 + 1.3 + d))
    y += 0.006 * pin * math.sin(v * 17 + u * 4.5) * (0.4 + 0.6 * d) + 0.05 * d * d * k
    x = u * (1 - 0.050 * d * d) + 0.010 * d * math.cos(ph)
    z = -v * (1 - 0.035 * k) + 0.014 * d ** 2 * math.sin(ph * 0.5 + 0.8) - 0.012 * math.sin(math.pi * ((k * 5) % 1.0)) * (1 - d) ** 3
    return Vector((C0 + x, FY + y, ROD - 0.045 + z))


GU, GV = 24, 12
grid = [(CW * i / GU, CH_ * j / GV) for i in range(1, GU) for j in range(1, GV)]
contour = [(CW * i / GU, 0) for i in range(GU)] + [(CW, CH_ * j / GV) for j in range(GV)] \
    + [(CW * (GU - i) / GU, CH_) for i in range(GU)] + [(0, CH_ * (GV - j) / GV) for j in range(GV)]
HB = 0.10
# v cresce para baixo: o emblema é desenhado de cabeça para baixo (inclinação negativa) para sair de pé
hoist = [(HB, CH_ * j / GV) for j in range(GV + 1)]
v2, tris, cols = emblem(contour, grid, 0.135, HB + (CW - HB) / 2, CH_ / 2, hoist, math.radians(-22), -1)
TH = 0.013
e = 0.004
fronts, backs, norms = [], [], []
for p in v2:
    P0 = cloth(p.x, p.y)
    nn = (cloth(p.x + e, p.y) - cloth(p.x - e, p.y)).cross(cloth(p.x, p.y + e) - cloth(p.x, p.y - e)).normalized()
    norms.append(nn)
    fronts.append(P0 + nn * TH)
    backs.append(P0 - nn * TH)
nv = len(v2)
faces = [tuple(t) for t in tris] + [tuple(i + nv for i in reversed(t)) for t in tris]
fcols = cols + cols
assert (Vector(fronts[tris[0][1]]) - fronts[tris[0][0]]).cross(fronts[tris[0][2]] - fronts[tris[0][0]]).dot(norms[tris[0][0]]) > 0
count = {}
for t, c in zip(tris, cols):
    for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
        count.setdefault((min(a, b), max(a, b)), []).append(((a, b), c))
for es in count.values():
    if len(es) == 1:
        (a, b), c = es[0]
        faces.append((b, a, a + nv, b + nv))
        fcols.append(c)
pano = mk(fronts + backs, faces, ORANGE, to=flag, fix=False)
lib.paint(pano, ORANGE, fn=lambda p: fcols[p.index])
# normais tiradas da própria conta das dobras: sombreado liso apesar dos triângulos finos do desenho
pano.data.shade_smooth()
nl = []
for p in pano.data.polygons:
    for vi in p.vertices:
        nl.append(p.normal if len(p.vertices) == 4 else norms[vi % nv] * (1 if vi < nv else -1))
pano.data.normals_split_custom_set(nl)
# amarras: argolas na haste e no mastro
for i in range(6):
    x = C0 + 0.02 + (CW - 0.04) * i / 5
    lathe([(0.019, -0.011), (0.031, -0.011), (0.031, 0.011), (0.019, 0.011)], 8, '#f3eee2', frame((x, FY, ROD), X), **F)
    rbox((0.022, 0.034, 0.05), T(x, FY, ROD - 0.042), '#f3eee2', 0, lib.FOSCO, **F)
for v in (0.10, 0.36, 0.62):
    z = ROD - 0.045 - v
    r = 0.027
    lathe([(r, -0.012), (r + 0.012, -0.012), (r + 0.012, 0.012), (r, 0.012)], 10, SLATE, FP @ T(0, 0, z), SATIN, **F)
    rbox((0.05, 0.034, 0.024), T(C0 - 0.004, FY, z), SLATE, 0, SATIN, **F)

# ---------- junta tudo ----------
for o in parts + glows:
    o.data.transform(Rf)
print('PARTE bandeira', lib.stats(flag), 'modulo', lib.stats(parts))
body = lib.join('lander', parts)
glow = lib.join('glow_windows', glows)
lib.bake_ao(body, strength=0.6, distance=0.7)
body = lib.join('lander', [body] + flag)   # a bandeira entra depois: num pano fino a oclusão só mancha o desenho
print('TRIANGULOS', lib.stats([body, glow]))
lib.export(out)
