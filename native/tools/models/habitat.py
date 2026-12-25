# Casco de fora do Habitat 01 (docs/design/MODELOS.md). Só o lado de fora: por dentro a base continua montada em código
# (habitat_interior.py), numa camada que só a câmera de dentro vê. Medidas do módulo em lib.HAB (= data/base.ts): 11×9
# blocos por fora, 3 de altura livre, porta no meio da parede sul.
# A ideia: um casco pressurizado deitado (cilindro "gordo", com as pontas arredondadas), preso por berços num chassi de vigas.
# Por cima do casco escuro vão placas claras de isolamento com frestas; duas cintas laranja; câmara de entrada com escotilha
# grossa e marquise; portinholas redondas; radiadores, canos e escada no fundo; no teto, espinha técnica, painéis solares em
# treliça, prato de comunicação, antena e ventilação.
# As pernas (vão até o chão, que muda) e as luzes ficam no código, nos pontos marcados.
# Coordenadas: o script pensa no jogo (x, y para cima, z para o sul) e converte: jogo (x, y, z) = Blender (x, -z, y).
# A origem é o canto noroeste de baixo do módulo (o mesmo `group.position` do código).
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import lib  # noqa: E402  (primeiro: é ele que traz o bpy)
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402

out, _ = lib.args()
lib.reset()
G = lib.G

SX, SZ = lib.HAB['SX'], lib.HAB['SZ']
DOOR = (lib.HAB['DOOR_AT'], lib.HAB['DOOR_AT'] + 1)  # x da porta na parede sul
DX = (DOOR[0] + DOOR[1]) / 2
WIN_Z = (2.5, 4.5, 6.5)  # janelas leste e oeste (as mesmas por dentro)

WHITE = '#e9e6df'
WHITE2 = '#dcd9d3'
GREY = '#a9abb0'
STEEL = '#b9bcc4'
DARK = '#3b3e47'
BLACK = '#1d1f26'
ORANGE = '#ff5b1f'
GOLD = '#f2bb55'
CELL = '#17265c'
ICE = '#7cc4dc'
WARM = '#ffdcae'

SATIN = lib.tinta(0.3)
GLOSS = lib.tinta(0.6)
BRUSH = lib.metal(0.35)

parts = []  # corpo (uma malha só)
lit = []    # vidros e lâmpadas acesos (material que brilha)


# ---------- ferramentas de malha ----------
def malha(name, verts, faces, color, vary=0.0, fim=SATIN, liso=None, seed=1, para=None, into=None, fn=None):
    """malha a partir de pontos do jogo. `para(centro)` devolve a direção de fora (jogo); sem ela, o Blender decide."""
    bm = bmesh.new()
    vs = [bm.verts.new(G(*v)) for v in verts]
    for f in faces:
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    if para:
        soma = 0.0
        for f in bm.faces:
            c = f.calc_center_median()
            soma += f.normal.dot(Vector(G(*para((c.x, c.z, -c.y))))) * f.calc_area()
        if soma < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    lib.paint(o, color, vary=vary, seed=seed, fim=fim, fn=fn)
    if liso:
        lib.smooth(o, liso)
    (parts if into is None else into).append(o)
    return o


def loft(name, rings, color, fecha=True, tampa0=False, tampa1=False, **kw):
    """pele entre anéis com o mesmo número de pontos. `fecha`: cada anel é um laço"""
    n = len(rings[0])
    verts = [p for r in rings for p in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n if fecha else n - 1):
            k = (j + 1) % n
            faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    if tampa0:
        faces.append(tuple(range(n)))
    if tampa1:
        faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
    return malha(name, verts, faces, color, **kw)


def box(name, x0, y0, z0, x1, y1, z1, color, bev=0.03, seg=1, fim=SATIN, vary=0.0, sub=0, into=None):
    """caixa entre dois cantos, com quinas chanfradas que pegam luz"""
    o = lib.cube(name, x1 - x0, z1 - z0, y1 - y0, x=(x0 + x1) / 2, y=-(z0 + z1) / 2, z=y0)
    if bev:
        lib.bevel(o, bev, segments=seg)
    if sub:
        lib.subdivide(o, sub)
    lib.paint(o, color, vary=vary, fim=fim)
    if bev:
        lib.smooth(o, 50)
    (parts if into is None else into).append(o)
    return o


def base(d):
    """dois eixos perpendiculares a d"""
    d = Vector(d).normalized()
    a = Vector((0, 1, 0)) if abs(d.y) < 0.9 else Vector((1, 0, 0))
    u = d.cross(a).normalized()
    return u, d.cross(u).normalized()


def torno(name, centro, eixo, perfil, color, n=20, fim=SATIN, liso=35, into=None, vary=0.0, cor_fn=None):
    """peça de torno: perfil [(raio, altura no eixo), ...] girado em volta do eixo; raio 0 fecha a ponta"""
    c, d = Vector(centro), Vector(eixo).normalized()
    u, w = base(d)
    verts, faces, ant = [], [], None
    for (r, h) in perfil:
        if r < 1e-5:
            idx = [len(verts)] * n
            verts.append(tuple(c + d * h))
        else:
            idx = list(range(len(verts), len(verts) + n))
            for j in range(n):
                a = 2 * math.pi * j / n
                verts.append(tuple(c + d * h + (u * math.cos(a) + w * math.sin(a)) * r))
        if ant:
            for j in range(n):
                k = (j + 1) % n
                f = []
                for i in (ant[j], ant[k], idx[k], idx[j]):
                    if i not in f:
                        f.append(i)
                if len(f) > 2:
                    faces.append(f)
        ant = idx
    return malha(name, verts, faces, color, fim=fim, liso=liso, into=into, vary=vary, fn=cor_fn)


def cano(name, pts, r, color, n=7, fim=SATIN, liso=62, into=None, pontas=True):
    """tubo contínuo por uma lista de pontos; `pontas=False` quando elas somem dentro de outra peça"""
    pts = [Vector(p) for p in pts]
    rings = []
    u = None
    for i, p in enumerate(pts):
        a = (pts[i] - pts[i - 1]).normalized() if i else None
        b = (pts[i + 1] - pts[i]).normalized() if i < len(pts) - 1 else None
        t = ((a or b) + (b or a)).normalized()
        if u is None:
            u, _w = base(t)
        u = (u - t * u.dot(t)).normalized()
        w = t.cross(u)
        k = r / max(0.5, (a or b).dot(t))
        rings.append([tuple(p + (u * math.cos(2 * math.pi * j / n) + w * math.sin(2 * math.pi * j / n)) * k) for j in range(n)])
    return loft(name, rings, color, tampa0=pontas, tampa1=pontas, fim=fim, liso=liso, into=into)


def curva(pts, r=0.12, seg=3):
    """arredonda os cotovelos de um caminho"""
    pts = [Vector(p) for p in pts]
    res = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        p0 = b + (a - b).normalized() * r
        p1 = b + (c - b).normalized() * r
        for i in range(seg + 1):
            t = i / seg
            res.append(p0 * (1 - t) ** 2 + b * 2 * t * (1 - t) + p1 * t * t)
    res.append(pts[-1])
    return res


def ret(x0, y0, x1, y1, r, z, seg=4):
    """retângulo de cantos redondos no plano xy (na altura z do jogo)"""
    pts = []
    for (cx, cy, a0) in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r, z))
    return pts


# ---------- a forma do casco: superelipse no plano yz, com as pontas em x arredondadas ----------
YC, ZC = 2.4, SZ / 2
RZ, RT, RB, N = 4.28, 3.35, 2.6, 2.5       # meia largura, altura para cima e para baixo do eixo, "quadradice"
X0, X1, PONTA, M = 0.1, SX - 0.1, 1.9, 2.4  # extremos do casco e comprimento das pontas
S0, S1 = X0 + PONTA, X1 - PONTA            # o trecho reto vai de S0 a S1


def meio(a):
    """ponto (dy, dz) da seção inteira no ângulo a (0 = sul, 90° = topo)"""
    c, s = math.cos(a), math.sin(a)
    return (math.copysign(abs(s) ** (2 / N), s) * (RT if s > 0 else RB), math.copysign(abs(c) ** (2 / N), c) * RZ)


_tab = []
_ini = -1.35  # bem abaixo do convés: as pontas mostram a barriga
for _i in range(1601):
    _a = _ini + (math.pi - 2 * _ini) * _i / 1600
    _p = meio(_a)
    _tab.append((_tab[-1][0] + math.dist(_p, _tab[-1][1]) if _tab else 0.0, _p))
_zero = next(t for t, p in _tab if p[0] >= 1.0 - YC)  # u = 0 no convés (y = 1), do lado sul
_tab = [(t - _zero, p) for t, p in _tab]
L = _tab[-1][0] - _zero  # do convés sul ao convés norte por cima (a barriga é igual dos dois lados)


def arco(u):
    """(dy, dz) a `u` blocos do convés sul, andando pela pele"""
    u = max(_tab[0][0], min(_tab[-1][0], u))
    lo, hi = 0, len(_tab) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if _tab[m][0] <= u:
            lo = m
        else:
            hi = m
    a, b = _tab[lo], _tab[hi]
    t = (u - a[0]) / max(1e-9, b[0] - a[0])
    return (a[1][0] + (b[1][0] - a[1][0]) * t, a[1][1] + (b[1][1] - a[1][1]) * t)


def estreita(x):
    """quanto a seção encolhe na ponta"""
    d = max(0.0, S0 - x, x - S1) / PONTA
    return max(0.0, 1 - min(1.0, d) ** M) ** (1 / M)


def campo(p):
    x, y, z = p
    dy, dz = y - YC, z - ZC
    k = ((abs(dy) / (RT if dy > 0 else RB)) ** N + (abs(dz) / RZ) ** N) ** (1 / N)
    return k ** M + (max(0.0, S0 - x, x - S1) / PONTA) ** M


def normal(p):
    e = 1e-3
    g = [campo([p[j] + (e if i == j else 0) for j in range(3)]) - campo([p[j] - (e if i == j else 0) for j in range(3)]) for i in range(3)]
    return Vector(g).normalized()


def pele(x, u, fora=0.0):
    """ponto do casco: x ao longo, u pela pele, `fora` para fora"""
    k = estreita(x)
    dy, dz = arco(u)
    p = Vector((x, YC + dy * k, ZC + dz * k))
    return p + normal(p) * fora if fora else p


def topo(x, z):
    """altura do casco em (x, z)"""
    k = estreita(x)
    return YC + k * RT * max(0.0, 1 - (abs(z - ZC) / (RZ * k)) ** N) ** (1 / N)


def u_de(y, norte=False):
    """u da pele na altura y (lado sul ou norte)"""
    a, b = 0.0, L / 2
    for _ in range(40):
        m = (a + b) / 2
        if YC + arco(m)[0] < y:
            a = m
        else:
            b = m
    return L - a if norte else a


def placa(name, xa, xb, ua, ub, color, nx=2, nu=4, h=0.075, ch=0.035, fim=SATIN, liso=50, amassa=0.0, seed=1, vary=0.0):
    """placa de isolamento que acompanha o casco: face de cima, chanfro e lateral"""
    rnd = random.Random(seed)
    # quadro de amostras: borda de baixo, borda da lateral, chanfro, miolo..., e o espelho
    xs = [(xa, 0.0), (xa, h - ch)] + [(xa + ch + (xb - xa - 2 * ch) * i / nx, h) for i in range(nx + 1)] + [(xb, h - ch), (xb, 0.0)]
    us = [(ua, 0.0), (ua, h - ch)] + [(ua + ch + (ub - ua - 2 * ch) * i / nu, h) for i in range(nu + 1)] + [(ub, h - ch), (ub, 0.0)]
    verts, faces = [], []
    for (x, hx) in xs:
        for (u, hu) in us:
            f = min(hx, hu)
            if amassa and f == h:
                f += rnd.uniform(-amassa, amassa)
            verts.append(tuple(pele(x, u, f)))
    n = len(us)
    ult_i, ult_j = len(xs) - 2, n - 2
    for i in range(len(xs) - 1):
        for j in range(n - 1):
            if i in (0, ult_i) and j in (0, ult_j):
                continue  # os cantos da lateral têm área quase zero
            faces.append((i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j))
    if amassa:  # folha metálica: triângulos soltos, sem alisar
        novas = []
        for f in faces:
            novas += [(f[0], f[1], f[2]), (f[0], f[2], f[3])] if rnd.random() < 0.5 else [(f[0], f[1], f[3]), (f[1], f[2], f[3])]
        faces = novas
    return malha(name, verts, faces, color, fim=fim, liso=None if amassa else liso, vary=vary, seed=seed,
                 para=lambda c: normal(c))


# ---------- chassi: viga em I em volta, travessas e macacos nos cantos ----------
box('mesa', 0.0, 0.80, 0.0, SX, 0.98, SZ, GREY, bev=0.04, fim=BRUSH, sub=1)
box('alma', 0.22, 0.16, 0.22, SX - 0.22, 0.82, SZ - 0.22, DARK, bev=0, sub=2)
box('aba', 0.04, 0.02, 0.04, SX - 0.04, 0.18, SZ - 0.04, GREY, bev=0.04, fim=BRUSH)
for x in (2.0, 3.55, 7.45, 9.0):
    for z0, z1 in ((0.07, 0.24), (SZ - 0.24, SZ - 0.07)):
        box('nervura', x - 0.05, 0.17, z0, x + 0.05, 0.81, z1, GREY, bev=0, fim=BRUSH)
for z in (2.6, 4.5, 6.4):
    for x0, x1 in ((0.07, 0.24), (SX - 0.24, SX - 0.07)):
        box('nervura', x0, 0.17, z - 0.05, x1, 0.81, z + 0.05, GREY, bev=0, fim=BRUSH)
CANTOS = ((0.5, 0.5), (SX - 0.5, 0.5), (0.5, SZ - 0.5), (SX - 0.5, SZ - 0.5))
for (cx, cz) in CANTOS:
    # macaco: caixa reforçada onde a perna entra
    box('macaco', cx - 0.52, 0.0, cz - 0.52, cx + 0.52, 1.08, cz + 0.52, GREY, bev=0.07, fim=BRUSH)
    for y in (0.66,):  # aba da caixa
        box('macaco_cinta', cx - 0.55, y, cz - 0.55, cx + 0.55, y + 0.14, cz + 0.55, WHITE2, bev=0.03)

# ---------- casco escuro (aparece nas frestas) ----------
PORTA = (3.9, 7.1)          # vão da câmara de entrada, em x
U_PORTA = u_de(3.98)        # até onde ela sobe pela pele
XS = [X0 + 0.02, 0.2, 0.4, 0.7, 1.1, 1.6, S0, 3.0, PORTA[0], DX, PORTA[1], 8.0, S1, 9.4, 9.9, 10.3, 10.6, 10.8, X1 - 0.02]
US = [-1.5, -0.7] + [U_PORTA * i / 5 for i in range(5)] + [U_PORTA + (L - 2 * U_PORTA) * i / 10 for i in range(11)] + [L - U_PORTA * i / 5 for i in range(4, -1, -1)] + [L + 0.7, L + 1.5]
verts = [tuple(pele(x, u)) for x in XS for u in US]
nu = len(US)
faces = []
for i in range(len(XS) - 1):
    for j in range(nu - 1):
        if XS[i] >= PORTA[0] - 0.01 and XS[i + 1] <= PORTA[1] + 0.01 and US[j + 1] <= U_PORTA + 0.01:
            continue  # o vão da porta
        if S0 - 0.01 <= XS[i] and XS[i + 1] <= S1 + 0.01 and (US[j] < -0.01 or US[j + 1] > L + 0.01):
            continue  # abaixo do convés, só nas pontas
        faces.append((i * nu + j, i * nu + j + 1, (i + 1) * nu + j + 1, (i + 1) * nu + j))
malha('casco', verts, faces, DARK, fim=SATIN, liso=60, para=lambda c: normal(c))

# ---------- placas ----------
F = 0.045  # meia fresta
RIBS = (S0, PORTA[0], DX, PORTA[1], S1)
linhas = [0.06, 0.72, 1.95, U_PORTA, U_PORTA + 1.45, L / 2 - 0.62]
linhas = linhas + [L - u for u in reversed(linhas)]
MEIA = 0.10  # meia largura das cintas
seed = 0
for bi, (a, b) in enumerate(zip(RIBS, RIBS[1:])):
    xa, xb = a + MEIA + 0.03, b - MEIA - 0.03
    central = bi in (1, 2)
    for ri, (ua, ub) in enumerate(zip(linhas, linhas[1:])):
        seed += 1
        sul = ri < 3
        if central and sul:
            continue
        if ri == 5:
            continue  # a espinha técnica cobre o topo
        if bi == 3 and ri in (1, 2):  # a placa do "01" é uma só
            if ri == 1:
                placa('placa01', xa, xb, linhas[1] + F, linhas[3] - F, WHITE, nx=2, nu=7, seed=seed)
            continue
        if ri in (0, len(linhas) - 2):  # manta dourada na barriga
            placa('manta', xa, xb, ua, ub - F, GOLD, nx=5, nu=3, h=0.07, fim=lib.metal(0.8), amassa=0.022, seed=seed, vary=0.1)
            continue
        cor = WHITE2 if (bi * 3 + ri * 5) % 7 in (1, 4) else WHITE
        placa('placa', xa, xb, ua + F, ub - F, cor, nx=2, nu=4 if ri in (3, 6) else 3, seed=seed)

# cintas estruturais em volta do casco (as das pontas são laranja)
for i, x in enumerate(RIBS):
    ponta = i in (0, 4)
    m, h = (0.13, 0.15) if ponta else (MEIA, 0.12)
    ua = U_PORTA + 0.12 if i == 2 else 0.0
    n = 20
    rings = []
    for k in range(n + 1):
        u = ua + (L - ua) * k / n
        rings.append([tuple(pele(x + dx, u, f)) for dx, f in ((-m, 0.0), (-m, h - 0.04), (-m + 0.04, h), (m - 0.04, h), (m, h - 0.04), (m, 0.0))])
    loft('cinta', rings, ORANGE if ponta else STEEL, fecha=False, fim=GLOSS if ponta else BRUSH, liso=40, para=lambda c: normal(c))

def vidro(o, d, r, h, n=20):
    """vidro aceso em degradê: a luz do teto lá dentro em cima, a sala mais escura embaixo"""
    d = Vector(d).normalized()
    lado_ = Vector((0, 1, 0)).cross(d).normalized()
    cima = d.cross(lado_)
    c = Vector(o) + d * h
    pts = [(math.cos(math.pi * i / (n // 2)), math.sin(math.pi * i / (n // 2))) for i in range(n // 2 + 1)]
    verts, faces, alt = [], [], []
    for (y, x) in pts:
        for sx in (-1, 1):
            verts.append(tuple(c + cima * y * r + lado_ * sx * x * r))
            alt.append(y)
    for i in range(len(pts) - 1):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2) if 0 < i < len(pts) - 2 else ((a, a + 3, a + 2) if i == 0 else (a, a + 1, a + 2)))
    ob = malha('vidro', verts, faces, ICE, para=lambda _c: d, into=lit)
    baixo, meio_, alto = (lib.hex_rgb(q) for q in ('#1f5670', '#4e9fbd', '#9adcee'))
    col = ob.data.color_attributes['Col']
    for lp in ob.data.loops:
        t = (alt[lp.vertex_index] + 1) / 2
        q = (baixo, meio_, t * 2) if t < 0.5 else (meio_, alto, t * 2 - 1)
        col.data[lp.index].color_srgb = tuple(q[0][k] * (1 - q[2]) + q[1][k] * q[2] for k in range(3)) + (1.0,)


# ---------- pontas: anel de placas e tampa ----------
for lado in (0, 1):
    def X(d, lado=lado):  # distância da ponta para x
        return X0 + d if lado == 0 else X1 - d
    cortes = [0.72, 2.6, 4.45, L / 2, L - 4.45, L - 2.6, L - 0.72]
    a, b = sorted((X(0.42), X(PONTA - 0.17)))
    for ri, (ua, ub) in enumerate(zip(cortes, cortes[1:])):
        placa('placa_ponta', a, b, ua + F, ub - F, WHITE2 if ri in (1, 4) else WHITE, nx=3, nu=4, seed=50 + ri)
    for ua, ub in ((-1.3, 0.72 - F), (L - 0.72 + F, L + 1.3)):
        placa('manta_ponta', a, b, ua, ub, GOLD, nx=4, nu=5, h=0.07, fim=lib.metal(0.8), amassa=0.02, seed=80 + lado, vary=0.1)
    # tampa: disco branco que acompanha a curva, em grade (a sombra assada fica suave)
    q = 10
    kfim = estreita(X(0.42)) - 0.004

    def na_tampa(a, b, k, f):
        """(a, b) no quadrado de -1 a 1 -> ponto da tampa, com a borda em k"""
        v = (abs(a) ** N + abs(b) ** N) ** (1 / N)
        k *= max(abs(a), abs(b))
        e = k / v if v else 0.0
        p = Vector((X(PONTA * (1 - (1 - k ** M) ** (1 / M))), YC + b * e * (RT if b > 0 else RB), ZC + a * e * RZ))
        return tuple(p + (normal(p) if k else Vector((-1 if lado == 0 else 1, 0, 0))) * f)
    verts = [na_tampa(2 * i / q - 1, 2 * j / q - 1, kfim - 0.04, 0.075) for i in range(q + 1) for j in range(q + 1)]
    faces = [(i * (q + 1) + j, i * (q + 1) + j + 1, (i + 1) * (q + 1) + j + 1, (i + 1) * (q + 1) + j) for i in range(q) for j in range(q)]
    borda = [(i, 0) for i in range(q)] + [(q, j) for j in range(q)] + [(i, q) for i in range(q, 0, -1)] + [(0, j) for j in range(q, 0, -1)]
    ant = [i * (q + 1) + j for i, j in borda]
    for k, f in ((kfim - 0.02, 0.045), (kfim - 0.02, 0.0)):
        novo = list(range(len(verts), len(verts) + len(borda)))
        verts += [na_tampa(2 * i / q - 1, 2 * j / q - 1, k, f) for i, j in borda]
        faces += [(ant[m], ant[(m + 1) % len(borda)], novo[(m + 1) % len(borda)], novo[m]) for m in range(len(borda))]
        ant = novo
    malha('tampa', verts, faces, WHITE, liso=50, para=lambda c, lado=lado: (-1 if lado == 0 else 1, 0, 0))

    # anteparo: duas nervuras de cima a baixo e três portinholas com chapa de reforço
    s = -1 if lado == 0 else 1
    xb0 = 0.0 if lado == 0 else SX

    def face(y, z, f=0.0):
        """ponto da tampa em (y, z), com `f` para fora"""
        dy, dz = y - YC, z - ZC
        k = ((abs(dy) / (RT if dy > 0 else RB)) ** N + (abs(dz) / RZ) ** N) ** (1 / N)
        p = Vector((X(PONTA * (1 - max(0.0, 1 - k ** M) ** (1 / M))), y, z))
        return p + normal(p) * f
    for z in (3.5, 5.5):
        rings = []
        for i in range(11):
            y = 0.95 + (4.64 - 0.95) * i / 10
            rings.append([tuple(face(y, z + dz, f)) for dz, f in ((-0.12, 0.05), (-0.12, 0.13), (-0.08, 0.17), (0.08, 0.17), (0.12, 0.13), (0.12, 0.05))])
        loft('nervura_ponta', rings, STEEL, tampa0=True, tampa1=True, fim=BRUSH, liso=40)
    for z in WIN_Z:
        o = Vector((xb0, 2.75, z))
        torno('reforco', o, (s, 0, 0), [(0.72, -0.25), (0.71, 0.0), (0.60, 0.045)], DARK, n=20, liso=45)
        torno('moldura', o, (s, 0, 0), [(0.62, 0.02), (0.62, 0.10), (0.57, 0.15), (0.47, 0.15), (0.42, 0.045)], STEEL, n=20, fim=BRUSH, liso=50)
        vidro(o, (s, 0, 0), 0.43, 0.05)
        for k in range(8):  # parafusos
            t = 2 * math.pi * (k + 0.5) / 8
            p = o + Vector((s * 0.14, math.sin(t) * 0.52, math.cos(t) * 0.52))
            torno('parafuso', p, (s, 0, 0), [(0.04, 0.0), (0.0, 0.03)], DARK, n=6, fim=BRUSH, liso=None)

# ---------- câmara de entrada ----------
SUL = SZ  # a face da parede sul
AX0, AX1, AY0, AY1 = 4.02, 6.98, 0.9, 3.92
rings = []
for d, z in ((0.0, 7.7), (0.0, SUL - 0.12), (0.03, SUL - 0.05), (0.10, SUL)):
    rings.append(ret(AX0 + d, AY0, AX1 - d, AY1 - d, 0.42 - d, z, seg=5))
rings.append(ret(DOOR[0] - 0.3, AY0 + 0.02, DOOR[1] + 0.3, 3.3, 0.14, SUL, seg=5))
loft('camara', rings, WHITE, liso=45, para=lambda c: (c[0] - DX, c[1] - 2.4, 0.3))
# cinta da câmara, onde ela sai do casco
rings = [ret(AX0 - a, AY0, AX1 + a, AY1 + a, 0.42 + a, z, seg=5) for a, z in ((0.0, 8.46), (0.05, 8.50), (0.05, 8.64), (0.0, 8.68))]
loft('cinta_camara', rings, STEEL, fim=BRUSH, liso=40, para=lambda c: (c[0] - DX, c[1] - 2.4, 0))

# escotilha: moldura grossa e escura, com um filete laranja por dentro
H0, H1 = DOOR[0], DOOR[1]
perfil = ((0.42, 0.0), (0.42, 0.25), (0.35, 0.32), (0.13, 0.32), (0.08, 0.27))
rings = [ret(H0 - d, 1.0 - min(d, 0.12) - 0.02, H1 + d, 3.0 + d, 0.05 + d * 0.55, SUL + z) for d, z in perfil]
loft('escotilha', rings, DARK, fim=GLOSS, liso=45, para=lambda c: (0, 0, 1))
rings = [ret(H0 - d, 1.0 - d * 0.2, H1 + d, 3.0 + d, 0.05 + d * 0.55, SUL + z) for d, z in ((0.08, 0.27), (0.08, 0.20), (0.0, 0.12))]
loft('filete', rings, ORANGE, fim=GLOSS, liso=45, para=lambda c: (0, 0, 1))
rings = [ret(H0, 1.0, H1, 3.0, 0.05, z) for z in (SUL + 0.12, SUL - 1.2)]
loft('tunel', rings, GREY, liso=45, para=lambda c: (DX - c[0], 2 - c[1], 0))
for i in range(3):  # trincos da escotilha
    for x, s in ((H0 - 0.42, -1), (H1 + 0.42, 1)):
        y = 1.45 + i * 0.6
        a, b = sorted((x - s * 0.12, x + s * 0.05))
        box('trinco', a, y - 0.06, SUL - 0.01, b, y + 0.06, SUL + 0.345, GREY, bev=0.02, fim=BRUSH)

# sala por dentro: só o que se vê pela porta aberta (piso, teto, fundo e lados)
r = ((1.0, 1.0, 1.0), (SX - 1.0, 1.0, 1.0), (SX - 1.0, 1.0, SUL - 1.2), (1.0, 1.0, SUL - 1.2))
t = [(x, 3.7, z) for x, _y, z in r]
malha('sala', [*r, *t], [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7)], GREY, para=lambda c: (DX - c[0], 2.3 - c[1], 4.5 - c[2]))

# marquise laranja, arqueada, com mãos-francesas
n = 12
cx0, cx1 = DX - 1.36, DX + 1.36


def marquise(z, dy, fold=0.0):
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append((cx0 + fold + (cx1 - cx0 - 2 * fold) * t, 3.60 + 0.30 * (1 - (2 * t - 1) ** 2) ** 0.8 + dy, z))
    return pts + [(x, y - 0.13, zz) for x, y, zz in reversed(pts)]


loft('marquise', [marquise(SUL - 0.35, 0), marquise(SUL + 0.70, 0), marquise(SUL + 0.76, -0.03, 0.03)], ORANGE, tampa0=True, tampa1=True, fim=GLOSS, liso=45)
for x in (DX - 1.18, DX + 1.18):
    malha('mao', [(x + dx, y, z) for dx in (-0.04, 0.04) for y, z in ((3.60, SUL - 0.02), (3.60, SUL + 0.58), (3.52, SUL + 0.58), (3.05, SUL + 0.06), (3.05, SUL - 0.02))],
          [(0, 1, 2, 3, 4), (5, 6, 7, 8, 9), (0, 1, 6, 5), (1, 2, 7, 6), (2, 3, 8, 7), (3, 4, 9, 8), (4, 0, 5, 9)], DARK)
# corrimãos dos dois lados, painel de comando e bocal de serviço
for x in (H0 - 0.68, H1 + 0.68):
    cano('corrimao', curva([(x, 1.45, SUL - 0.03), (x, 1.45, SUL + 0.17), (x, 2.75, SUL + 0.17), (x, 2.75, SUL - 0.03)], 0.09), 0.036, ORANGE, n=6, fim=GLOSS, pontas=False)
    for y in (1.45, 2.75):
        torno('base_corrimao', (x, y, SUL), (0, 0, 1), [(0.08, -0.01), (0.08, 0.03), (0.0, 0.03)], DARK, n=10)
# luminária da porta (a luz é do código) e dois holofotes sobre a marquise
box('luminaria', DX - 0.2, 3.12, SUL + 0.28, DX + 0.2, 3.32, SUL + 0.42, BLACK, bev=0.04)
torno('bulbo', (DX, 3.22, SUL + 0.42), (0, 0, 1), [(0.075, 0.0), (0.06, 0.04), (0.0, 0.06)], WHITE, n=10, fim=GLOSS)
for s in (-1, 1):
    p = Vector((DX + s * 0.98, 4.14, SUL + 0.42))
    d = Vector((s * 0.30, -0.42, 1.0)).normalized()
    box('pe_holofote', p.x - 0.05, 3.68, p.z - 0.1, p.x + 0.05, 4.10, p.z - 0.02, DARK, bev=0.02)
    torno('holofote', p, d, [(0.0, -0.20), (0.09, -0.20), (0.15, -0.08), (0.18, 0.10), (0.18, 0.14), (0.15, 0.14), (0.14, 0.09)], DARK, n=12, fim=GLOSS, liso=45)
    torno('foco', p, d, [(0.145, 0.10), (0.0, 0.10)], WARM, n=12, into=lit, liso=None)

# portinhola redonda na frente, à esquerda da porta (presa na placa)
o = pele(2.95, 1.98, 0.05)
d = normal(o)
torno('moldura_sul', o, d, [(0.60, -0.03), (0.60, 0.10), (0.54, 0.16), (0.43, 0.16), (0.38, 0.05)], STEEL, n=20, fim=BRUSH, liso=50)
vidro(o, d, 0.39, 0.06)
u0, w0 = base(d)
for k in range(8):
    t = 2 * math.pi * (k + 0.5) / 8
    torno('parafuso', o + (u0 * math.cos(t) + w0 * math.sin(t)) * 0.485 + d * 0.155, d, [(0.04, 0.0), (0.0, 0.03)], DARK, n=6, liso=None)

# ---------- "01" na placa da direita ----------
CX01, U01, E01 = 8.05, 2.0, 0.21  # centro em x, centro na pele, grossura do traço


def traco(pts):
    """fita chata sobre a placa: pts = [(x, u), ...] por fora e por dentro, em pares"""
    verts, faces = [], []
    for (a, b) in pts:
        for (x, u) in (a, b):
            verts.append(tuple(pele(x, u, 0.092)))
            verts.append(tuple(pele(x, u, 0.06)))
    for i in range(len(pts) - 1):
        p, q = i * 4, i * 4 + 4
        faces += [(p, p + 2, q + 2, q), (p, q, q + 1, p + 1), (p + 2, p + 3, q + 3, q + 2)]
    faces += [(0, 1, 3, 2), (len(verts) - 4, len(verts) - 2, len(verts) - 1, len(verts) - 3)]
    malha('numero', verts, faces, BLACK, fim=SATIN, para=lambda c: normal(c))


def volta(cx, cu, hw, hh, r, seg=5):
    pts = []
    for (sx, su, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + sx * (hw - r) + math.cos(a) * r, cu + su * (hh - r) + math.sin(a) * r))
    return pts


def fecha_com_lados(p):
    """parte os trechos longos para a fita acompanhar a curva do casco"""
    res = []
    for a, b in zip(p, p[1:] + p[:1]):
        k = max(1, int(math.dist(a[0], b[0]) / 0.25))
        for i in range(k):
            t = i / k
            res.append(tuple(tuple(a[m][c] * (1 - t) + b[m][c] * t for c in (0, 1)) for m in (0, 1)))
    return res + [res[0]]


HH = 0.80
traco(fecha_com_lados(list(zip(volta(CX01 - 0.30, U01, 0.40, HH, 0.34), volta(CX01 - 0.30, U01, 0.40 - E01, HH - E01, 0.34 - E01)))))
xu = CX01 + 0.52
traco([((xu + E01 / 2, U01 - HH + 2 * HH * i / 6), (xu - E01 / 2, U01 - HH + 2 * HH * i / 6)) for i in range(7)])
traco([((xu - E01 / 2 - 0.23, U01 + HH - 0.42), (xu - E01 / 2 - 0.23, U01 + HH - 0.20)), ((xu - E01 / 2, U01 + HH - 0.22), (xu - E01 / 2, U01 + HH))])

# ---------- canos na borda do chassi ----------
for k, (r, cor, fim) in enumerate(((0.075, WHITE, SATIN), (0.05, STEEL, BRUSH))):
    z = SUL - 0.13 - k * 0.17
    for x0, x1 in ((1.0, 4.1), (6.9, SX - 1.0)):
        cano('conduite', [(x0, 1.11, z), (x1, 1.11, z)], r, cor, n=10, fim=fim)
for x in (1.5, 2.75, 3.6, 7.4, 8.3, 9.5):
    box('bracadeira', x - 0.05, 0.97, SUL - 0.40, x + 0.05, 1.21, SUL - 0.03, DARK, bev=0)

for lado in (0, 1):  # e nas pontas
    x = 0.13 if lado == 0 else SX - 0.13
    cano('conduite', [(x, 1.11, 1.0), (x, 1.11, SZ - 1.0)], 0.075, WHITE, n=10)
    for z in (1.6, 3.5, 5.5, 7.4):
        box('bracadeira', x - 0.10, 0.97, z - 0.05, x + 0.10, 1.21, z + 0.05, DARK, bev=0)

# ---------- berços: braços que abraçam o casco ----------
for x in (S0, S1, PORTA[0] - 0.02, PORTA[1] + 0.02):
    for norte in (False, True):
        larg = 0.17
        dentro = [pele(x, L - u if norte else u, 0.10) for u in (0.0, 0.3, 0.6, 0.9, 1.2)]
        zf = 0.02 if norte else SUL - 0.02
        s = -1 if norte else 1
        fora = [Vector((x, dentro[-1].y + 0.02, dentro[-1].z + s * 0.12)), Vector((x, 1.72, zf)), Vector((x, 0.97, zf))]
        contorno = [(p.y, p.z) for p in dentro + fora]
        m = len(contorno)
        verts = [(x + dx, y, z) for dx in (-larg, larg) for y, z in contorno]
        o = malha('berco', verts, [tuple(range(m)), tuple(range(m, 2 * m))] + [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)], GREY, fim=BRUSH)
        lib.bevel(o, 0.03, angle=50)
        lib.paint(o, GREY, fim=BRUSH)
        lib.smooth(o, 50)
        torno('pino', (x, 1.42, zf - s * 0.02), (0, 0, s), [(0.10, 0.0), (0.10, 0.05), (0.0, 0.07)], DARK, n=8)

# ---------- cantos: garrafas de oxigênio e água, com a luz de posição em cima ----------
for i, (cx, cz) in enumerate(CANTOS):
    sx, sz = (-1 if cx < 5 else 1), (-1 if cz < 5 else 1)
    px, pz = cx - sx * 0.02, cz + sz * 0.03
    def cor_tanque(f):
        y = f.center.z
        return ORANGE if 2.62 < y < 2.76 else STEEL if y > 3.10 or y < 1.12 else WHITE
    torno('tanque', (px, 1.02, pz), (0, 1, 0), [(0.30, 0.0), (0.30, 0.12), (0.37, 0.20), (0.42, 0.34), (0.42, 1.60), (0.42, 1.74), (0.37, 1.95), (0.25, 2.06), (0.16, 2.09), (0.16, 2.17), (0.0, 2.17)],
          WHITE, n=16, fim=GLOSS, liso=50, cor_fn=cor_tanque)
    for y in (1.50, 2.36):
        torno('abracadeira', (px, y, pz), (0, 1, 0), [(0.40, 0.0), (0.45, 0.02), (0.45, 0.12), (0.40, 0.14)], DARK, n=16, liso=40)
        cano('tirante', [(px - sx * 0.3, y + 0.07, pz - sz * 0.2), (px - sx * 0.8, y + 0.07, pz - sz * 0.8)], 0.05, DARK, n=6)
    torno('lampada_base', (px, 3.18, pz), (0, 1, 0), [(0.10, 0.0), (0.10, 0.05), (0.05, 0.07), (0.05, 0.14), (0.0, 0.15)], BLACK, n=8, liso=40)
    lib.empty(f'beacon_{i}', G(px, 3.39, pz))

# ---------- parede norte: radiadores, bomba e escada ----------
for (x0, x1) in ((S0 + 0.26, PORTA[0] - 0.26), (PORTA[1] + 0.26, S1 - 0.26)):
    box('rad_fundo', x0, 1.42, 0.02, x1, 3.72, 0.10, DARK, bev=0.02)
    for y in (1.36, 3.66):
        cano('rad_coletor', [(x0 - 0.04, y + 0.06, -0.02), (x1 + 0.04, y + 0.06, -0.02)], 0.09, STEEL, n=10, fim=BRUSH)
    m = 12
    for i in range(m):
        x = x0 + 0.06 + (x1 - x0 - 0.12) * i / (m - 1)
        box('aleta', x - 0.02, 1.50, -0.14, x + 0.02, 3.64, 0.03, WHITE, bev=0)
    for y in (1.9, 3.1):  # suportes até o casco
        box('rad_pe', x0 + 0.2, y, 0.08, x1 - 0.2, y + 0.12, 0.42, DARK, bev=0)
# bomba de calor, com canos para os dois radiadores
box('bomba', 5.80, 0.97, 0.03, 6.86, 2.05, 0.75, WHITE2, bev=0.08, seg=2)
torno('ventoinha_aro', (6.33, 1.50, 0.035), (0, 0, -1), [(0.38, 0.0), (0.38, 0.06), (0.33, 0.08), (0.30, 0.05), (0.30, 0.01)], DARK, n=20, liso=45)
torno('ventoinha', (6.33, 1.50, 0.03), (0, 0, -1), [(0.30, 0.01), (0.10, 0.015), (0.09, 0.05), (0.0, 0.06)], BLACK, n=20)
for k in range(6):
    a = math.pi * k / 3
    c = Vector((6.33, 1.50, 0.0))
    e = Vector((math.cos(a), math.sin(a), 0))
    cano('pa', [c + e * 0.07 + Vector((0, 0, -0.005)), c + e * 0.31 + Vector((0, 0, -0.03))], 0.022, STEEL, n=4, liso=None)
cano('cano_n1', curva([(6.6, 2.0, 0.24), (6.6, 2.42, 0.03), (7.2, 2.42, 0.03), (7.2, 1.42, -0.02), (7.42, 1.42, -0.02)], 0.10), 0.055, WHITE)
cano('cano_n2', curva([(5.98, 1.30, 0.10), (5.98, 1.18, -0.02), (3.66, 1.18, -0.02), (3.66, 1.42, -0.02), (3.55, 1.42, -0.02)], 0.08), 0.055, WHITE)
# escada de serviço, do convés ao teto
for dx in (-0.27, 0.27):
    cano('longarina', [(4.70 + dx, 1.0, 0.10)] + [pele(4.70 + dx, u, 0.22) for u in [L - 0.62 - (L / 2 - 1.35) * i / 9 for i in range(10)]] + [pele(4.70 + dx, L / 2 + 0.60, 0.06)], 0.035, ORANGE, n=6, fim=GLOSS)
for i in range(13):
    u = L - 0.45 - i * 0.36
    cano('degrau', [pele(4.43, u, 0.215), pele(4.97, u, 0.215)], 0.03, STEEL, n=6, fim=BRUSH, pontas=False)

# ---------- teto: espinha técnica ----------
YT = topo(DX, ZC)  # crista do casco
box('espinha', 2.25, YT - 0.25, ZC - 0.62, 8.75, YT + 0.12, ZC + 0.62, WHITE2, bev=0.07, sub=1)
for i in range(7):  # tampas de acesso
    x = 2.45 + i * 0.9
    if i == 3:
        continue
    box('tampa_servico', x, YT + 0.10, ZC - 0.46, x + 0.74, YT + 0.17, ZC + 0.46, GREY if i % 2 else DARK, bev=0)
for z in (ZC - 0.80, ZC + 0.80):  # canos que correm ao lado
    y = topo(DX, z) + 0.14
    cano('cano_teto', [(2.3, y, z), (8.7, y, z)], 0.06, STEEL, fim=BRUSH)
    for x in (2.7, 4.3, 6.7, 8.3):
        box('presilha', x - 0.05, y - 0.14, z - 0.10, x + 0.05, y + 0.085, z + 0.10, DARK, bev=0)

# ---------- painéis solares: mastro, treliça e duas asas ----------
MZ = ZC - 0.1
YP = YT + 1.35
torno('mastro', (DX, YT + 0.05, MZ), (0, 1, 0), [(0.42, 0.0), (0.42, 0.10), (0.30, 0.16), (0.17, 0.24), (0.13, 0.40), (0.12, 1.10), (0.17, 1.14), (0.17, 1.40), (0.0, 1.43)], STEEL, n=14, fim=BRUSH, liso=40)
TILT = math.radians(24)
ey = Vector((0, math.cos(TILT), math.sin(TILT)))    # normal do painel (para cima e para o sul)
ez = Vector((0, -math.sin(TILT), math.cos(TILT)))   # descendo o painel


def P(x, a, h):
    """ponto no plano do painel: x, distância do eixo (sul positivo), altura acima do painel"""
    return Vector((x, YP, MZ)) + ez * a + ey * h


def caixa_p(name, x0, x1, a0, a1, h0, h1, color, fim=SATIN, into=None):
    v = [tuple(P(x, a, h)) for x in (x0, x1) for a in (a0, a1) for h in (h0, h1)]
    return malha(name, v, [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)], color, fim=fim)


for s in (-1, 1):
    # treliça de três banzos ao longo da asa
    xa, xb = DX + s * 0.12, DX + s * 4.32
    banzos = [(-0.13, -0.10), (0.13, -0.10), (0.0, -0.32)]
    for a, h in banzos:
        cano('banzo', [P(xa, a, h), P(xb, a, h)], 0.032, STEEL, n=6, fim=BRUSH)
    m = 6
    for i in range(m):
        x0 = xa + (xb - xa) * i / m
        x1 = xa + (xb - xa) * (i + 0.5) / m
        x2 = xa + (xb - xa) * (i + 1) / m
        for a in (-0.13, 0.13):
            cano('diagonal', [P(x0, a, -0.10), P(x1, 0.0, -0.32)], 0.02, STEEL, n=4, fim=BRUSH, liso=None, pontas=False)
            cano('diagonal', [P(x1, 0.0, -0.32), P(x2, a, -0.10)], 0.02, STEEL, n=4, fim=BRUSH, liso=None, pontas=False)
    # dois quadros por asa
    for q in range(2):
        x0, x1 = sorted((DX + s * (0.42 + q * 1.98), DX + s * (0.42 + q * 1.98 + 1.90)))
        W, FR = 1.12, 0.06
        caixa_p('chapa', x0 + 0.02, x1 - 0.02, -W + 0.02, W - 0.02, -0.03, 0.0, GREY)
        for a0, a1 in ((-W, -W + FR), (W - FR, W)):
            caixa_p('quadro', x0, x1, a0, a1, -0.06, 0.04, WHITE)
        for xx in (x0, x1 - FR):
            caixa_p('quadro', xx, xx + FR, -W + FR, W - FR, -0.06, 0.04, WHITE)
        caixa_p('quadro_eixo', x0 + FR, x1 - FR, -0.03, 0.03, -0.10, 0.03, WHITE)
        # células: 5 por 3 de cada lado do eixo, com frestas claras
        nx, na = 5, 3
        for lado in (-1, 1):
            a0, a1 = (0.045, W - FR - 0.015)
            for i in range(nx):
                for j in range(na):
                    cx0_, cx1_ = (x0 + FR + 0.015 + (x1 - x0 - 2 * FR - 0.03) * (i + e) / nx for e in (0.0, 1.0))
                    ca0, ca1 = (a0 + (a1 - a0) * (j + e) / na for e in (0.0, 1.0))
                    g = 0.018
                    v = [tuple(P(x, lado * a, 0.018)) for x, a in ((cx0_ + g, ca0 + g), (cx1_ - g, ca0 + g), (cx1_ - g, ca1 - g), (cx0_ + g, ca1 - g))]
                    malha('celula', v, [(0, 1, 2, 3)], CELL, fim=lib.tinta(0.8), para=lambda c: ey)
        for a in (-0.6, 0.6):  # reforço por baixo
            caixa_p('longarina_p', x0 + 0.05, x1 - 0.05, a - 0.03, a + 0.03, -0.09, -0.03, STEEL)

# ---------- prato de comunicação (ombro sudoeste do teto) ----------
px, pz = 2.95, 6.75
py = topo(px, pz)
torno('pedestal', (px, py - 0.12, pz), (0, 1, 0), [(0.36, 0.0), (0.36, 0.22), (0.30, 0.28), (0.16, 0.32), (0.13, 0.62), (0.0, 0.62)], DARK, n=16, liso=40)
c = Vector((px, py + 0.62, pz))
d = Vector((0.42, 0.72, 0.62)).normalized()
box('garfo', px - 0.16, py + 0.42, pz - 0.16, px + 0.16, py + 0.66, pz + 0.16, GREY, bev=0.04, fim=BRUSH)
R = 0.82
bacia = [(R * k, 0.10 + 0.30 * k * k) for k in (0.12, 0.35, 0.6, 0.82, 1.0)]
torno('prato', c, d, [(0.0, 0.10)] + bacia + [(R + 0.03, 0.40), (R + 0.02, 0.36), (R * 0.7, 0.18), (0.20, 0.04), (0.18, -0.10), (0.0, -0.10)], WHITE, n=24, liso=50)
u0, w0 = base(d)
for k in range(8):  # nervuras por trás
    a = 2 * math.pi * k / 8
    e = u0 * math.cos(a) + w0 * math.sin(a)
    cano('nervura_prato', [c + e * 0.19 + d * -0.02, c + e * R * 0.7 + d * 0.15, c + e * (R + 0.0) + d * 0.345], 0.025, STEEL, n=4, fim=BRUSH, liso=None, pontas=False)
foco = c + d * 0.86
for k in range(3):
    a = 2 * math.pi * k / 3 + 0.4
    e = u0 * math.cos(a) + w0 * math.sin(a)
    cano('tripe', [c + e * R * 0.80 + d * 0.28, foco + e * 0.06], 0.02, DARK, n=5)
torno('alimentador', foco, d, [(0.0, -0.16), (0.06, -0.16), (0.10, -0.02), (0.10, 0.08), (0.05, 0.12), (0.0, 0.12)], ORANGE, n=12, fim=GLOSS, liso=40)

# ---------- antena (canto nordeste do teto), em treliça ----------
ax, az = 9.45, 2.2
ay = topo(ax, az)
box('antena_base', ax - 0.30, ay - 0.35, az - 0.30, ax + 0.30, ay + 0.14, az + 0.30, DARK, bev=0.05)
AT = 7.95
pes = [Vector((ax + dx * 0.17, ay + 0.1, az + dz * 0.17)) for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
tps = [Vector((ax + dx * 0.07, AT - 0.75, az + dz * 0.07)) for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
for a, b in zip(pes, tps):
    cano('antena_perna', [a, b], 0.025, STEEL, n=5, fim=BRUSH)
m = 4
for i in range(m):
    for j in range(4):
        k = (j + 1) % 4
        cano('antena_x', [pes[j].lerp(tps[j], i / m), pes[k].lerp(tps[k], (i + 1) / m)], 0.016, STEEL, n=4, fim=BRUSH, liso=None, pontas=False)
torno('antena_topo', (ax, AT - 0.78, az), (0, 1, 0), [(0.0, 0.0), (0.13, 0.0), (0.13, 0.08), (0.045, 0.12), (0.035, 0.70), (0.075, 0.71), (0.075, 0.78), (0.0, 0.80)], WHITE, n=10, fim=GLOSS, liso=40)
for y, w in ((AT - 0.50, 0.34), (AT - 0.32, 0.26), (AT - 0.16, 0.18)):
    cano('dipolo', [(ax - w, y, az), (ax + w, y, az)], 0.02, STEEL, n=5, fim=BRUSH)

# ---------- ventilação (ombro sudeste do teto) ----------
vx, vz = 8.05, 6.55
vy = topo(vx, vz + 0.5)
box('vent', vx - 0.72, vy - 0.35, vz - 0.52, vx + 0.72, vy + 0.52, vz + 0.52, GREY, bev=0.07, seg=2)
box('vent_boca', vx - 0.58, vy - 0.02, vz + 0.50, vx + 0.58, vy + 0.40, vz + 0.535, BLACK, bev=0, fim=lib.FOSCO)
for i in range(4):
    y = vy + 0.02 + i * 0.1
    malha('veneziana', [(vx + sx * 0.57, y + dy, vz + dz) for sx in (-1, 1) for dy, dz in ((0.07, 0.53), (0.0, 0.59), (-0.015, 0.575), (0.05, 0.52))],
          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], STEEL)
torno('exaustor', (vx - 0.28, vy + 0.50, vz), (0, 1, 0), [(0.24, 0.0), (0.24, 0.12), (0.31, 0.14), (0.31, 0.20), (0.20, 0.28), (0.0, 0.30)], WHITE, n=16, liso=40)
torno('exaustor', (vx + 0.36, vy + 0.50, vz), (0, 1, 0), [(0.15, 0.0), (0.15, 0.10), (0.20, 0.12), (0.20, 0.17), (0.12, 0.22), (0.0, 0.23)], WHITE, n=12, liso=40)

# ---------- folhas da porta: peças à parte, que o código abre (correm para dentro da câmara) ----------
leaves = []
Z0, Z1 = SUL - 0.62, SUL - 0.38
for (name, x0, x1, s) in (('door_l', DOOR[0], DOOR[0] + 0.5, 1), ('door_r', DOOR[0] + 0.5, DOOR[1], -1)):
    own = []
    box(name, x0 + 0.005, 1.0, Z0, x1 - 0.005, 3.0, Z1, WHITE2, bev=0.025, into=own)
    borda = (x1 - 0.13, x1 - 0.02) if s > 0 else (x0 + 0.02, x0 + 0.13)
    box(name + '_faixa', borda[0], 1.04, Z0 - 0.015, borda[1], 2.96, Z1 + 0.02, ORANGE, bev=0.015, fim=GLOSS, into=own)
    m0, m1 = (x0 + 0.06, x1 - 0.17) if s > 0 else (x0 + 0.17, x1 - 0.06)
    box(name + '_almofada', m0, 1.14, Z1 - 0.02, m1, 1.98, Z1 + 0.025, GREY, bev=0.02, into=own)
    box(name + '_caixilho', m0, 2.10, Z1 - 0.02, m1, 2.80, Z1 + 0.035, DARK, bev=0.02, into=own)
    box(name + '_visor', m0 + 0.05, 2.15, Z1, m1 - 0.05, 2.75, Z1 + 0.045, '#22305a', bev=0, fim=lib.tinta(0.9), into=own)
    leaves.append(lib.join(name, own))

# ---------- pontos que o código usa ----------
for i, (lx, lz) in enumerate(CANTOS + ((SX / 2, 0.5), (SX / 2, SZ - 0.5))):
    lib.empty(f'leg_{i}', G(lx, 0.0, lz))
lib.empty('door_lamp', G(DX, 3.22, SUL + 0.50))
lib.empty('antenna_lamp', G(ax, AT + 0.07, az))
lib.empty('sign', G(*pele(CX01, U01, 0.1)))

body = lib.join('habitat', parts)
glow = lib.join('lit_windows', lit)
lib.bake_ao(body, strength=0.6, distance=1.1)
print('TRIANGULOS', lib.stats([body, glow] + leaves), 'corpo', lib.stats([body]))
lib.export(out)
