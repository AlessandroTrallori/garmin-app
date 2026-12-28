"""Crea static/ologramma/corpo.bin, il corpo dell'ologramma. Serve solo a chi sviluppa: l'app usa il file già pronto.

Uso: python strumenti/ologramma/crea_corpo.py <cartella con base.obj e i .target di MakeHuman>   (richiede numpy)
I file vengono da https://github.com/makehumancommunity/makehuman, cartella makehuman/data (base mesh e targets, licenza CC0 1.0).
La figura è la media tra corpo maschile e femminile; le zone dei muscoli e i solchi sono calcolati qui dalle articolazioni del modello.
"""

import struct
import sys
from pathlib import Path

import numpy as np

FONTE = Path(sys.argv[1])
USCITA = Path(__file__).resolve().parents[2] / "static" / "ologramma" / "corpo.bin"


def obj():
    V, G = [], {}
    g = None
    for r in open(FONTE / "base.obj"):
        p = r.split()
        if not p:
            continue
        if p[0] == "v":
            V.append([float(x) for x in p[1:4]])
        elif p[0] == "g":
            g = p[1]
        elif p[0] == "f":
            G.setdefault(g, []).append([int(x.split("/")[0]) - 1 for x in p[1:]])
    return np.array(V), G


def target(V, nome, q):
    for r in open(FONTE / f"{nome}.target"):
        if r[0] == "#" or not r.strip():
            continue
        i, *d = r.split()
        V[int(i)] += q * np.array([float(x) for x in d])


def corpo(m=0.5, mus=0.55):
    V, G = obj()
    f = 1 - m
    for s, q in (("male", m), ("female", f)):
        target(V, f"caucasian-{s}-young", q)
        target(V, f"universal-{s}-young-averagemuscle-averageweight", q * (1 - mus))
        target(V, f"universal-{s}-young-maxmuscle-averageweight", q * mus)
        target(V, f"{s}-young-averagemuscle-averageweight-idealproportions", q * (1 - mus) * 0.6)
        target(V, f"{s}-young-maxmuscle-averageweight-idealproportions", q * mus * 0.6)
    J = {k[6:]: V[sorted({i for f in v for i in f})].mean(0) for k, v in G.items() if k.startswith("joint-")}
    return V, G["body"], J


def normali(V, T):
    n = np.zeros_like(V)
    a = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    for k in range(3):
        np.add.at(n, T[:, k], a)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


NOMI = [
    "quadricipiti",
    "femorali",
    "glutei",
    "polpacci",
    "tibiali",
    "adduttori",
    "flessori_anca",
    "addominali",
    "obliqui",
    "lombari",
    "dorsali",
    "trapezio",
    "deltoidi",
    "pettorali",
    "bicipiti",
    "tricipiti",
    "avambracci",
]


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def banda(x, a, b, s):
    return ss(a - s, a + s, x) * (1 - ss(b - s, b + s, x))


def suddividi(V, F):
    """Catmull-Clark su soli quadrilateri."""
    F = np.asarray(F)
    n = len(V)
    fp = V[F].mean(1)
    E = np.sort(np.concatenate([F[:, [i, (i + 1) % 4]] for i in range(4)]), 1)
    U, inv, cnt = np.unique(E, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    fi = np.tile(np.arange(len(F)), 4)
    s = np.zeros((len(U), 3))
    np.add.at(s, inv, fp[fi])
    m = V[U].mean(1)
    ep = np.where(cnt[:, None] == 2, (V[U].sum(1) + s) / 4, m)
    q = np.zeros(n)
    fs = np.zeros((n, 3))
    np.add.at(q, F.ravel(), 1)
    np.add.at(fs, F.ravel(), np.repeat(fp, 4, 0))
    es = np.zeros((n, 3))
    en = np.zeros(n)
    np.add.at(es, U.ravel(), np.repeat(m, 2, 0))
    np.add.at(en, U.ravel(), 1)
    k = np.maximum(q, 1)[:, None]
    nv = (fs / k + 2 * es / np.maximum(en, 1)[:, None] + (k - 3) * V) / k
    bordo = np.zeros(n, bool)
    bordo[U[cnt == 1].ravel()] = 1
    nv[bordo] = V[bordo]
    nv[q == 0] = V[q == 0]
    N = np.concatenate([nv, ep, fp])
    e = inv.reshape(4, -1).T + n
    f = np.arange(len(F)) + n + len(U)
    return N, np.concatenate([np.stack([F[:, i], e[:, i], f, e[:, (i + 3) % 4]], 1) for i in range(4)])


def triangoli(F):
    return np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])


def liscia(V, F, peso, giri):
    E = np.concatenate([F[:, [i, (i + 1) % 4]] for i in range(4)])
    E = np.concatenate([E, E[:, ::-1]])
    for _ in range(giri):
        s = np.zeros_like(V)
        c = np.zeros(len(V))
        np.add.at(s, E[:, 0], V[E[:, 1]])
        np.add.at(c, E[:, 0], 1)
        V = V + (s / np.maximum(c, 1)[:, None] - V) * peso[:, None] * 0.6
    return V


def arto(P, a, b):
    """t lungo l'osso, angolo (0 davanti, 90 fuori, 180 dietro, -90 dentro), distanza. Lato x>0."""
    d = b - a
    L = np.linalg.norm(d)
    d = d / L
    q = P - a
    t = q @ d
    r = q - np.outer(t, d)
    f = np.array([0, 0, 1.0])
    f -= d * (f @ d)
    f /= np.linalg.norm(f)
    s = np.cross(d, f)
    s = s if s[0] > 0 else -s
    return t / L, np.degrees(np.arctan2(r @ s, r @ f)), np.linalg.norm(r, axis=1)


def ang(th, c, m, s=14):
    return 1 - ss(m - s, m + s, np.abs((th - c + 180) % 360 - 180))


def pesi(V, N, J):
    P = V.copy()
    P[:, 0] = np.abs(P[:, 0])
    x, y, z = P.T
    nz = N[:, 2]
    g = {k[2:]: v for k, v in J.items() if k.startswith("l-")}
    W = np.zeros((len(V), len(NOMI)))
    I = {n: i for i, n in enumerate(NOMI)}
    tc, ac, rc = arto(P, g["upper-leg"], g["knee"])
    tg, ag, rg = arto(P, g["knee"], g["ankle"])
    tb, ab, rb = arto(P, g["shoulder"], g["elbow"])
    tf, af, rf = arto(P, g["elbow"], g["hand"])
    coscia = (rc < 1.35) * (y < 1.25)
    braccio = ss(1.75, 2.05, x + 0.32 * (5.4 - y)) * (y > 1.5) * (rb < 1.1)
    avam = (rf < 0.8) * (tf > -0.12) * (x > 2.6) * (y > 1)
    tronco = (1 - braccio) * (x < 2.35)
    dav, die = ss(-0.25, 0.25, nz), ss(-0.25, 0.25, -nz)
    # cosce: il quadricipite sale fuori e si stringe verso il ginocchio
    W[:, I["quadricipiti"]] = coscia * banda(tc, 0.1 + 0.09 * np.clip(-ac / 60, -0.4, 1), 0.93, 0.045) * ang(ac, 18, 80 - 20 * ss(0.72, 0.95, tc))
    W[:, I["femorali"]] = coscia * banda(tc, 0.25, 0.96, 0.045) * ang(ac, 182, 60)
    W[:, I["adduttori"]] = coscia * banda(tc, 0.17, 0.62, 0.06) * ang(ac, -82, 34 - 16 * ss(0.3, 0.6, tc))
    W[:, I["glutei"]] = (
        ss(-0.45, 0.1, -nz)
        * (1 - ss(0.93, 1.07, np.sqrt(((x - 0.92) / 1.0) ** 2 + ((y - 0.72 - 0.12 * (x - 0.9)) / 1.0) ** 2)))
        * ss(0.03, 0.14, x)
        * (x < 1.98)
    )
    W[:, I["flessori_anca"]] = dav * banda(y, 0.42 + 0.35 * x, 0.95 + 0.42 * x, 0.12) * ss(0.3, 0.55, x) * (1 - ss(1.45, 1.7, x))
    gam = (rg < 1) * (y < g["knee"][1] + 0.3)
    W[:, I["polpacci"]] = gam * banda(tg, 0.05, 0.62, 0.06) * ang(ag, 180, 84)
    W[:, I["tibiali"]] = gam * banda(tg, 0.1, 0.78, 0.06) * ang(ag, 28, 52)
    # tronco
    W[:, I["pettorali"]] = (
        tronco * dav * banda(y, 3.62 + 0.55 * np.abs(x - 0.95) ** 2.2, 5.42 - 0.16 * x, 0.12) * ss(0.05, 0.16, x) * (1 - ss(1.7, 1.92, x - 0.3 * (y - 4.2)))
    )
    W[:, I["addominali"]] = (
        tronco * dav * banda(y, 0.62 + 0.5 * x, 3.6, 0.12) * ss(0.0, 0.09, x) * (1 - ss(0.6, 0.74, x + 0.22 * (1 - ss(0.6, 1.7, y)) - 0.08 * ss(2.6, 3.4, y)))
    )
    W[:, I["obliqui"]] = tronco * banda(y, 1.3 - 0.35 * (x - 0.8), 3.55 - 0.3 * (x - 0.8), 0.12) * ss(0.76, 0.9, x) * ss(-0.55, -0.2, nz)
    W[:, I["lombari"]] = tronco * die * banda(y, 1.72 + 0.3 * x, 3.1, 0.12) * ss(0.05, 0.14, x) * (1 - ss(0.5, 0.66, x - 0.12 * (3.1 - y)))
    W[:, I["dorsali"]] = (
        tronco
        * ss(-0.05, 0.35, -nz)
        * banda(y, 2.55 - 0.55 * ss(0.4, 0.9, 1.1 - x) * 0 + 0.35 * (1 - ss(0.5, 0.9, x)), 4.75, 0.14)
        * ss(0.16, 0.34, x + 0.35 * ss(3.2, 4.6, 4.6 - y + 3.2) * 0)
        * (1 - ss(1.95, 2.2, x))
    )
    trap = die * banda(y, 3.3 + 1.55 * np.clip(x, 0, 1.6) / 1.25 * 1.0, 6.5, 0.12) * ss(0.04, 0.12, x) * (1 - ss(1.45, 1.7, x))
    alto = banda(y, 5.55, 6.7 - 0.55 * x, 0.1) * ss(0.42, 0.6, x) * (1 - ss(1.35, 1.6, x)) * ss(-0.35, 0, N[:, 1])
    W[:, I["trapezio"]] = np.maximum(trap, alto)
    # braccia
    W[:, I["deltoidi"]] = (
        (rb < 1.05)
        * banda(tb, -0.32, 0.46 - 0.12 * (np.abs((ab - 90 + 180) % 360 - 180) > 60), 0.07)
        * ss(1.42, 1.68, x)
        * (1 - ang(ab, -95, 48, 10))
        * (y > 4)
    )
    W[:, I["bicipiti"]] = (rb < 0.85) * banda(tb, 0.36, 0.95, 0.05) * ang(ab, -8, 66) * (x > 1.95)
    W[:, I["tricipiti"]] = (rb < 0.85) * banda(tb, 0.3, 0.96, 0.05) * ang(ab, 180, 78) * (x > 1.95)
    W[:, I["avambracci"]] = avam * banda(tf, 0.06, 0.78, 0.05)
    # dove due si toccano vince il più alto, con un solco in mezzo
    pr = {"deltoidi": 0.25, "trapezio": 0.15, "glutei": 0.1, "lombari": 0.06}
    A = W + np.array([pr.get(n, 0) for n in NOMI]) * (W > 0.3)
    o = np.argsort(-A, 1)
    i1, i2 = o[:, 0], o[:, 1]
    r = np.arange(len(V))
    w1, w2 = W[r, i1], W[r, i2]
    w = w1 * np.clip(1 - ss(0.35, 1, w2) * 0.55, 0, 1)
    return i1, np.where(w1 < 0.02, 0, w), w1


def rilievo(V, N, J, i, w):
    """Quanto la superficie si alza (muscoli) o si incide (solchi). Solo per l'aspetto."""
    P = V.copy()
    P[:, 0] = np.abs(P[:, 0])
    x, y, z = P.T
    g = {k[2:]: v for k, v in J.items() if k.startswith("l-")}
    I = {n: k for k, n in enumerate(NOMI)}
    riga = lambda v, s: np.exp(-((v / s) ** 2))
    tc, ac, _ = arto(P, g["upper-leg"], g["knee"])
    tg, ag, _ = arto(P, g["knee"], g["ankle"])
    tb, ab, _ = arto(P, g["shoulder"], g["elbow"])
    tf, af, _ = arto(P, g["elbow"], g["hand"])
    r = 0.075 * w
    s = np.zeros(len(V))
    e = lambda n: (i == I[n]) * w
    # capi del quadricipite, bicipite femorale, gemelli
    s += e("quadricipiti") * (riga(ac - 48 + 30 * (tc - 0.5), 9) + riga(ac + 14 - 34 * (tc - 0.5), 9)) * ss(0.18, 0.3, tc) * 0.75
    s += e("femorali") * riga((ac - 182 + 180) % 360 - 180, 8) * 0.7
    s += e("polpacci") * riga((ag - 180 + 180) % 360 - 180, 8) * 0.8
    s += e("polpacci") * riga(tg - 0.42 + 0.05 * np.cos(np.radians(ag * 2)), 0.025) * 0.5
    for q in (1.85, 2.45, 3.02):
        s += e("addominali") * riga(y - q - 0.06 * x, 0.045) * 0.9
    for k in range(5):
        s += e("obliqui") * riga(((y - 0.75 * (x - 0.8) - 1.5) - k * 0.42), 0.05) * 0.45
    s += e("deltoidi") * (riga(ab - 40, 9) + riga(ab - 130, 9)) * ss(-0.1, 0.1, tb) * 0.6
    s += e("tricipiti") * riga((ab - 186 + 180) % 360 - 180, 9) * 0.6
    for a in (0.35, 0.75, 1.15):
        s += e("pettorali") * riga((y - 4.35) - (a - 0.75) * 1.1 * (1.9 - x) / 1.2, 0.05) * 0.3
    for k in range(4):
        s += e("dorsali") * riga((y - 3.0 - k * 0.45) - 0.55 * (x - 0.8), 0.05) * 0.4
    s += e("avambracci") * (riga(af - 60, 9) + riga(af + 50, 9)) * 0.5
    s += e("trapezio") * riga(y - 5.0 - 0.1 * x, 0.05) * 0.4
    return r - 0.045 * s, np.clip(s, 0, 1)


V, F, J = corpo(0.5, 0.75)
F = np.array([f if len(f) == 4 else f + [f[-1]] for f in F])
u = np.unique(F)
m = np.full(len(V), -1)
m[u] = np.arange(len(u))
V = V[u]
F = m[F]
# lisciare i capezzoli, il viso e l'ombelico: serve una figura, non una persona
p = np.zeros(len(V))
ax = np.abs(V[:, 0])
p = np.maximum(p, (V[:, 2] > 0.6) * (1 - ss(0.45, 1.0, np.hypot(ax - 0.9, V[:, 1] - 4.3))))
p = np.maximum(p, (V[:, 2] > 0.2) * (1 - ss(0.1, 0.4, np.hypot(ax, V[:, 1] - 2.3))) * 0.9)
p = np.maximum(p, (V[:, 2] > 0.1) * ss(6.6, 6.9, V[:, 1]) * 0.35)
p = np.maximum(p, (1 - ss(0.35, 0.8, np.hypot(ax, V[:, 1] - 0.25))) * 0.6)
petto = (V[:, 2] > 0.5) * (1 - ss(0.5, 0.75, np.hypot(ax - 0.78, V[:, 1] - 4.32)))
V = liscia(V, F, petto, 900)
V = liscia(V, F, p * (1 - petto), 24)
V, F = suddividi(V, F)
T = triangoli(F)
T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
N = normali(V, T)
i, w, _ = pesi(V, N, J)
d, s = rilievo(V, N, J, i, w)
V0 = V
V = V + N * d[:, None]
N = normali(V, T)
y0, y1 = V[:, 1].min(), V[:, 1].max()
Q = np.round((V - [0, (y0 + y1) / 2, 0]) / (y1 - y0) * 2 * 16000).astype("<i2")
n8 = np.round(N * 127).astype("i1")
# vertici in ordine d'uso: il file si comprime meglio
v = np.zeros(len(V), dtype=[("p", "<i2", 3), ("m", "u1"), ("w", "u1"), ("n", "i1", 3), ("s", "u1")])
v["p"] = Q
v["m"] = np.where(w < 0.02, 255, i)
v["w"] = np.round(w * 255)
v["n"] = n8
v["s"] = np.round(s * 255)
b = struct.pack("<4sIII", b"CORP", len(V), len(T), len(NOMI)) + v.tobytes() + T.astype("<u2").tobytes()
USCITA.write_bytes(b)
print(len(b))
