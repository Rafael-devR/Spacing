# Estufa (docs/design/ESTUFA.md): a estufa pressurizada 7×7 que o jogador constrói peça por peça. Um nó por peça e por qualidade
# (`<peça>_low` = entregue, em obra; `<peça>_high` = finalizada). O código mostra um ou outro e faz o holograma a partir do `_low`
# (spacing-app/src/greenhouse.rs). Espaço local, coordenadas do jogo (lib.G): x e z de 0 a 7 (z = 7 é o sul, onde fica a porta),
# y = 0 é a base da célula do piso, o piso termina em y = 1, as paredes vão de 1 a 4 e a cúpula sobe de 4 a 7. As medidas
# batem com a colisão. Malhas: body_/glass_/lit_ + nome do nó.
#
# Como a parede é pensada: cada parede tem um comprimento `u` e uma profundidade `t` (0 = borda de fora, 1 = lado de dentro).
# Um perfil (t, y) corre ao longo do caminho; nas paredes norte e sul o caminho faz a curva dos cantos (`caminho`).
#   pronta: rodapé escuro, painel branco com ombro, filete de luz, peitoril, vidro com montantes finos, viga de cima e arcos.
#   em obra: perfis de alumínio cru, placas isolantes com película e fita laranja, contraventos e lona.
import math
import os
import random
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import lib  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402

out, _ = lib.args()
lib.reset()

N = 7
MEIO = N / 2
TOPO = 4.0            # topo das paredes, onde a cúpula nasce
RX, RY = 3.24, 2.86   # meia largura e altura do arco (linha de centro)
ARCOS = (0.28, 1.89, 3.5, 5.11, 6.72)
PORTA = 3             # coluna da porta (x de 3 a 4) na parede sul
T0, RC = 0.07, 0.42   # face de fora do painel e raio do canto
TV = 0.23             # profundidade do vidro

# cores
BRANCO = '#e9e6df'
CLARO = '#c9cbcc'
CINZA = '#8d9196'
ESCURO = '#24262b'
GRAFITE = '#3c4046'
LARANJA = '#ff5b1f'
ACO = '#c3c7cb'
VIDRO = '#eaf4f5'
LUZ = '#c9ad8c'       # filete: abaixo do limite do bloom
CULTIVO = '#f6cfa6'   # barras de cultivo: brilham um pouco
ALU = '#b3b7ba'
ALU_ESC = '#7e8388'
PLACA = '#bfc1be'
LONA = '#cfd0ca'

# acabamentos
ESMALTE = lib.tinta(0.35)
SECO = lib.tinta(0.15)
BORRACHA = lib.tinta(0.25)
POLIDO = lib.metal(0.55)
CRU = lib.metal(0.3)
LISO = lib.tinta(0.95)

made = []
pecas = []


# ---------------------------------------------------------------- formas (tudo em coordenadas do jogo)
def solta(verts, faces, color, vary=0.03, seed=1, fim=ESMALTE, pula=None, fn=None):
    """malha solta; junta pontos repetidos, vira as faces para fora e só depois tira as escondidas (`pula`: índices de face)"""
    bm = bmesh.new()
    vs = [bm.verts.new(lib.G(*v)) for v in verts]
    marca = bm.faces.layers.int.new('pula')
    for i, f in enumerate(faces):
        nf = bm.faces.new([vs[k] for k in f])
        nf[marca] = 1 if pula and i in pula else 0
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if pula:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[marca]], context='FACES')
    me = bpy.data.meshes.new('m')
    bm.to_mesh(me)
    bm.free()
    for nome in [a.name for a in me.attributes if a.name == 'pula']:
        me.attributes.remove(me.attributes[nome])
    o = bpy.data.objects.new('m', me)
    bpy.context.scene.collection.objects.link(o)
    return lib.paint(o, color, vary=vary, seed=seed, fim=fim, fn=fn)


def loft(aneis, color, tampas=True, fechado=True, esconde=(), **kw):
    """pele entre anéis de pontos iguais; `esconde`: lados do anel que ficam dentro de outra peça"""
    n, m = len(aneis[0]), len(aneis)
    verts = [p for a in aneis for p in a]
    faces, pula = [], set()
    for i in range(m - 1):
        for k in range(n if fechado else n - 1):
            q = (k + 1) % n
            if k in esconde:
                pula.add(len(faces))
            faces.append((i * n + k, i * n + q, (i + 1) * n + q, (i + 1) * n + k))
    if tampas and fechado:
        faces += [tuple(range(n)), tuple((m - 1) * n + k for k in range(n))]
    return solta(verts, faces, color, pula=pula, **kw)


def secao(w, h, c):
    """retângulo w×h com os cantos cortados em c (oito pontos)"""
    a, b = w / 2, h / 2
    return [(-a + c, -b), (a - c, -b), (a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c)]


def torno(p0, eixo, perfil, color, lados=16, **kw):
    """peça de revolução: `perfil` = [(distância no eixo, raio)]"""
    e = Vector(eixo).normalized()
    a = e.orthogonal().normalized()
    b = e.cross(a)
    p0 = Vector(p0)
    aneis = []
    for d, r in perfil:
        aneis.append([tuple(p0 + e * d + (a * math.cos(k * math.tau / lados) + b * math.sin(k * math.tau / lados)) * r)
                      for k in range(lados)])
    return loft(aneis, color, **kw)


def passos(comp, beira=0.22):
    """onde cortar uma barra comprida: perto das pontas, para a sombra de contato não escurecer a barra toda"""
    return [0, beira, comp - beira, comp] if comp > beira * 3 else [0, comp]


def tubo(a, b, r, color, lados=8, **kw):
    d = Vector(b) - Vector(a)
    return torno(a, d, [(q, r) for q in passos(d.length)], color, lados=lados, **kw)


def caixa(x0, y0, z0, x1, y1, z1, color, ch=0.02, fim=ESMALTE, vary=0.03, seed=1):
    return lib.gbox('c', min(x0, x1), y0, min(z0, z1), max(x0, x1), y1, max(z0, z1), color, vary=vary, bev=ch, seed=seed, fim=fim)


# ---------------------------------------------------------------- paredes: onde fica cada ponto
def ponto(par, u, t, y):
    return {'wallN': (u, y, t), 'wallS': (u, y, N - t), 'wallW': (t, y, u), 'wallE': (N - t, y, u)}[par]


def bloco(par, u0, u1, y0, y1, t0, t1, color, **kw):
    a, b = ponto(par, u0, t0, y0), ponto(par, u1, t1, y1)
    return caixa(a[0], a[1], a[2], b[0], b[1], b[2], color, **kw)


def canto(par, lado, t, k, n=7):
    """ponto da curva do canto, na profundidade t: k = 0 no lado da parede vizinha, k = n nesta parede"""
    cen = T0 + RC
    r = cen - t
    if r <= 0:
        u, w = t, t
    else:
        a = k / n * math.pi / 2
        u, w = cen - r * math.cos(a), cen - r * math.sin(a)
    return (u if lado == 0 else N - u, w)


def caminho(par, de, ate):
    """estações de `de` a `ate` (u). Nas paredes N e S, `de` = -1 e `ate` = 8 dobram o canto até a parede vizinha (z = 1 ou 6).
    Cada estação é uma função t -> (u, profundidade)."""
    est = []
    if de < 0:
        est.append(lambda t: (t, 1.0))
        est += [(lambda t, k=k: canto(par, 0, t, k)) for k in range(8)]
        de = T0 + RC
    if ate > N:
        fim = [(lambda t, k=k: canto(par, 1, t, 7 - k)) for k in range(8)] + [lambda t: (N - t, 1.0)]
        ate = N - T0 - RC
    else:
        fim = []
    n = max(1, math.ceil((ate - de) / 0.8))
    est += [(lambda t, u=de + (ate - de) * i / n: (max(u, t) if u < 1 else min(u, N - t) if u > 6 else u, t)) for i in range(n + 1)]
    return est + fim


def corre(par, de, ate, perfil, color, folga=0.0, **kw):
    """perfil (t, y) ao longo da parede. `folga`: encurta e arredonda as pontas (a junta entre painéis)"""
    est = caminho(par, de, ate)

    def anel(e, d=0.0, enc=0.0):
        r = []
        cy = sum(y for _, y in perfil) / len(perfil)
        for t, y in perfil:
            tt = t + (enc if t < 0.5 else -enc)
            u, w = e(tt)
            r.append((u, w, y + (enc if y < cy else -enc) * 0.6, d))
        return r

    aneis = [anel(e) for e in est]
    if folga:
        # duas estações a mais em cada ponta: o começo recua `folga` e fica um pouco menor
        def anda(e0, e1, dist, enc):
            r = []
            for (t, y), p in zip(perfil, anel(e0, enc=enc)):
                a, b = e0(t), e1(t)
                d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
                r.append((p[0] + (b[0] - a[0]) / d * dist, p[1] + (b[1] - a[1]) / d * dist, p[2], 0))
            return r
        aneis = ([anda(est[0], est[1], folga, 0.018), anda(est[0], est[1], folga + 0.02, 0)] + aneis[1:-1]
                 + [anda(est[-1], est[-2], folga + 0.02, 0), anda(est[-1], est[-2], folga, 0.018)])
    return loft([[ponto(par, p[0], p[1], p[2]) for p in a] for a in aneis], color, **kw)


# ---------------------------------------------------------------- arcos da cúpula
def arco(a, r=0.0, rx=RX, ry=RY):
    """ponto (x, y) do arco no ângulo a, deslocado r para fora"""
    c, s = math.cos(a), math.sin(a)
    nx, ny = c / rx, s / ry
    d = math.hypot(nx, ny)
    return MEIO + c * rx + nx / d * r, TOPO + s * ry + ny / d * r


def costela(z, sec, color, n=24, a0=0.0, a1=math.pi, **kw):
    """arco de seção `sec` [(para fora, em z)]"""
    aneis = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        aneis.append([(*arco(a, r), z + dz) for r, dz in sec])
    return loft(aneis, color, **kw)


# ---------------------------------------------------------------- montagem de cada peça
class Peca:
    def __init__(self, node):
        self.node = node
        self.body, self.glass, self.lit = [], [], []

    def add(self, *os_):
        self.body += os_

    def fecha(self):
        self.root = lib.gempty(self.node, 0, 0, 0)
        self.partes = []
        for tipo in ('body', 'glass', 'lit'):
            if getattr(self, tipo):
                o = lib.join(f'{tipo}_{self.node}', getattr(self, tipo))
                lib.set_origin(o, 0, 0, 0)
                self.partes.append(o)
        pecas.append(self)
        print('PARTE', self.node, lib.stats(self.partes))


# ================================================================ PISO
def piso_pronto():
    p = Peca('floor_high')
    p.add(caixa(0.5, 0.90, 0.5, 6.5, 0.955, 6.5, ESCURO, ch=0, fim=SECO))
    p.add(caixa(2.9, 0.90, 6.4, 4.1, 0.955, 7.0, ESCURO, ch=0, fim=SECO))
    rnd = random.Random(8)

    def placa(x0, z0, x1, z1, cor, fim=ESMALTE):
        c, n = 0.01, 2
        xs = [x0 + 0.012, x0 + 0.012 + c] + [x0 + (x1 - x0) * i / n for i in range(1, n)] + [x1 - 0.012 - c, x1 - 0.012]
        zs = [z0 + 0.012, z0 + 0.012 + c] + [z0 + (z1 - z0) * i / n for i in range(1, n)] + [z1 - 0.012 - c, z1 - 0.012]
        w = len(xs)
        v = [(x, 0.945 if (i in (0, w - 1) or j in (0, w - 1)) else 1.0, z) for j, z in enumerate(zs) for i, x in enumerate(xs)]
        f = [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) for j in range(w - 1) for i in range(w - 1)]
        o = solta(v, f, cor, vary=0.0, fim=fim)
        k = 1 - rnd.random() * 0.05
        for d in o.data.color_attributes['Col'].data:
            r = d.color
            d.color = (r[0] * k, r[1] * k, r[2] * k, r[3])
        p.add(o)

    # placas claras dos lados (onde ficam os canteiros), uma por célula
    for x in (1, 2, 4, 5):
        for z in range(1, 6):
            x0, x1 = (x, x + 1) if x in (1, 5) else ((2, 2.86) if x == 2 else (4.14, 5))
            placa(x0, z, x1, z + 1, CLARO)
    # corredor: placas escuras com faixas antiderrapantes
    for z in range(1, 7):
        x0, x1 = 3.0, 4.0
        placa(x0, z, x1, z + (1 if z < 6 else 0.95), CINZA, fim=lib.tinta(0.2))
        for k in range(4):
            zz = z + 0.2 + k * 0.2
            p.add(caixa(3.2, 0.99, zz - 0.025, 3.8, 1.004, zz + 0.025, GRAFITE, ch=0, fim=SECO))
    # calhas de drenagem com grelha, uma de cada lado do corredor
    for x0, x1 in ((2.86, 3.0), (4.0, 4.14)):
        for a, b in ((x0 + 0.004, x0 + 0.03), (x1 - 0.03, x1 - 0.004)):
            p.add(caixa(a, 0.95, 1.0, b, 1.0, 6.0, ACO, ch=0, fim=POLIDO))
        for k in range(42):
            zz = 1.06 + k * 0.119
            p.add(caixa(x0 + 0.02, 0.97, zz - 0.02, x1 - 0.02, 0.996, zz + 0.02, ACO, ch=0, fim=CRU))
    p.fecha()


def piso_obra():
    p = Peca('floor_low')
    p.add(caixa(0.05, 0.90, 0.05, 6.95, 0.945, 6.95, ALU_ESC, ch=0, fim=SECO))
    rnd = random.Random(3)
    # longarinas e, por cima, placas de alumínio cru soltas, cada uma com um tom; uma falta e deixa ver as longarinas
    for k in range(8):
        x = min(max(k, 0.09), 6.91)
        p.add(caixa(x - 0.05, 0.94, 0.06, x + 0.05, 0.985, 6.94, ALU, ch=0, fim=CRU))
    for i in range(7):
        for j in range(7):
            if (i, j) in ((1, 2), (5, 4)):
                for zz in (j + 0.25, j + 0.5, j + 0.75):
                    p.add(caixa(i + 0.04, 0.95, zz - 0.04, i + 0.96, 0.99, zz + 0.04, ALU, ch=0, fim=CRU))
                continue
            t = 1.0 - (rnd.random() * 0.006 if (i + j) % 2 else 0)
            cor = PLACA if (i * 3 + j) % 4 else ALU
            xs, zs = [i + 0.02, i + 0.035, i + 0.965, i + 0.98], [j + 0.02, j + 0.035, j + 0.965, j + 0.98]
            v = [(x, t if 0 < a < 3 and 0 < b < 3 else 0.95, z) for b, z in enumerate(zs) for a, x in enumerate(xs)]
            p.add(solta(v, [(b * 4 + a, b * 4 + a + 1, b * 4 + a + 5, b * 4 + a + 4) for b in range(3) for a in range(3)], cor,
                        fim=lib.tinta(0.25), vary=0.0))
            for (a, b) in ((0.1, 0.1), (0.9, 0.9)) if (i + j) % 3 == 0 else ():
                p.add(caixa(i + a - 0.025, t - 0.01, j + b - 0.025, i + a + 0.025, t + 0.006, j + b + 0.025, GRAFITE, ch=0, fim=CRU))
    # fita laranja marcando o corredor da porta
    for x in (3.0, 4.0):
        p.add(caixa(x - 0.035, 0.99, 1.0, x + 0.035, 1.005, 6.98, LARANJA, ch=0, fim=SECO, vary=0.0))
    p.fecha()


# ================================================================ PAREDES PRONTAS
RODAPE = [(0.05, 1.0), (0.05, 1.08), (0.09, 1.11), (0.89, 1.11), (0.94, 1.08), (0.94, 1.0)]
MIOLO = [(0.12, 1.05), (0.12, 1.74), (0.20, 1.89), (0.86, 1.89), (0.86, 1.05)]
NICHO = [(0.62, 1.05), (0.62, 1.70), (0.20, 1.82), (0.20, 1.89), (0.86, 1.89), (0.86, 1.05)]
PAINEL = [(0.10, 1.12), (0.07, 1.16), (0.07, 1.56), (0.085, 1.68), (0.12, 1.79), (0.18, 1.862), (0.5, 1.862), (0.5, 1.12)]
DENTRO = [(0.7, 1.13), (0.90, 1.13), (0.92, 1.16), (0.92, 1.84), (0.90, 1.87), (0.7, 1.87)]
PEITORIL = [(0.14, 1.90), (0.135, 1.955), (0.17, 1.985), (0.89, 1.985), (0.93, 1.955), (0.93, 1.90)]
FILETE = [(0.165, 1.866), (0.165, 1.902), (0.3, 1.902), (0.3, 1.866)]
VIGA = [(0.12, 3.82), (0.085, 3.86), (0.085, 3.95), (0.13, 4.0), (0.40, 4.0), (0.45, 3.95), (0.45, 3.86), (0.41, 3.82)]
JUNTA_B = [(0.15, 1.98), (0.15, 2.03), (0.31, 2.03), (0.31, 1.98)]
JUNTA_C = [(0.15, 3.78), (0.15, 3.83), (0.31, 3.83), (0.31, 3.78)]


def montante(p, par, u, y0=1.98, y1=3.84):
    """nervura branca com a borracha do vidro atrás"""
    a = [[ponto(par, u + du, 0.2 + dt, y) for du, dt in secao(0.12, 0.2, 0.035)] for y in (y0, y0 + 0.2, y1 - 0.2, y1)]
    p.add(loft(a, BRANCO, tampas=False))
    p.add(bloco(par, u - 0.095, u + 0.095, y0, y1, TV - 0.03, TV + 0.03, ESCURO, ch=0, fim=BORRACHA))


def vidraca(p, par, de, ate):
    e = caminho(par, de, ate)
    a = [[ponto(par, *f(TV), y) for y in (2.02, 3.79)] for f in (e[0], e[-1])]
    p.glass.append(loft(a, VIDRO, fechado=False, vary=0, fim=LISO))


def grelha(p, par, u0, u1, y0, y1, n=5):
    """saída de ar: moldura cinza, fundo escuro e aletas inclinadas"""
    p.add(bloco(par, u0, u1, y0, y1, 0.035, 0.12, CLARO, ch=0.02))
    p.add(bloco(par, u0 + 0.05, u1 - 0.05, y0 + 0.05, y1 - 0.05, 0.026, 0.1, ESCURO, ch=0, fim=SECO))
    h = (y1 - y0 - 0.1) / n
    for i in range(n):
        y = y0 + 0.05 + i * h
        perfil = [(0.028, y + h * 0.15), (0.006, y + h * 0.15), (0.006, y + h * 0.4), (0.028, y + h * 0.8)]
        p.add(loft([[ponto(par, u, t, yy) for t, yy in perfil] for u in (u0 + 0.06, u1 - 0.06)], CINZA, fim=lib.tinta(0.3)))


def escotilha(p, par, u0, u1, y0, y1):
    """tampa de manutenção com dois trincos e puxador"""
    p.add(bloco(par, u0 - 0.03, u1 + 0.03, y0 - 0.03, y1 + 0.03, 0.055, 0.1, GRAFITE, ch=0, fim=SECO))
    p.add(bloco(par, u0, u1, y0, y1, 0.03, 0.09, BRANCO, ch=0.022))
    for y in (y0 + 0.1, y1 - 0.1):
        p.add(bloco(par, u0 + 0.05, u0 + 0.12, y - 0.035, y + 0.035, 0.01, 0.04, LARANJA, ch=0.008))
    a, b, m = u1 - 0.11, u1 - 0.11, (y0 + y1) / 2
    p.add(tubo(ponto(par, a, 0.015, m - 0.1), ponto(par, b, 0.015, m + 0.1), 0.015, GRAFITE, lados=6))


def ventilador(p, par, u, y, r=0.27):
    n = [a - b for a, b in zip(ponto(par, u, 0, y), ponto(par, u, 1, y))]
    base = ponto(par, u, 0.13, y)
    p.add(torno(base, n, [(0, r), (0.09, r), (0.115, r - 0.03), (0.115, r - 0.055), (0.03, r - 0.07)], CLARO, lados=24, tampas=False))
    p.add(torno(base, n, [(0, r - 0.04), (0.062, r - 0.06)], ESCURO, lados=24, fim=SECO))
    p.add(torno(base, n, [(0.05, 0.075), (0.1, 0.07), (0.115, 0.045)], CLARO, lados=12))
    for k in range(6):
        a0 = k * math.tau / 6
        vs = []
        for rr, da, dt in ((0.06, 0, 0.058), (r - 0.07, 0.1, 0.045), (r - 0.07, 0.62, 0.02), (0.06, 0.7, 0.03)):
            vs.append(ponto(par, u + math.cos(a0 + da) * rr, dt - 0.005 + 0.01, y + math.sin(a0 + da) * rr))
        p.add(solta(vs, [(0, 1, 2, 3)], CINZA))


def reservatorio(p, par, u0, u1):
    """tanque de água deitado no nicho, com cintas, canos e registro"""
    t, y, r = 0.32, 1.43, 0.27
    e = [b - a for a, b in zip(ponto(par, 0, t, y), ponto(par, 1, t, y))]
    comp = u1 - u0
    dom = [(0, 0.06), (0.012, 0.13), (0.05, 0.2), (0.11, 0.25), (0.18, r)]
    perfil = dom + [(comp / 2, r)] + [(comp - d, q) for d, q in reversed(dom)]
    p.add(torno(ponto(par, u0, t, y), e, perfil, BRANCO, lados=24, fim=lib.tinta(0.5)))
    for f in (0.24, 0.76):
        c = u0 + comp * f
        p.add(torno(ponto(par, c - 0.045, t, y), e, [(0, r - 0.02), (0, r + 0.014), (0.09, r + 0.014), (0.09, r - 0.02)], GRAFITE,
                    lados=24, tampas=False, fim=CRU))
        p.add(bloco(par, c - 0.07, c + 0.07, 1.1, 1.24, 0.14, 0.6, GRAFITE, ch=0.015, fim=SECO))
    m = u0 + comp / 2
    p.add(torno(ponto(par, m - 0.05, t, y), e, [(0, r - 0.02), (0, r + 0.008), (0.1, r + 0.008), (0.1, r - 0.02)], LARANJA,
                lados=24, tampas=False))
    # cano de saída com registro
    q = u1 + 0.13
    p.add(tubo(ponto(par, u1 - 0.02, t, y), ponto(par, q + 0.03, t, y), 0.035, ACO, fim=POLIDO))
    p.add(tubo(ponto(par, q, t, 1.1), ponto(par, q, t, 1.8), 0.035, ACO, fim=POLIDO))
    p.add(torno(ponto(par, q, t - 0.06, y), [a - b for a, b in zip(ponto(par, 0, 0, 0), ponto(par, 0, 1, 0))],
                [(0, 0.02), (0.08, 0.02), (0.08, 0.075), (0.105, 0.075), (0.105, 0.03)], LARANJA, lados=12))


def parede_pronta(par):
    p = Peca(f'{par}_high')
    ns = par in ('wallN', 'wallS')
    if par == 'wallS':
        trechos = [(-1, 1, 'canto'), (1, 2.76, 'painel'), (4.24, 6, 'painel'), (6, 8, 'canto')]
        lados = [(-1, 2.76), (4.24, 8)]
        postes = [1.89, 5.11]
        vidros = [(0.52, 1.89), (1.89, 2.76), (4.24, 5.11), (5.11, 6.48)]
    elif par == 'wallN':
        trechos = [(-1, 1, 'canto'), (1, 3.5, 'painel'), (3.5, 6, 'painel'), (6, 8, 'canto')]
        lados = [(-1, 8)]
        postes = [1.89, 3.5, 5.11]
        vidros = [(0.52, 1.89), (1.89, 3.5), (3.5, 5.11), (5.11, 6.48)]
    else:
        trechos = [(1, 3.5, 'painel'), (3.5, 6, 'nicho' if par == 'wallE' else 'painel')]
        lados = [(1, 6)]
        postes = [1.89, 3.5, 5.11]
        vidros = [(1, 1.89), (1.89, 3.5), (3.5, 5.11), (5.11, 6)]
    for a, b, tipo in trechos:
        p.add(corre(par, a, b, NICHO if tipo == 'nicho' else MIOLO, GRAFITE if tipo == 'nicho' else ESCURO, fim=SECO, tampas=False))
        p.add(corre(par, a, b, DENTRO, BRANCO, folga=0.014, esconde=(5,)))
        if tipo != 'nicho':
            p.add(corre(par, a, b, PAINEL, BRANCO, folga=0.014, esconde=(6,), fim=ESMALTE))
    for a, b in lados:
        p.add(corre(par, a, b, RODAPE, ESCURO, fim=SECO, tampas=False, esconde=(5,)))
        p.add(corre(par, a, b, PEITORIL, CLARO, tampas=False, fim=ESMALTE))
        p.lit.append(corre(par, a, b, FILETE, LUZ, tampas=False, vary=0, esconde=(1, 2, 3)))
        p.add(corre(par, a, b, JUNTA_B, ESCURO, fim=BORRACHA, tampas=False, esconde=(3,)))
        p.add(corre(par, a, b, JUNTA_C, ESCURO, fim=BORRACHA, tampas=False, esconde=(1,)))
    p.add(corre(par, -1 if ns else 1, 8 if ns else 6, VIGA, BRANCO, tampas=False))
    for a, b in vidros:
        vidraca(p, par, a, b)
    for u in postes:
        montante(p, par, u)
    # cano de irrigação deitado no peitoril, por dentro, com um bico em cada vão
    for a, b in ([(1, 2.72), (4.28, 6)] if par == 'wallS' else [(0.72, 6.28)] if ns else [(0.72, 6.28)]):
        y, t = 2.05, 0.72
        p.add(tubo(ponto(par, a, t, y), ponto(par, b, t, y), 0.032, ACO, fim=POLIDO, tampas=True))
        n = max(2, round((b - a) / 1.3))
        for i in range(n):
            u = a + (b - a) * (i + 0.5) / n
            p.add(bloco(par, u - 0.05, u + 0.05, 1.98, 2.1, t - 0.05, t + 0.05, GRAFITE, ch=0.014, fim=SECO))
    if ns:
        # o vidro que falta depois da curva do canto, até encostar no da parede vizinha
        for f in (lambda t: t, lambda t: N - t):
            a = [[ponto(par, f(TV), w, y) for y in (2.02, 3.79)] for w in (0.52, 1.0)]
            p.glass.append(loft(a, VIDRO, fechado=False, vary=0, fim=LISO))
        # colunas arredondadas dos cantos
        for lado in (0, 1):
            est = [lambda t: (t, 0.56)] + [(lambda t, k=k: canto(par, 0, t, k)) for k in range(8)] + [lambda t: (0.56, t)]
            if lado:
                est = [(lambda t, f=f: (N - f(t)[0], f(t)[1])) for f in est]
            t0, t1, y0, y1, c = 0.10, 0.33, 1.98, 3.84, 0.03

            def corte(f, k):
                """seção da coluna na estação f, com a espessura encolhida em k"""
                return [ponto(par, *f(t), y) for t, y in ((t0 + k, y0), (t0 + k, 2.6), (t0 + k, 3.2), (t0 + k, y1), (t1 - k, y1), (t1 - k, y0))]

            def recuo(f, du, dw):
                return lambda t: (f(t)[0] + du, f(t)[1] + dw)

            # as beiradas têm chanfro: a ponta encolhida e, logo depois, a seção inteira
            fora = 1 if lado else -1
            aneis = ([corte(est[0], c), corte(recuo(est[0], 0, -c), 0)] + [corte(f, 0) for f in est[1:-1]]
                     + [corte(recuo(est[-1], fora * c, 0), 0), corte(est[-1], c)])
            p.add(loft(aneis, BRANCO, esconde=(3, 5)))
    # equipamentos por fora, um conjunto diferente em cada lado
    if par == 'wallE':
        reservatorio(p, par, 3.68, 5.6)
        grelha(p, par, 1.35, 2.2, 1.24, 1.62)
        escotilha(p, par, 2.5, 3.15, 1.24, 1.62)
    elif par == 'wallW':
        ventilador(p, par, 1.75, 1.42, r=0.24)
        ventilador(p, par, 2.45, 1.42, r=0.24)
        escotilha(p, par, 4.2, 5.1, 1.24, 1.62)
    elif par == 'wallN':
        grelha(p, par, 4.3, 5.4, 1.24, 1.62)
        escotilha(p, par, 1.6, 2.4, 1.24, 1.62)
    else:
        grelha(p, par, 1.35, 2.25, 1.24, 1.62)
        escotilha(p, par, 5.0, 5.65, 1.24, 1.62)
        portal(p)
    p.fecha()


def portal(p):
    """porta de câmara de ar: anel branco arredondado, borracha, filete laranja, marquise com lâmpada, soleira e teclado"""
    par = 'wallS'
    f = 0.1   # raio do canto de dentro
    guia = [((3.0, 1.0), (-1, 0)), ((3.0, 1.9), (-1, 0))]
    guia += [((3.0 + f, 3.0 - f), (-math.cos(a), math.sin(a))) for a in [k * math.pi / 12 for k in range(7)]]
    guia += [((4.0 - f, 3.0 - f), (math.sin(a), math.cos(a))) for a in [k * math.pi / 12 for k in range(7)]]
    guia += [((4.0, 1.9), (1, 0)), ((4.0, 1.0), (1, 0))]

    def anel(sec, cor, **kw):
        r = []
        for i, ((x, y), (nx, ny)) in enumerate(guia):
            k = f if 2 <= i <= 15 else 0
            r.append([ponto(par, x + nx * (w + k), t, y + ny * (w + k)) for w, t in sec])
        p.add(loft(r, cor, tampas=False, **kw))

    anel([(0.0, 0.10), (0.05, 0.02), (0.23, 0.02), (0.28, 0.07), (0.28, 0.93), (0.23, 0.97), (0.05, 0.97), (0.0, 0.90)], BRANCO)
    anel([(-0.018, 0.22), (-0.018, 0.34), (0.03, 0.34), (0.03, 0.22)], ESCURO, fim=BORRACHA, esconde=(2,))
    anel([(-0.018, 0.60), (-0.018, 0.72), (0.03, 0.72), (0.03, 0.60)], ESCURO, fim=BORRACHA, esconde=(2,))
    anel([(0.10, 0.008), (0.135, 0.008), (0.135, 0.05), (0.10, 0.05)], LARANJA, esconde=(2,))
    # painel entre a porta e a viga, com a marquise e a lâmpada
    p.add(bloco(par, 2.72, 4.28, 3.2, 3.84, 0.15, 0.36, BRANCO, ch=0.03))
    perfil = [(0.2, 3.42), (0.02, 3.44), (0.0, 3.47), (0.02, 3.51), (0.2, 3.60)]
    p.add(loft([[ponto(par, u, t, y) for t, y in perfil] for u in (3.05, 3.95)], GRAFITE, fim=lib.tinta(0.35)))
    p.lit.append(bloco(par, 3.2, 3.8, 3.40, 3.432, 0.05, 0.13, CULTIVO, ch=0, vary=0))
    # soleira de metal
    p.add(bloco(par, 2.98, 4.02, 0.99, 1.012, 0.04, 0.95, ACO, ch=0, fim=CRU))
    for k in range(5):
        p.add(bloco(par, 3.08, 3.92, 1.0, 1.022, 0.14 + k * 0.16, 0.19 + k * 0.16, GRAFITE, ch=0, fim=SECO))
    # teclado
    p.add(bloco(par, 4.42, 4.72, 1.24, 1.66, 0.03, 0.1, GRAFITE, ch=0.02))
    p.lit.append(bloco(par, 4.47, 4.67, 1.48, 1.6, 0.022, 0.05, LUZ, ch=0, vary=0))
    for i in range(3):
        p.add(bloco(par, 4.47 + i * 0.075, 4.52 + i * 0.075, 1.32, 1.4, 0.015, 0.05, LARANJA if i == 2 else CLARO, ch=0))


# ================================================================ PAREDES EM OBRA
def perfil_u(p, par, u, y0, y1, t=0.23, w=0.13, d=0.18, cor=ALU):
    """montante de alumínio cru em U (a boca para dentro)"""
    e = 0.028
    a, b = w / 2, d / 2
    s = [(-a, -b), (a, -b), (a, b), (a - e, b), (a - e, -b + e), (-a + e, -b + e), (-a + e, b), (-a, b)]
    p.add(loft([[ponto(par, u + du, t + dt, y) for du, dt in s] for y in (y0, 2.35, 3.55, y1)], cor, fim=CRU, vary=0.0))


def parafuso(p, par, u, y, t, r=0.03):
    n = [a - b for a, b in zip(ponto(par, 0, 0, 0), ponto(par, 0, 1, 0))]
    p.add(torno(ponto(par, u, t + 0.02, y), n, [(0, r), (0.04, r * 0.9)], GRAFITE, lados=5, fim=CRU))


def chapa(par, u0, u1, y0, y1, t, color, fora=True, **kw):
    """chapa da placa isolante, com cortes perto das beiradas"""
    s = -1 if fora else 1
    us = [u0, u0 + 0.014, u0 + 0.16, u1 - 0.16, u1 - 0.014, u1]
    ys = [y0, y0 + 0.014, y0 + 0.16, y1 - 0.16, y1 - 0.014, y1]
    v = [ponto(par, u, t - s * (0.03 if i in (0, 5) or j in (0, 5) else 0), y) for j, y in enumerate(ys) for i, u in enumerate(us)]
    f = [(j * 6 + i, j * 6 + i + 1, j * 6 + i + 7, j * 6 + i + 6) for j in range(5) for i in range(5)]
    o = solta(v, f, color, **kw)
    vira(o, ponto(par, (u0 + u1) / 2, t - s, (y0 + y1) / 2))
    return o


def pano(par, u0, u1, y0, y1, t, seed, cor=LONA):
    """filme de proteção esticado no vão, com dobras"""
    rnd = random.Random(seed)
    f1, f2 = rnd.uniform(0, 6), rnd.uniform(0, 6)
    nu, ny = 13, 5
    aneis = []
    for j in range(ny + 1):
        v = j / ny
        l = []
        for i in range(nu + 1):
            q = i / nu
            sol = math.sin(math.pi * q) * (0.35 + 0.65 * math.sin(math.pi * v))
            d = 0.05 * sol + 0.022 * math.sin(q * 15 + f1 + v * 2.2) * math.sin(math.pi * q) + 0.012 * math.sin(q * 27 + f2 - v * 4)
            l.append(ponto(par, u0 + (u1 - u0) * q, t + d, y0 + (y1 - y0) * v - 0.05 * math.sin(math.pi * q) * v))
        aneis.append(l)
    return loft(aneis, cor, fechado=False, fim=lib.tinta(0.3), vary=0.02)


def parede_obra(par):
    p = Peca(f'{par}_low')
    seed = {'wallN': 3, 'wallS': 5, 'wallW': 7, 'wallE': 11}[par]
    rnd = random.Random(seed)
    ns = par in ('wallN', 'wallS')
    u0, u1 = (0.1, 6.9) if ns else (1.0, 6.0)
    lados = [(u0, 3.0), (4.0, u1)] if par == 'wallS' else [(u0, u1)]
    vaos = {'wallS': [(0.1, 1.55), (1.55, 3.0), (4.0, 5.45), (5.45, 6.9)],
            'wallN': [(0.1, 1.89), (1.89, 3.5), (3.5, 5.11), (5.11, 6.9)]}.get(par, [(1.0, 1.89), (1.89, 3.5), (3.5, 5.11), (5.11, 6.0)])
    for a, b in lados:
        p.add(bloco(par, a, b, 1.0, 1.09, 0.1, 0.88, ALU_ESC, ch=0, fim=CRU))          # guia de baixo
        p.add(bloco(par, a + 0.02, b - 0.02, 1.93, 2.02, 0.12, 0.84, ALU, ch=0.015, fim=CRU))   # travessa do peitoril
    p.add(bloco(par, u0, u1, 3.86, 4.0, 0.12, 0.42, ALU, ch=0, fim=CRU))               # guia de cima
    if ns:   # volta do canto: fecha até a parede vizinha
        for f in (lambda q: q, lambda q: N - q):
            for d0, d1, w0, y0, y1, cor in ((0.1, 0.88, 0.88, 1.0, 1.09, ALU_ESC), (0.12, 0.84, 0.84, 1.93, 2.02, ALU),
                                            (0.12, 0.42, 0.42, 3.86, 4.0, ALU), (0.17, 0.80, 0.78, 1.09, 1.93, PLACA)):
                p.add(bloco(par, f(d0), f(d1), y0, y1, w0, 1.0, cor, ch=0, fim=CRU if cor != PLACA else lib.tinta(0.25)))
    # placas isolantes: miolo claro entre duas chapas, juntas com fita, algumas ainda com a película laranja
    for i, (a, b) in enumerate(vaos):
        a_, b_ = max(a, 0.14 if ns else a) + 0.03, min(b, 6.86 if ns else b) - 0.03
        dt = rnd.uniform(0, 0.015)
        p.add(bloco(par, a_, b_, 1.09, 1.93, 0.17 + dt, 0.78, '#d8d3c4', ch=0, fim=lib.FOSCO))
        p.add(chapa(par, a_ + 0.015, b_ - 0.015, 1.105, 1.915, 0.135 + dt, PLACA, fim=lib.tinta(0.25), vary=0))
        p.add(chapa(par, a_ + 0.015, b_ - 0.015, 1.105, 1.915, 0.82, PLACA, fora=False, fim=lib.tinta(0.25), vary=0))
        tt = 0.118 + dt
        if (i + seed) % 2 == 0:   # película laranja, já meio descolada na ponta
            c, d = a_ + 0.05, b_ - 0.05
            m = c + (d - c) * 0.62
            q = [(c, 1.14), (d - 0.1, 1.14), (m + 0.12, 1.5), (m, 1.88), (c, 1.88)]
            f0 = [ponto(par, u, tt, y) for u, y in q]
            f1 = [ponto(par, u, tt + 0.02, y) for u, y in q]
            p.add(loft([f0, f1], LARANJA, fim=lib.tinta(0.45), vary=0))
            bico = [(d - 0.1, 1.14, tt), (m + 0.12, 1.5, tt), (m, 1.88, tt), (m + 0.02, 1.80, 0.03), (m + 0.17, 1.47, 0.02), (d - 0.05, 1.18, 0.06)]
            vs = [ponto(par, u, t, y) for u, y, t in bico]
            p.add(solta(vs, [(0, 1, 4, 5), (1, 2, 3, 4)], '#e8875f', fim=lib.tinta(0.3)))
        else:                     # só fita na diagonal, segurando a placa
            for c in (a_ + 0.18, b_ - 0.3):
                q = [(c, 1.105), (c + 0.09, 1.105), (c + 0.15, 1.915), (c + 0.06, 1.915)]
                p.add(loft([[ponto(par, u, tk, y) for u, y in q] for tk in (tt, tt + 0.02)], LARANJA, fim=SECO, vary=0))
        for u in (a_ + 0.09, b_ - 0.09):
            for y in (1.18, 1.84):
                parafuso(p, par, u, y, 0.12 + dt)
    # montantes, com chapa de reforço em cima e embaixo
    pontos = sorted({round(u, 3) for v in vaos for u in v})
    for u in pontos:
        borda = ns and u in (0.1, 6.9)
        if borda:
            c = 0.21 if u < 1 else 6.79
            p.add(loft([[ponto(par, c + du, 0.22 + dd, y) for du, dd in secao(0.18, 0.18, 0.02)] for y in (1.05, 2.3, 3.55, 3.9)], ALU,
                       fim=CRU, vary=0, tampas=False))
            uu = c
        else:
            uu = u - 0.075 if u in (3.0, 6.0) else u + 0.075 if u in (4.0, 1.0) else u
            perfil_u(p, par, uu, 1.05, 3.88)
        for y in (2.14, 3.72):
            p.add(bloco(par, uu - (0.075 if u in (1.0, 4.0) else 0.12), uu + (0.075 if u in (3.0, 6.0) else 0.12), y - 0.11, y + 0.11,
                        0.105, 0.135, ALU_ESC, ch=0, fim=CRU))
            parafuso(p, par, uu, y, 0.1, r=0.034)
    # vãos de cima: uns com filme de proteção, outros abertos com contravento em X
    for i, (a, b) in enumerate(vaos):
        cheio = (i + seed // 2) % 2 == 0
        c, d = a + 0.09, b - 0.09
        if cheio:
            p.add(pano(par, c - 0.05, d + 0.05, 2.0, 3.9, 0.2, seed + i))
            for y in (2.05, 3.80):
                p.add(bloco(par, c, d, y - 0.03, y + 0.03, 0.155, 0.2, LARANJA, ch=0, fim=SECO, vary=0))
        else:
            for (y0, y1, t) in ((2.08, 3.8, 0.22), (3.8, 2.08, 0.26)):
                p.add(tubo(ponto(par, c, t, y0), ponto(par, d, t, y1), 0.026, ALU_ESC, lados=5, tampas=False, fim=CRU))
            m, y = (c + d) / 2, 2.94
            p.add(bloco(par, m - 0.07, m + 0.07, y - 0.07, y + 0.07, 0.17, 0.3, LARANJA, ch=0, vary=0))
    if par == 'wallS':   # verga da porta: viga dupla e fita
        p.add(bloco(par, 2.86, 4.14, 3.0, 3.14, 0.12, 0.42, ALU, ch=0.018, fim=CRU))
        p.add(bloco(par, 3.0, 4.0, 3.16, 3.84, 0.2, 0.26, PLACA, ch=0.012, fim=lib.tinta(0.25)))
        p.add(bloco(par, 3.0, 4.0, 3.03, 3.10, 0.105, 0.15, LARANJA, ch=0, fim=SECO, vary=0))
        for u in (3.12, 3.88):
            for y in (3.26, 3.74):
                parafuso(p, par, u, y, 0.19)
    p.fecha()


# ================================================================ ESTRUTURA DA CÚPULA
def estrutura_pronta():
    p = Peca('frame_high')
    for i, z in enumerate(ARCOS):
        ponta = i in (0, 4)
        s = secao(0.17, 0.17 if ponta else 0.12, 0.04)
        p.add(costela(z, s, BRANCO, n=28, tampas=False))
        # borracha do vidro por baixo do arco
        p.add(costela(z, [(-0.055, -0.095), (0.0, -0.095), (0.0, 0.095), (-0.055, 0.095)] if not ponta else
                      [(-0.125, -0.045), (-0.05, -0.045), (-0.05, 0.045), (-0.125, 0.045)], ESCURO, n=28, tampas=False, fim=BORRACHA, esconde=(1,)))
        for x in (MEIO - RX, MEIO + RX):   # sapatas
            p.add(caixa(x - 0.115, 3.98, z - 0.13, x + 0.115, 4.07, z + 0.13, CINZA, ch=0.02, fim=CRU))
            p.add(caixa(x - 0.1, 4.05, z - 0.1, x + 0.1, 4.2, z + 0.1, BRANCO, ch=0.03))
    # terças: tubos finos ao longo da cúpula; a cumeeira é mais grossa
    for g in (33, 62, 118, 147):
        x, y = arco(math.radians(g), -0.005)
        for a, b in zip(ARCOS, ARCOS[1:]):
            p.add(tubo((x, y, a), (x, y, b), 0.034, BRANCO, tampas=False))
    x, y = arco(math.pi / 2)
    s = secao(0.2, 0.13, 0.04)
    p.add(loft([[(x + a, y + b, z) for a, b in s] for z in (0.2, 0.6, 1.5, 1.89, 2.3, 3.1, 3.5, 3.9, 4.7, 5.11, 5.5, 6.4, 6.8)], BRANCO))
    for z in ARCOS[1:-1]:
        p.add(caixa(x - 0.15, y - 0.09, z - 0.12, x + 0.15, y + 0.105, z + 0.12, CLARO, ch=0.035))
    # barras de cultivo penduradas na cumeeira, uma por vão
    for a, b in zip(ARCOS, ARCOS[1:]):
        for dx in (-0.55, 0.55):
            cx, cy = MEIO + dx, 6.42
            s = [(-0.1, 0.0), (-0.1, 0.035), (-0.05, 0.075), (0.05, 0.075), (0.1, 0.035), (0.1, 0.0)]
            p.add(loft([[(cx + u, cy + v, z) for u, v in s] for z in (a + 0.2, b - 0.2)], BRANCO))
            p.lit.append(caixa(cx - 0.06, cy - 0.014, a + 0.26, cx + 0.06, cy + 0.01, b - 0.26, CULTIVO, ch=0, vary=0))
            for z in (a + 0.4, b - 0.4):
                p.add(tubo((cx, cy + 0.06, z), (MEIO + dx * 0.12, 6.82, z), 0.016, GRAFITE, lados=5, tampas=False))
    # oitões: meia-lua na base e montantes em raio até o arco
    for z, f in ((0.28, -1), (6.72, 1)):
        for r0, r1, dz, cor in ((0.0, 0.52, 0.06, BRANCO), (0.50, 0.58, 0.085, CLARO)):
            aneis = []
            for k in range(17):
                a = math.pi * k / 16
                c, s = math.cos(a), math.sin(a)
                aneis.append([(MEIO + c * r, TOPO - 0.01 + s * r, z + d) for r, d in
                              ((r0, -dz), (r1 - 0.02, -dz), (r1, -dz + 0.02), (r1, dz - 0.02), (r1 - 0.02, dz), (r0, dz))])
            p.add(loft(aneis, cor, tampas=False, esconde=() if r0 else (5,)))
        # tomada de ar na meia-lua: três frestas e um ponto laranja
        for k in range(3):
            w = (0.34, 0.29, 0.2)[k]
            yy = 4.12 + k * 0.1
            p.add(caixa(MEIO - w, yy, z + f * 0.05, MEIO + w, yy + 0.045, z + f * 0.072, GRAFITE, ch=0, fim=SECO))
        for g in (30, 60, 90, 120, 150):
            a = math.radians(g)
            c, s = math.cos(a), math.sin(a)
            # onde o raio encontra a elipse
            q = 1 / math.sqrt((c / RX) ** 2 + (s / RY) ** 2)
            sc = secao(0.08, 0.11, 0.025)
            p.add(loft([[(MEIO + c * r - s * u, TOPO + s * r + c * u, z + d) for u, d in sc] for r in (0.55, 0.75, q - 0.25, q - 0.05)], BRANCO, tampas=False))
        # meio-aro no meio do raio, amarra os montantes
        aneis = []
        for k in range(21):
            a = math.pi * k / 20
            c, s = math.cos(a), math.sin(a)
            q = 1 / math.sqrt((c / RX) ** 2 + (s / RY) ** 2) * 0.62
            aneis.append([(MEIO + c * (q + u), TOPO + s * (q + u), z + d) for u, d in ((-0.025, -0.03), (0.025, -0.03), (0.025, 0.03), (-0.025, 0.03))])
        p.add(loft(aneis, BRANCO, tampas=False))
    p.fecha()


def estrutura_obra():
    p = Peca('frame_low')
    for i, z in enumerate(ARCOS):
        b = 0.065
        p.add(costela(z, [(-b, -b), (b, -b), (b, b), (-b, b)], ALU, n=16, tampas=False, fim=CRU, vary=0.0))
        for g in (45, 90, 135):   # emendas parafusadas
            a = math.radians(g)
            d = 0.055
            p.add(costela(z, [(-0.085, -0.085), (0.085, -0.085), (0.085, 0.085), (-0.085, 0.085)], ALU_ESC, n=1, a0=a - d, a1=a + d, fim=CRU))
            x, y = arco(a, 0.08)
            x2, y2 = arco(a, 0.115)
            p.add(torno((x, y, z), (x2 - x, y2 - y, 0), [(0, 0.03), (0.035, 0.027)], GRAFITE, lados=5, fim=CRU))
        for x in (MEIO - RX, MEIO + RX):
            p.add(caixa(x - 0.14, 3.99, z - 0.16, x + 0.14, 4.05, z + 0.16, ALU_ESC, ch=0, fim=CRU))
            p.add(caixa(x - 0.095, 4.04, z - 0.1, x + 0.095, 4.26, z + 0.1, ALU, ch=0, fim=CRU))
            for dz in (-0.125, 0.125):
                p.add(torno((x, 4.04, z + dz), (0, 1, 0), [(0, 0.03), (0.045, 0.027)], GRAFITE, lados=5, fim=CRU))
    # terças provisórias
    for g, r in ((90, 0.05), (52, 0.032), (128, 0.032)):
        x, y = arco(math.radians(g), 0.075 if g != 90 else 0.02)
        p.add(tubo((x, y, 0.12), (x, y, 6.88), r, ALU, lados=8, fim=CRU))
    # cintas laranja com catraca: cruzam o vão das pontas por cima da lona, de uma sapata à outra
    for z0, z1 in ((0.28, 1.89), (6.72, 5.11)):
        def cinta(f):
            return math.radians(5 + 170 * f), z0 + (z1 - z0) * f
        aneis = []
        for k in range(25):
            a, z = cinta(k / 24)
            aneis.append([(*arco(a, r), z + dz) for r, dz in ((0.07, -0.045), (0.095, -0.045), (0.095, 0.045), (0.07, 0.045))])
        p.add(loft(aneis, LARANJA, fim=SECO, vary=0))
        a, z = cinta(0.1)
        s = [(0.075, -0.075), (0.075, 0.075), (0.15, 0.06), (0.15, -0.06)]
        p.add(loft([[(*arco(a + d, r), z + dz) for r, dz in s] for d in (-0.035, 0.035)], GRAFITE, fim=CRU))
    p.fecha()


# ================================================================ VIDRO E LONA
def vidro_pronto():
    p = Peca('glass_high')
    rx, ry = RX - 0.03, RY - 0.03
    n = 32
    aneis = [[(MEIO + math.cos(math.pi * i / n) * rx, TOPO + math.sin(math.pi * i / n) * ry, z) for i in range(n + 1)] for z in ARCOS]
    p.glass.append(loft(aneis, VIDRO, fechado=False, vary=0, fim=LISO))
    for z in (0.28, 6.72):
        aneis = [[(MEIO + math.cos(a) * k, TOPO + math.sin(a) * k, z), (MEIO + math.cos(a) * rx, TOPO + math.sin(a) * ry, z)]
                 for k, a in ((0.55, math.pi * i / n) for i in range(n + 1))]
        p.glass.append(loft(aneis, VIDRO, fechado=False, vary=0, fim=LISO))
    p.fecha()


def lona_obra():
    p = Peca('glass_low')
    nz, na = 24, 32
    z0, z1 = 0.2, 6.8
    aneis = []
    for j in range(nz + 1):
        z = z0 + (z1 - z0) * j / nz
        perto = min(abs(z - a) for a in ARCOS)
        vao = min(1.0, perto / 0.8)
        l = []
        for i in range(na + 1):
            a = math.pi * i / na
            g = a / math.pi
            meio = math.sin(a) ** 0.5 if 0 < i < na else 0
            # barriga entre os arcos, dobras que descem da cumeeira e uma prega perto da barra
            r = -0.035 - 0.16 * math.sin(vao * math.pi / 2) * (0.45 + 0.55 * meio)
            lado = abs(g - 0.5) * 2
            r -= (0.022 + 0.035 * lado) * vao * math.sin(z * 9.0 + 1.3 * math.sin(a * 3) + a)
            r -= 0.012 * vao * math.sin(a * 22 + z * 3.1)
            x, y = arco(a, r)
            if i in (0, na):
                y -= 0.02
            l.append((x, y, z))
        aneis.append(l)
    o = loft(aneis, LONA, fechado=False, fim=lib.tinta(0.3), vary=0.015)
    vira(o, (MEIO, 4.5, MEIO))
    p.add(o)
    # oitões: pano que desce do arco até a viga, com dobras na vertical
    for z, f, fase in ((0.24, -1, 0.0), (6.76, 1, 2.0)):
        nx, ny = 38, 5
        cols = []
        for i in range(nx + 1):
            c = -math.cos(math.pi * i / nx)
            alt = RY * math.sqrt(max(0.0, 1 - c * c)) * 0.985
            col = []
            for j in range(ny + 1):
                v = j / ny
                x = MEIO + c * (RX - 0.04)
                solto = math.sin(math.pi * min(1, v * 1.02)) ** 0.7 if 0 < j < ny else 0
                d = 0.05 * (1 - v) * math.sin(x * 7.5 + fase + 0.7 * math.sin(v * 3)) + 0.025 * solto * math.sin(x * 13 + v * 3)
                borda = min(1.0, alt / 0.8)
                col.append((x, TOPO - 0.01 + alt * v, z + f * (d - 0.03) * borda))
            cols.append(col)
        o = loft(cols, LONA, fechado=False, fim=lib.tinta(0.3), vary=0.015)
        vira(o, (MEIO, 5.0, MEIO))
        p.add(o)
    p.fecha()


def vira(o, centro):
    """pele aberta: vira as faces para longe do centro (a oclusão é assada do lado de fora)"""
    c = Vector(lib.G(*centro))
    bm = bmesh.new()
    bm.from_mesh(o.data)
    soma = sum((f.calc_center_median() - c).dot(f.normal) * f.calc_area() for f in bm.faces)
    if soma < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.to_mesh(o.data)
    bm.free()


# ================================================================ junta tudo
piso_obra()
piso_pronto()
for par_ in ('wallN', 'wallS', 'wallW', 'wallE'):
    parede_obra(par_)
    parede_pronta(par_)
estrutura_obra()
estrutura_pronta()
lona_obra()
vidro_pronto()

# a sombra de contato é assada com a estufa inteira montada (só as peças da mesma qualidade) e o terreno em volta
chao = [caixa(-9, 0.95, -9, 16, 1.0, 0, CINZA, ch=0), caixa(-9, 0.95, 7, 16, 1.0, 16, CINZA, ch=0),
        caixa(-9, 0.95, 0, 0, 1.0, 7, CINZA, ch=0), caixa(7, 0.95, 0, 16, 1.0, 7, CINZA, ch=0)]
for q in ('_low', '_high'):
    for pc in pecas:
        for o in pc.partes:
            o.hide_render = not (pc.node.endswith(q) and o.name.startswith('body_'))
    for pc in pecas:
        for o in pc.partes:
            if pc.node.endswith(q) and o.name.startswith('body_'):
                lib.bake_ao(o, strength=0.6 if q == '_high' else 0.65, distance=0.7, samples=32, ground=False)
for o in chao:
    bpy.data.objects.remove(o)
for pc in pecas:
    for o in pc.partes:
        o.hide_render = False
        lib.smooth(o, 50)
        lib.parent(o, pc.root)
        made.append(o)

for q in ('_low', '_high'):
    print('PARTE total', q, lib.stats([o for o in made if o.name.endswith(q)]))
print('TRIANGULOS', lib.stats(made))
lib.export(out)
