"""Stiffness model of a v5 build, read from its recipe (<stage>.json) at any pose.

The structural loop from the tool tip to the workpiece on the table:

  tool tip - spindle body - clamp grip - spindle plate (plate grid) - Z blocks - Z rails and lands
  - saddle (plate grid) - X blocks - X rails and lands - bridge front wall - bridge - columns
  - base (taken as rigid) - Y beams - Y beam top walls - Y rails and lands - Y blocks - bearers
  - slats or deck - workpiece

and along each axis the drive: nut and housing - screw shaft - FK12 fixed bearing - MBA12 bracket
- the wall or plate it bolts to.

Positions come from the recipe's bodies; materials, catalogue stiffnesses and the joint
assumptions are in PARAMS and VARIANTS below. See README.md for what is and is not modelled.
"""
import json
import sys
from functools import lru_cache
from math import pi
from pathlib import Path

import numpy as np

from fe import Model, rect, tube

HERE = Path(__file__).resolve().parent
V5 = HERE.parent
sys.path[:0] = [str(V5), str(V5.parents[1])]
from verify_starter import number          # noqa: E402
from rounded_rhs import properties as rhs_properties   # noqa: E402

NU = 0.3
STEEL = dict(E=200000.0, G=77000.0, rho=7.85e-9)
ALU = dict(E=69000.0, G=26000.0, rho=2.70e-9)          # 6060-T5 / 6061 flat bar
BIG, BIGR = 1e7, 1e10                                   # N/mm, N mm/rad: "rigid" spring terms

# Structural grout in the frame tubes (change 38): Class A cementitious grout, uncracked.
GROUT = dict(E=30000.0, G=12500.0, rho=2.25e-9)
# The stand (stand/build_stand.py): two layers of 17 mm formply on 90 x 45 joists that span about
# 1.1 m in Y. Each joist under a tie is taken as a 1 N/um spring; the column feet likewise.
# Cutting forces are equal and opposite on tool and work, so these springs only steady the model
# and carry its weight: they barely touch the stiffness at the tool.
JOISTS = (-540.0, -355.5, -213.0, 0.0, 213.0, 355.5)
STAND = dict(vertical=1000.0, horizontal=500.0)
BASE_JOINT = (1e9, 1e12)    # bolted frame joints: stiff springs, N/mm and N mm/rad

# HGR20 rail (steel), from its mass (2.21 kg/m) and a 20 x 17.5 envelope less the ball grooves.
RAIL = dict(A=281.0, I_height=7150.0, I_width=9330.0, J=13500.0)

# Nominal values and the soft / stiff ends of each range. Stiffnesses in N/mm (1 N/um = 1000).
PARAMS = {
    # HGH20CA block, radial = reverse radial = lateral (four-row 45 degree design). HIWIN HG20C
    # catalogue: 232 N/um at Z0 light preload, 460 at ZA; x 0.8 for mounting (THK's guidance).
    "block": (100e3, 185e3, 368e3),
    "block_moment_arm": (12.0, 12.0, 12.0),     # pitch/yaw: k * arm^2 (contact length ~42 mm)
    "block_roll_arm": (9.0, 9.0, 9.0),          # roll: k * arm^2 (HG20CA M_R / C0 = 9.7 mm)
    # SFU1605 single nut, not preloaded, mounted.
    "nut": (60e3, 120e3, 200e3),
    # DSG16H housing and its pickup, bolted aluminium.
    "housing": (80e3, 150e3, 300e3),
    # FK12 fixed support, 7001 pair back to back (THK BK12: 88 N/um).
    "fk": (45e3, 75e3, 90e3),
    # Clamp grip on the spindle body: normal contact stiffness per unit area, N/mm per mm^2.
    "clamp_kn": (100.0, 300.0, 1000.0),
    # Birch plywood (starter saddle, spindle plate, bearers, deck): bending E, in-plane G for
    # twisting, transverse (rolling) shear G for Timoshenko shear.
    "ply_E": (7000.0, 9000.0, 11000.0),
    "ply_G": (500.0, 600.0, 700.0),
    "ply_Gs": (150.0, 250.0, 400.0),
    # Multiplier on the wall stiffness from the ring model (it ignores the wall's own spreading
    # along the tube, and the corner radii).
    "wall": (0.7, 1.0, 1.3),
}
VARIANTS = {"soft": 0, "nominal": 1, "stiff": 2}
WORK = 100.0                # workpiece (or vice) footprint on the table, mm square
MOTOR_KG = 1.6              # NEMA 23 closed-loop stepper, 138 mm body

# The owner's table options of 9 December 2026, in this model only (not yet in the recipes).
# Table coordinates at TableY 0, heights in machine Z.
BED = dict(x=(-220.0, 220.0), y=(-223.0, 227.0),        # 440 x 450, from half a 450 x 900 sheet
           pad_top=246.0, riser=16.0,                    # a 16 mm steel riser on each Y block pad
           bottom=6.0, core=16.0, top=5.0,               # 6 mm skins, the top one faced by 1 mm
           webs=((-175.0, -125.0), (-95.0, -45.0), (45.0, 95.0), (125.0, 175.0)),  # 50 x 16 bar along Y
           relief=(45.0, 80.0))                          # no bottom skin at |X| < 45 behind table Y 80
LAMINATE = dict(t=11.0,     # two 6 mm sheets bonded and screwed, faced by 1 mm, on 16 mm steel bars:
                along={"laminate2": (-150.0, 150.0),                  # 44 wide along Y over each rail's blocks,
                       "laminate4": (-150.0, -75.0, 75.0, 150.0)})    # and two more as ribs; else 50 wide across
# The owner's steel bars joining the two blocks on each X and Y rail, as the Z bars do (9 Dec 2026):
# 44 x 16, bonded and screwed, in place of the block pads; X: 158 long on the saddle; Y: the length of
# the bed (or slats) less 5 mm at each end.
BLOCK_BAR = dict(t=16.0, w=44.0, x_len=158.0, end=5.0)
XPLATE = dict(t=6.0, x=(-570.0, 330.0))   # one 150 x 900 x 6 steel plate on the bridge front wall under both
                                           # X rails, centred on them (the head's 6 mm move forward not modelled)
YSHEET = dict(t=6.0, y=(-424.0, 476.0))                  # one 450 x 900 sheet over the three Y tubes

SCREW_ROOT = 12.9           # SFU1605 root diameter, mm
LINK_Y = (-135.0, 352.0)    # spine to Y beam bolts (packed_frame.LINK_Y)
SCREW_E = 206000.0


def param(name, variant):
    return PARAMS[name][VARIANTS[variant]]


# ----------------------------------------------------------------------------- geometry
@lru_cache(maxsize=None)
def boxes(stage):
    """Bounding box of every body's added material at the neutral pose: name -> (lo, hi)."""
    cmds = json.loads((V5/f"{stage}.json").read_bytes())["commands"]
    out = {}
    for c in cmds:
        q = c["params"]
        if not c["command"].startswith("solid.") or q.get("operation") not in ("new", "join"):
            continue
        n = q.get("body_name") or (q.get("targets") or [None])[0]
        if not n:
            continue
        if "corner" in q:
            lo = [number(v, (0, 0, 0)) for v in q["corner"]]
            hi = [lo[k] + number(q[key], (0, 0, 0)) for k, key in enumerate(("length", "width", "height"))]
        else:
            b = [number(v, (0, 0, 0)) for v in q["base"]]
            h = number(q["height"], (0, 0, 0)); r = q["diameter"]/2
            i = "XYZ".index(q["axis"])
            lo = [b[k] - r for k in range(3)]; hi = [b[k] + r for k in range(3)]
            lo[i] = b[i]; hi[i] = b[i] + h
        if n in out:
            a, z = out[n]
            out[n] = ([min(a[k], lo[k]) for k in range(3)], [max(z[k], hi[k]) for k in range(3)])
        else:
            out[n] = (lo, hi)
    return out


def centre(b):
    lo, hi = b
    return [(lo[k] + hi[k])/2 for k in range(3)]


def stations(lo, hi, keys, step):
    """Sorted positions from lo to hi including every key inside (keys closer than 1 mm merge),
    at most `step` apart."""
    lo, hi = round(lo, 3), round(hi, 3)
    pts = sorted({lo, hi} | {round(k, 3) for k in keys if lo - 1e-6 <= k <= hi + 1e-6})
    merged = []
    for p in pts:
        if merged and p - merged[-1] < 1.0:
            if p == hi:
                merged[-1] = hi
            continue
        merged.append(p)
    out = [merged[0]]
    for p in merged[1:]:
        base, gap = out[-1], p - out[-1]
        n = max(1, int(np.ceil(gap/step - 1e-9)))
        out += [round(base + gap*k/n, 3) for k in range(1, n)] + [p]
    return out

def tributary(xs, lo, hi):
    """Tributary length of each station between lo and hi."""
    out = []
    for i, x in enumerate(xs):
        a = lo if i == 0 else (xs[i - 1] + x)/2
        b = hi if i == len(xs) - 1 else (x + xs[i + 1])/2
        out.append(b - a)
    return out


def rhs_section(dy, dz, t, grout=False):
    """Rounded 150 x 100 RHS as a beam: dy along the element's local y, dz along local z.
    grout: filled, as a steel-equivalent (transformed) section; returns (section, material)."""
    a, i_y_depth, j = rhs_properties(dz, dy, t)
    _, i_z_depth, _ = rhs_properties(dy, dz, t)
    sec = dict(A=a, Iz=i_y_depth, Iy=i_z_depth, J=j, Asy=2*dy*t, Asz=2*dz*t)
    mat = dict(STEEL)
    if grout:
        n, ng = GROUT["E"]/STEEL["E"], GROUT["G"]/STEEL["G"]
        cy, cz = dy - 2*t, dz - 2*t
        core = rect(cy, cz)
        ag = cy*cz - (4 - pi)*(2.5*t - t)**2
        sec = dict(A=a + n*ag, Iz=sec["Iz"] + n*core["Iz"], Iy=sec["Iy"] + n*core["Iy"], J=j + ng*core["J"],
                   Asy=sec["Asy"] + n*5/6*ag, Asz=sec["Asz"] + n*5/6*ag)
        mat["rho"] = (STEEL["rho"]*a + GROUT["rho"]*ag)/sec["A"]
    return sec, mat


# ----------------------------------------------------------------------------- tube walls
@lru_cache(maxsize=None)
def wall_ring(width, height, t, pos, foot, core=False, t_top=None):
    """Local stiffness of one wall of a rectangular tube, per mm of tube length.

    2D ring of the tube's centreline (width x height, wall t). The loaded wall has length
    `width`; the two walls meeting it carry the load in their own plane (they are held in that
    direction at the corners) and restrain the corners in rotation through the ring.
    pos: load centre from one corner along the loaded wall; foot: width of the load patch.
    Returns (k_compression, k_tension, k_mean, k_roll) in N/mm per mm and N mm/rad per mm.
    Compression is shared by the patch edges (a stiff land or bracket base bears at its edges);
    tension acts at the centre (the screw line).
    t_top: bending thickness of the loaded wall if not t (a sheet screwed on top of it).
    """
    Ep = dict(E=STEEL["E"]/(1 - NU**2), G=STEEL["G"])
    m = Model()
    W, H = width, height
    s_loads = sorted({min(max(pos - foot/2, 0.0), W), pos, min(max(pos + foot/2, 0.0), W)})
    top = stations(0.0, W, s_loads, 2.5)
    side = stations(0.0, H, [], 2.5)
    top_n = [m.node((s, 0, H)) for s in top]
    bot_n = [m.node((s, 0, 0)) for s in top]
    left = [top_n[0]] + [m.node((0, 0, z)) for z in reversed(side[1:-1])] + [bot_n[0]]
    right = [top_n[-1]] + [m.node((W, 0, z)) for z in reversed(side[1:-1])] + [bot_n[-1]]
    sec = rect(t, 1.0)
    sec_top = rect(t_top or t, 1.0)
    for chain, up in ((top_n, (0, 0, 1)), (bot_n, (0, 0, 1)), (left, (1, 0, 0)), (right, (1, 0, 0))):
        for a, b in zip(chain, chain[1:]):
            m.beam(a, b, sec_top if chain is top_n else sec, Ep, "wall", up=up, rho=0.0)
    for n in range(len(m.xyz)):
        m.fix(n, (1, 3, 5))
    for n in (top_n[0], top_n[-1], bot_n[0], bot_n[-1]):
        m.fix(n, (2,))
    m.fix(bot_n[0], (0,))
    if core:        # grout fills the tube: each strip of the loaded wall bears on it
        for k, (a, b) in enumerate(zip(top_n, bot_n)):
            if 0 < k < len(top) - 1:
                ds = (top[k + 1] - top[k - 1])/2
                m.axial(a, b, GROUT["E"]*ds/(H - t), "core")
    m.build()
    class Where(dict):
        def __missing__(self, s):
            return top_n[int(np.argmin([abs(x - s) for x in top]))]
    where = Where()
    edge = [round(min(max(pos - foot/2, 0.0), W), 3), round(min(max(pos + foot/2, 0.0), W), 3)]
    # compression: half the load at each patch edge (a load on a corner goes straight in)
    f = m.load_vector([(where[e], [0, 0, -0.5, 0, 0, 0]) for e in edge])
    u = m.expand(m.solve(f))
    dc = -np.mean([u[where[e], 2] for e in edge])
    f = m.load_vector([(where[round(pos, 3)], [0, 0, 1.0, 0, 0, 0])])
    u = m.expand(m.solve(f))
    dt = u[where[round(pos, 3)], 2]
    span = edge[1] - edge[0] or 1.0
    f = m.load_vector([(where[edge[0]], [0, 0, 1.0, 0, 0, 0]), (where[edge[1]], [0, 0, -1.0, 0, 0, 0])])
    u = m.expand(m.solve(f))
    theta = (u[where[edge[0]], 2] - u[where[edge[1]], 2])/span
    kc = 1/dc if dc > 1e-12 else BIG
    kt = 1/dt
    if core:        # the grout bears in compression only; a screw pulling the wall gets no help
        kt = wall_ring(width, height, t, pos, foot, False, t_top)[1]
    return kc, kt, 2/(1/kc + 1/kt), span/theta if theta > 1e-15 else BIGR


def strip(W, t, pos, k_edge):
    """Deflection of a unit-width wall strip under a unit load at pos, edges pinned with
    rotational springs k_edge (N mm/rad per mm)."""
    Ep = dict(E=STEEL["E"]/(1 - NU**2), G=STEEL["G"])
    m = Model()
    xs = stations(0.0, W, [pos], 2.5)
    n = [m.node((x, 0, 0)) for x in xs]
    for a, b in zip(n, n[1:]):
        m.beam(a, b, rect(t, 1.0), Ep, "strip", up=(0, 0, 1), rho=0.0)
    for k in range(len(n)):
        m.fix(k, (0, 1, 3, 5))
    for e in (n[0], n[-1]):
        m.fix(e, (2,))
        g = m.node(m.xyz[e]); m.fix(g)
        m.spring(e, g, [0, 0, 0, 0, k_edge, 0], "edge")
    m.build()
    p = n[int(np.argmin([abs(x - pos) for x in xs]))]
    u = m.expand(m.solve(m.load_vector([(p, [0, 0, 1.0, 0, 0, 0])])))
    return u[p, 2]


@lru_cache(maxsize=None)
def wall_patch(width, height, t, pos, foot_across, foot_along, core=False, t_top=None):
    """A bracket base clamped to one wall of a rectangular tube (rigid footprint, preloaded, so it
    acts both ways). Returns (k_normal N/mm, k_tilt_along N mm/rad, k_tilt_across N mm/rad):
    k_tilt_along resists a couple whose forces are spaced along the tube (screw thrust offset
    from the wall); k_tilt_across one whose forces are spaced across the wall.

    The wall is a plate grid between the two adjacent walls, which hold it in the load direction.
    Their rotational restraint is set so that a strip of the grid matches the ring model
    (wall_ring) for a line load at the same position.
    """
    W = width
    target = 1/wall_ring(width, height, t, pos, foot_across, t_top=t_top)[1]
    tw = t_top or t
    lo, hi = 1e1, 1e9
    for _ in range(60):
        mid = (lo*hi)**.5
        if strip(W, tw, pos, mid) > target:
            lo = mid
        else:
            hi = mid
    k_edge = (lo*hi)**.5
    Ep = dict(E=STEEL["E"]/(1 - NU**2), G=STEEL["G"])
    m = Model()
    a0 = foot_along/2
    along = sorted(set([round(v, 3) for v in
                        list(np.linspace(-a0, a0, max(3, int(np.ceil(foot_along/8)) + 1))) +
                        list(a0 + np.array([10, 22, 36, 55, 80, 115, 160, 220, 300, 400])) +
                        list(-a0 - np.array([10, 22, 36, 55, 80, 115, 160, 220, 300, 400]))]))
    s_keys = [pos - foot_across/2, pos, pos + foot_across/2]
    across = stations(0.0, W, s_keys, 8.0)
    bw = tributary(across, 0.0, W)
    bl = tributary(along, along[0], along[-1])
    nodes = {(a, s): m.node((a, s, 0.0)) for a in along for s in across}
    for i, s in enumerate(across):
        sec = rect(tw, bw[i])
        for a, b in zip(along, along[1:]):
            m.beam(nodes[(a, s)], nodes[(b, s)], sec, Ep, "wall", up=(0, 0, 1), rho=0.0, J=bw[i]*tw**3/6/(1 - NU))
    for j, a in enumerate(along):
        sec = rect(tw, bl[j])
        for s, s2 in zip(across, across[1:]):
            m.beam(nodes[(a, s)], nodes[(a, s2)], sec, Ep, "wall", up=(0, 0, 1), rho=0.0, J=bl[j]*tw**3/6/(1 - NU))
        for s in (across[0], across[-1]):
            e = nodes[(a, s)]
            m.fix(e, (0, 1, 2, 5))
            g = m.node(m.xyz[e]); m.fix(g)
            m.spring(e, g, [0, 0, 0, k_edge*bl[j], 0, 0], "edge")
    for s in across:
        for a in (along[0], along[-1]):
            m.fix(nodes[(a, s)], (0, 1, 2))
    if core:        # grout behind the wall: half its bearing stiffness, for the side that lifts
        for i, s in enumerate(across):
            for j, a in enumerate(along):
                g = m.node((a, s, 0.0)); m.fix(g)
                m.spring(nodes[(a, s)], g, [0, 0, 0.5*GROUT["E"]*bw[i]*bl[j]/(height - t), 0, 0, 0], "core")
    c = m.node((0.0, pos, 0.0))
    for (a, s), n in nodes.items():
        if abs(a) <= a0 + 1e-6 and abs(s - pos) <= foot_across/2 + 1e-6:
            m.rigid(c, n)
    m.build()
    out = []
    for vec, d in (([0, 0, 1.0, 0, 0, 0], 2), ([0, 0, 0, 0, 1.0, 0], 4), ([0, 0, 0, 1.0, 0, 0], 3)):
        u = m.expand(m.solve(m.load_vector([(c, vec)])))
        out.append(1/u[c, d])
    return tuple(out)


# ----------------------------------------------------------------------------- the build
class Build:
    """Geometry of one stage at the neutral pose, read from its recipe."""

    def __init__(self, stage, wall_t=5.0, grout=(), bed=None, ysheet=False, blockbars=False, xplate=False):
        """bed: None (as drawn), "sandwich", "laminate", "laminate2" or "laminate4"; ysheet: a 6 mm
        steel sheet over the three Y tubes under the Y rails and screw supports; blockbars: a steel bar
        joining the blocks on each X and Y rail; xplate: a 6 mm steel plate on the bridge front wall
        under the X rails (the owner's options, BED, LAMINATE, YSHEET, BLOCK_BAR, XPLATE)."""
        if blockbars and bed in ("sandwich", "laminate"):
            raise ValueError(("block bars are modelled with the slats or the laminate on bars along Y", bed))
        self.stage = stage
        self.bed = bed
        self.blockbars = blockbars
        self.xplate = xplate
        self.ysheet = ysheet
        self.t = wall_t
        self.grout = frozenset(grout)
        self.land_mat = STEEL if stage.startswith("steel") else ALU
        b = boxes(stage)
        self.b = b
        self.metal = stage != "starter"
        self.thin = stage.endswith("12")
        self.spaced = stage.startswith("spaced")
        g = {}
        g["bridge"] = b["Bridge"]
        g["columns"] = [b["Column L"], b["Column R"]]
        g["ybeams"] = [b["Y beam L"], b["Y beam R"]]
        g["spine"] = b["Screw spine"] if "Screw spine" in b else (( -75, -424, 100), (75, 550, 200))
        g["ties"] = [centre(b[f"Base tie {i}"])[1] for i in range(1, 5)]
        g["xrails"] = [b["X rail -1"], b["X rail 1"]]
        g["xlands"] = [b.get("X land -1"), b.get("X land 1")]
        g["yrails"] = [b["Y rail -1"], b["Y rail 1"]]
        g["ylands"] = [b.get("Y land -1"), b.get("Y land 1")]
        g["zrails"] = [b["Z rail -1"], b["Z rail 1"]]
        g["zlands"] = [b.get("Z land -1"), b.get("Z land 1")]
        g["xblocks"] = [b[k] for k in b if k.startswith("X block ") and k.count(" ") == 3 and "spacer" not in k and " bar " not in k]
        g["yblocks"] = [b[k] for k in b if k.startswith("Y block ") and k.count(" ") == 3 and "spacer" not in k and " bar " not in k]
        g["zblocks"] = [b[k] for k in b if k.startswith("Z block ") and k.count(" ") == 3 and "spacer" not in k and " bar " not in k]
        if len(g["xblocks"]) != 4 or len(g["yblocks"]) != 4 or len(g["zblocks"]) != 4:
            raise ValueError(("blocks", stage, len(g["xblocks"]), len(g["yblocks"]), len(g["zblocks"])))
        saddle = [k for k in b if k in ("Metal X saddle", "Ply X saddle")]
        g["saddle"] = b[saddle[0]]
        if "Spindle plate front lamination" in b:
            lo = b["Spindle plate front lamination"][0]; hi = b["Spindle plate rear lamination"][1]
            g["plate"] = (lo, hi); g["laminations"] = 2
        else:
            g["plate"] = b["Spindle plate"] if "Spindle plate" in b else b["Ply spindle plate"]
            g["laminations"] = 1
        g["clamp"] = b["Metal spindle clamp"]
        # change 39: one steel bar per Z rail between the Z blocks and the spindle plate
        g["zbars"] = [b[k] for k in ("Z block bar -55", "Z block bar 55") if k in b]
        g["spindle"] = b["Water cooled spindle"]
        g["tip"] = b["Gauge tool"][0][2]
        g["nose"] = b["ER20 nose envelope"]
        for a in "XYZ":
            g[f"{a}nut"] = centre(b[f"{a} ballnut barrel"])
            g[f"{a}fk"] = centre(b[f"{a} FK12 precision journal"])
            g[f"{a}mba"] = b[f"{a} SYK MBA12-C"]
            g[f"{a}motor"] = b[f"{a} motor envelope"]
        # nut housing pickup screw rows: bushes in the 24 mm builds, tapped screws in the 12 mm ones
        g["zpickup"] = sorted({round(centre(v)[2], 3) for k, v in b.items()
                               if k.startswith(("Z pickup plate bush", "Z DSG pickup M5"))})
        g["xpickup"] = sorted({round(centre(v)[2], 3) for k, v in b.items()
                               if k.startswith(("X pickup plate bush", "X DSG pickup M5"))})
        if len(g["zpickup"]) != 2 or len(g["xpickup"]) != 2:
            raise ValueError(("pickup rows", stage, g["zpickup"], g["xpickup"]))
        g["zmba_feet"] = sorted({round(centre(v)[2], 3) for k, v in b.items() if k.startswith("Z MBA foot") and k.endswith("screw")})
        if self.metal:
            g["bearers"] = [b[k] for k in ("Metal bearer -100", "Metal bearer 100 L", "Metal bearer 100 R")]
            g["slats"] = [b[k] for k in ("Left fixture slat", "Centre fixture slat", "Right fixture slat")]
            g["deck"] = None
        else:
            g["bearers"] = [b[k] for k in ("Y ply bearer -100", "Y ply bearer 100 L", "Y ply bearer 100 R")]
            g["slats"] = None
            g["deck"] = b["Stage3TablePlywoodDeck"]
        self.g = g
        self.materials()

    def materials(self):
        self.plate_mat = "alu" if self.metal else "ply"

    # ---- convenient derived values
    def rail_x(self, which):
        return sorted(abs(centre(r)[0]) for r in self.g[which])[0]


# ----------------------------------------------------------------------------- model assembly
class Assembly:
    """One finite-element model of a build at a pose and parameter variant."""

    def __init__(self, build, pose=(0.0, 0.0, 0.0), variant="nominal", bonded=True, stand=1.0, zbar="screws"):
        """stand: multiplier on the stand's joist springs (1e4: a rigid bench, for the modes of
        the machine's own structure)."""
        self.stand = stand
        self.zbar = zbar        # Z bars: "composite" (joined all along), "screws" (at the screw rows), "slip"
        self.B = build
        self.hx, self.ty, self.lz = pose
        self.v = variant
        self.bonded = bonded
        self.m = Model()
        self.big = (BIG, BIGR)
        self.ply = dict(E=param("ply_E", variant), G=param("ply_G", variant), Gs=param("ply_Gs", variant), rho=0.68e-9, nu=0.05)
        self.parts = {}
        self.frame()
        self.head()
        self.table()
        self.drives()

    # ---------------------------------------------------------------- frame and X rails
    def joint(self, a, b, point, group="Base joints"):
        """A bolted frame joint between two members' nodes, at the faces where they meet."""
        m = self.m
        pa = m.node(point, "joint"); m.rigid(a, pa)
        pb = m.node(point, "joint"); m.rigid(b, pb)
        k, kr = BASE_JOINT
        m.spring(pa, pb, [k, k, k, kr, kr, kr], group)

    def frame(self):
        B, m, g, t = self.B, self.m, self.B.g, self.B.t
        gr = B.grout
        (bx0, by0, bz0), (bx1, by1, bz1) = g["bridge"]
        self.bridge_y, self.bridge_z = (by0 + by1)/2, (bz0 + bz1)/2
        self.bridge_face = by0
        xr = g["xrails"]
        rail_lo, rail_hi = xr[0][0][0], xr[0][1][0]
        bx = sorted({round(abs(centre(k)[0]), 3) for k in g["xblocks"]})[0]
        self.xblock_x = bx
        mba = g["Xmba"]
        keys = [rail_lo, rail_hi, mba[0][0], (mba[0][0] + mba[1][0])/2, mba[1][0], g["Xfk"][0],
                self.hx - bx, self.hx + bx, self.hx]
        for c in g["columns"]:
            keys += [c[0][0], centre(c)[0], c[1][0]]
        if B.xplate:
            keys += list(XPLATE["x"])
        xs = stations(bx0, bx1, keys, 30.0)
        self.xs = xs
        sec, mat = rhs_section(by1 - by0, bz1 - bz0, t, "Bridge" in gr)
        bridge = {x: m.node((x, self.bridge_y, self.bridge_z), "bridge") for x in xs}
        for a, b in zip(xs, xs[1:]):
            m.beam(bridge[a], bridge[b], sec, mat, "Bridge", up=(0, 1, 0))
        self.bridge = bridge
        # ---- base: the three long tubes along Y, the four ties along X, on the stand's joists
        ty = self.ty
        yr = g["yrails"]
        yb_rows = sorted({round(centre(k)[1], 3) for k in g["yblocks"]})
        ymba = g["Ymba"]
        col_y = centre(g["columns"][0])[1]
        ykeys = [yr[0][0][1], yr[0][1][1]] + [y + ty for y in yb_rows] + g["ties"] + list(LINK_Y) + [col_y] \
            + [ymba[0][1], (ymba[0][1] + ymba[1][1])/2, ymba[1][1]]
        self.ymembers = {}
        for name, (lo, hi) in (("Y beam L", g["ybeams"][0]), ("Screw spine", g["spine"]), ("Y beam R", g["ybeams"][1])):
            ys = stations(lo[1], hi[1], ykeys, 30.0)
            xc, zc = (lo[0] + hi[0])/2, (lo[2] + hi[2])/2
            nodes = {y: m.node((xc, y, zc), "Y beam") for y in ys}
            sec, mat = rhs_section(hi[2] - lo[2], hi[0] - lo[0], t, name in gr)
            for a, b in zip(ys, ys[1:]):
                m.beam(nodes[a], nodes[b], sec, mat, "Y beams and spine", up=(0, 0, 1))
            self.ymembers[name] = dict(x=xc, z=zc, ys=ys, nodes=nodes, lo=lo, hi=hi)
        for y in LINK_Y:                                    # side by side, bolted through adjacent walls
            sp = self.ymembers["Screw spine"]
            for side in ("Y beam L", "Y beam R"):
                ym = self.ymembers[side]
                xf = (sp["x"] + ym["x"])/2
                self.joint(sp["nodes"][self.nearest(sp["ys"], y)], ym["nodes"][self.nearest(ym["ys"], y)], (xf, y, sp["z"]))
        if B.ysheet:            # one steel sheet on the three tubes, screwed along every wall
            s_y0, s_y1 = YSHEET["y"]
            walls = {}
            for mem in self.ymembers.values():
                for wx in (mem["lo"][0] + t/2, mem["hi"][0] - t/2):
                    walls[round(wx, 3)] = mem
            s_xs = sorted(set(walls) | {-186.0, -150.0, -114.0, -36.0, 0.0, 36.0, 114.0, 150.0, 186.0})
            s_ys = [y for y in self.ymembers["Screw spine"]["ys"] if s_y0 - 1e-6 <= y <= s_y1 + 1e-6]
            s_top = self.ymembers["Screw spine"]["hi"][2]
            sheet = self.hgrid("Y sheet", s_xs, s_ys, s_top + YSHEET["t"]/2, YSHEET["t"], STEEL, "Y base sheet")
            for wx, mem in walls.items():
                for y in s_ys:
                    m.rigid(mem["nodes"][y], sheet[(wx, y)])
        self.ties = {}
        for i in range(1, 5):
            name = f"Base tie {i}"
            lo, hi = B.b[name]
            yc, zc = (lo[1] + hi[1])/2, (lo[2] + hi[2])/2
            tkeys = [0.0, -150.0, 150.0, -300.0, 300.0] + list(JOISTS)
            xs_t = stations(lo[0], hi[0], tkeys, 40.0)
            nodes = {x: m.node((x, yc, zc), "tie") for x in xs_t}
            sec, mat = rhs_section(hi[1] - lo[1], hi[2] - lo[2], t, name in gr)
            for a, b in zip(xs_t, xs_t[1:]):
                m.beam(nodes[a], nodes[b], sec, mat, "Ties", up=(0, 1, 0))
            for x in JOISTS:                                # resting on the stand's joists
                if lo[0] <= x <= hi[0]:
                    gnd = m.node((x, yc, lo[2])); m.fix(gnd)
                    foot = m.node((x, yc, lo[2]), "tie"); m.rigid(nodes[self.nearest(xs_t, x)], foot)
                    k = STAND
                    m.spring(foot, gnd, [self.stand*k["horizontal"], self.stand*k["horizontal"], self.stand*k["vertical"], 0, 0, 0], "Stand")
            for ym in self.ymembers.values():               # crossing bolts into the tube above
                if lo[0] <= ym["x"] <= hi[0]:
                    self.joint(nodes[self.nearest(xs_t, ym["x"])], ym["nodes"][self.nearest(ym["ys"], yc)],
                               (ym["x"], yc, hi[2]))
            self.ties[i] = dict(nodes=nodes, xs=xs_t, y=yc, lo=lo, hi=hi)
        # ---- columns: on the stand, clamped between ties 3 and 4, bolted to the outer Y beam,
        # the bridge rigid across each column face
        for c, name, side in zip(g["columns"], ("Column L", "Column R"), ("Y beam L", "Y beam R")):
            cx, cy, _ = centre(c)
            zs = sorted({c[0][2], 50.0, 150.0, 300.0, 400.0, bz0, self.bridge_z, c[1][2]})
            col = {z: m.node((cx, cy, z), "column") for z in zs}
            csec, cmat = rhs_section(c[1][1] - c[0][1], c[1][0] - c[0][0], t, name in gr)
            for a, b in zip(zs, zs[1:]):
                m.beam(col[a], col[b], csec, cmat, "Columns", up=(0, 1, 0))
            gnd = m.node((cx, cy, c[0][2])); m.fix(gnd)
            m.spring(col[c[0][2]], gnd, [self.stand*STAND["horizontal"], self.stand*STAND["horizontal"], self.stand*STAND["vertical"], 0, 0, 0], "Stand")
            for i, face in ((3, c[0][1]), (4, c[1][1])):
                tie = self.ties[i]
                self.joint(col[50.0], tie["nodes"][self.nearest(tie["xs"], cx)], (cx, face, 50.0))
            ym = self.ymembers[side]
            xf = c[0][0] if cx > 0 else c[1][0]
            self.joint(col[150.0], ym["nodes"][self.nearest(ym["ys"], cy)], (xf, cy, 150.0))
            for x in xs:
                if c[0][0] - 1e-6 <= x <= c[1][0] + 1e-6:
                    m.rigid(col[self.bridge_z], bridge[x])
        # ---- X rails (with their lands) on the bridge front wall
        wall_h = (bz1 - bz0) - t; wall_w = (by1 - by0) - t
        on_plate = lambda x: B.xplate and XPLATE["x"][0] - 1e-6 <= x <= XPLATE["x"][1] + 1e-6
        if B.xplate:            # the plate screwed to the front wall, acting with the bridge at its corners
            p_xs = [x for x in xs if on_plate(x)]
            p_zs = sorted({bz0 + t/2, bz1 - t/2, (bz0 + bz1)/2} | {centre(r)[2] for r in xr})
            plate = self.vgrid("X plate", p_xs, p_zs, (bz0, bz1), by0 - XPLATE["t"]/2, XPLATE["t"], STEEL,
                               "X plate")
            for x in p_xs:
                for z in (bz0 + t/2, bz1 - t/2):
                    m.rigid(bridge[x], plate[(x, z)])
        t_top = (XPLATE["t"]**3 + t**3)**(1/3)   # plate and wall under the rails, not bonded
        self.xrails = []
        for r, land in zip(xr, g["xlands"]):
            zc = centre(r)[2]
            pos = zc - (bz0 + t/2)
            foot = (land[1][2] - land[0][2]) if land else (r[1][2] - r[0][2])
            fz = (land[0][2] + land[1][2])/2 - (bz0 + t/2) if land else pos
            kc, kt, kw, kr = wall_ring(wall_h, wall_w, t, round(fz, 3), round(foot, 3), "Bridge" in gr)
            kw *= param("wall", self.v); kr *= param("wall", self.v)
            kw_p, kr_p = kw, kr
            if B.xplate:
                _, _, kw_p, kr_p = wall_ring(wall_h, wall_w, t, round(fz, 3), round(foot, 3), "Bridge" in gr, t_top)
                kw_p *= param("wall", self.v); kr_p *= param("wall", self.v)
            sec_r, mat_r = self.rail_section(land, along="X")
            yc = centre(r)[1]
            rx = [x for x in xs if rail_lo - 1e-6 <= x <= rail_hi + 1e-6]
            nodes = {x: m.node((x, yc, zc), "X rail") for x in rx}
            for a, b in zip(rx, rx[1:]):
                m.beam(nodes[a], nodes[b], sec_r, mat_r, "X rails and lands", up=(0, 1, 0))
            for x, L in zip(rx, tributary(rx, rail_lo, rail_hi)):
                p = (x, self.bridge_face, zc)
                w1 = m.node(p, "wall"); m.rigid(bridge[x], w1)
                w2 = m.node(p, "rail foot"); m.rigid(nodes[x], w2)
                kwx, krx = (kw_p, kr_p) if on_plate(x) else (kw, kr)
                m.spring(w1, w2, [BIG*L/30, kwx*L, BIG*L/30, krx*L, 0, 0],
                         "Bridge wall under X rails", frame=[(1, 0, 0), (0, 1, 0), (0, 0, 1)])
            self.xrails.append(dict(z=zc, nodes=nodes, face=r[0][1]))
        self.parts["x_wall"] = (kc, kt)

    def rail_section(self, land, along):
        """Steel-equivalent section of a rail with or without its 16 mm land (aluminium or steel)."""
        lm = self.B.land_mat
        n = lm["E"]/STEEL["E"]
        A = RAIL["A"]; Ih = RAIL["I_height"]; Iw = RAIL["I_width"]; J = RAIL["J"]
        mass = RAIL["A"]*STEEL["rho"]
        if land:
            lo, hi = land
            across, normal = {"X": (2, 1), "Y": (0, 2)}[along]
            w, tt = hi[across] - lo[across], hi[normal] - lo[normal]
            A += n*w*tt; Ih += n*w*tt**3/12; Iw += n*tt*w**3/12
            J += lm["G"]/STEEL["G"]*rect(w, tt)["J"]; mass += w*tt*lm["rho"]
        # local y = the rail's height direction (normal to the face it is bolted to)
        sec = dict(A=A, Iz=Ih, Iy=Iw, J=J, Asy=.6*A, Asz=.6*A)
        mat = dict(STEEL); mat["rho"] = mass/A
        return sec, mat

    # ---------------------------------------------------------------- head: saddle, plate, spindle
    def grid(self, label, x_lines, half, z_lo, z_hi, z_keys, y_mid, t, mat, group, laminations=1):
        """Plate as a grillage: members along Z on each X line and along X on each Z line."""
        m = self.m
        xs = sorted(x_lines)
        zs = stations(z_lo, z_hi, z_keys, 25.0)
        bx = tributary(xs, -half, half)
        bz = tributary(zs, z_lo, z_hi)
        nodes = {}
        for x in xs:
            for z in zs:
                nodes[(x, z)] = m.node((self.hx + x, y_mid, z), label)
        lam = laminations if not self.bonded else 1
        tl = t/lam
        nu = mat.get("nu", NU)
        mat = dict(mat, E=mat["E"]/(1 - nu**2))      # plate bending modulus
        for i, x in enumerate(xs):
            s = rect(t, bx[i]); s["Iz"] = lam*bx[i]*tl**3/12
            J = lam*bx[i]*tl**3/6/(1 - nu)
            for a, b in zip(zs, zs[1:]):
                m.beam(nodes[(x, a)], nodes[(x, b)], s, mat, group, up=(0, 1, 0), J=J, rho=mat["rho"]/2)
        for j, z in enumerate(zs):
            s = rect(t, bz[j]); s["Iz"] = lam*bz[j]*tl**3/12
            J = lam*bz[j]*tl**3/6/(1 - nu)
            for a, b in zip(xs, xs[1:]):
                m.beam(nodes[(a, z)], nodes[(b, z)], s, mat, group, up=(0, 1, 0), J=J, rho=mat["rho"]/2)
        return nodes, xs, zs

    def hgrid(self, label, xs, ys, z, t, mat, group, skip=None):
        """Horizontal plate as a grillage: strips along X and along Y, each with half the mass."""
        m = self.m
        nu = mat.get("nu", NU)
        pm = dict(mat, E=mat["E"]/(1 - nu**2))
        bx = tributary(xs, xs[0], xs[-1])
        by = tributary(ys, ys[0], ys[-1])
        nodes = {(x, y): m.node((x, y, z), label) for x in xs for y in ys if not (skip and skip(x, y))}
        for i, x in enumerate(xs):
            s = rect(t, bx[i])
            for a, b in zip(ys, ys[1:]):
                if (x, a) in nodes and (x, b) in nodes:
                    m.beam(nodes[(x, a)], nodes[(x, b)], s, pm, group, up=(0, 0, 1), J=bx[i]*t**3/6/(1 - nu),
                           rho=mat["rho"]/2)
        for j, y in enumerate(ys):
            s = rect(t, by[j])
            for a, b in zip(xs, xs[1:]):
                if (a, y) in nodes and (b, y) in nodes:
                    m.beam(nodes[(a, y)], nodes[(b, y)], s, pm, group, up=(0, 0, 1), J=by[j]*t**3/6/(1 - nu),
                           rho=mat["rho"]/2)
        return nodes

    def vgrid(self, label, xs, zs, z_ext, y, t, mat, group):
        """Vertical plate facing Y as a grillage: strips along X and along Z, each with half the mass."""
        m = self.m
        nu = mat.get("nu", NU)
        pm = dict(mat, E=mat["E"]/(1 - nu**2))
        bx = tributary(xs, xs[0], xs[-1])
        bz = tributary(zs, z_ext[0], z_ext[1])
        nodes = {(x, z): m.node((x, y, z), label) for x in xs for z in zs}
        for i, x in enumerate(xs):
            for a, b in zip(zs, zs[1:]):
                m.beam(nodes[(x, a)], nodes[(x, b)], rect(t, bx[i]), pm, group, up=(0, 1, 0),
                       J=bx[i]*t**3/6/(1 - nu), rho=mat["rho"]/2)
        for j, z in enumerate(zs):
            for a, b in zip(xs, xs[1:]):
                m.beam(nodes[(a, z)], nodes[(b, z)], rect(t, bz[j]), pm, group, up=(0, 1, 0),
                       J=bz[j]*t**3/6/(1 - nu), rho=mat["rho"]/2)
        return nodes

    def nearest(self, values, v):
        return min(values, key=lambda a: abs(a - v))

    def block(self, a_master, b_master, point, axes, group):
        """HGH20CA block: rail side follows a_master, carriage side follows b_master."""
        m = self.m
        k = param("block", self.v)
        arm = param("block_moment_arm", self.v); roll = param("block_roll_arm", self.v)
        a = m.node(point, "block rail side"); m.rigid(a_master, a)
        b = m.node(point, "block carriage side"); m.rigid(b_master, b)
        # local axes: along the rail, normal (radial), lateral
        m.spring(a, b, [0.0, k, k, k*roll**2, k*arm**2, k*arm**2], group, frame=axes)
        m.mass(b, 0.4e-3)
        return a, b

    def head(self):
        B, m, g, v = self.B, self.m, self.B.g, self.v
        hx, lz = self.hx, self.lz
        mat = ALU if B.metal else self.ply
        # ---- saddle
        (sx0, sy0, sz0), (sx1, sy1, sz1) = g["saddle"]
        st = sy1 - sy0; s_half = (sx1 - sx0)/2
        zr = B.rail_x("zrails")
        zrail = g["zrails"]
        zb_rows = sorted({round(centre(k)[2], 3) for k in g["zblocks"]})
        xb_rows = sorted({round(centre(k)[2], 3) for k in g["xblocks"]})
        mba = g["Zmba"]
        mba_lo, mba_hi = mba[0][2], min(mba[1][2], sz1)
        z_keys = xb_rows + [z + lz for z in zb_rows] + g["xpickup"] + g["zmba_feet"] + [mba_lo, mba_hi,
                 zrail[0][0][2], zrail[0][1][2]]
        x_lines = [-zr, zr, -20.0, 20.0, -(s_half - 12), s_half - 12]
        self.saddle, sxl, szl = self.grid("saddle", x_lines, s_half, sz0, sz1, z_keys, (sy0 + sy1)/2, st, mat,
                                          "Saddle")
        self.saddle_y = (sy0 + sy1)/2
        # Z rails and lands: composite with the saddle (bolted at 60 mm pitch, held by friction)
        rails = {}
        for r, land in zip(zrail, g["zlands"]):
            x = round(centre(r)[0], 3); xl = self.nearest(sxl, x)
            zs = [z for z in szl if r[0][2] - 1e-6 <= z <= r[1][2] + 1e-6]
            rn = {}
            for z in zs:
                rn[z] = m.node((hx + x, centre(r)[1], z), "Z rail"); m.rigid(self.saddle[(xl, z)], rn[z])
            sec = dict(A=RAIL["A"], Iz=RAIL["I_height"], Iy=RAIL["I_width"], J=RAIL["J"], Asy=.6*RAIL["A"], Asz=.6*RAIL["A"])
            for a, b in zip(zs, zs[1:]):
                m.beam(rn[a], rn[b], sec, STEEL, "Z rails and lands", up=(0, 1, 0))
            if land:
                ln = {}
                for z in zs:
                    ln[z] = m.node((hx + x, centre(land)[1], z), "Z land"); m.rigid(self.saddle[(xl, z)], ln[z])
                s = rect(land[1][1] - land[0][1], land[1][0] - land[0][0])
                for a, b in zip(zs, zs[1:]):
                    m.beam(ln[a], ln[b], s, B.land_mat, "Z rails and lands", up=(0, 1, 0))
            rails[np.sign(x)] = (rn, r)
        # X blocks: rail side on the X rail, carriage side on the saddle
        for k in g["xblocks"]:
            cx, _, cz = centre(k)
            sgn = np.sign(cx)
            bxp = hx + sgn*self.xblock_x
            rail = min(self.xrails, key=lambda r: abs(r["z"] - cz))
            xl = self.nearest(sxl, sgn*self.xblock_x)
            zl = self.nearest(szl, cz)
            self.block(rail["nodes"][round(bxp, 3)] if round(bxp, 3) in rail["nodes"] else
                       rail["nodes"][self.nearest(list(rail["nodes"]), bxp)],
                       self.saddle[(xl, zl)], (bxp, rail["face"], cz),
                       [(1, 0, 0), (0, 1, 0), (0, 0, 1)], "X blocks")
        if B.blockbars:          # one steel bar across both X blocks of each rail, bonded and screwed
            half = BLOCK_BAR["x_len"]/2
            xs_b = [x for x in sxl if abs(x) <= half + 1e-6]
            end_kg = (half - xs_b[-1])*BLOCK_BAR["w"]*BLOCK_BAR["t"]*STEEL["rho"]
            for zrow in xb_rows:
                zl = self.nearest(szl, zrow)
                bn = {}
                for x in xs_b:
                    bn[x] = m.node((hx + x, sy1 + BLOCK_BAR["t"]/2, zl), "X bar")
                    m.rigid(self.saddle[(x, zl)], bn[x])
                for a, b2 in zip(xs_b, xs_b[1:]):
                    m.beam(bn[a], bn[b2], rect(BLOCK_BAR["t"], BLOCK_BAR["w"]), STEEL, "X bars", up=(0, 1, 0))
                m.mass(bn[xs_b[0]], end_kg); m.mass(bn[xs_b[-1]], end_kg)
        # ---- spindle plate
        (px0, py0, pz0), (px1, py1, pz1) = g["plate"]
        pt = py1 - py0; p_half = (px1 - px0)/2
        clamp = g["clamp"]
        cz0, cz1 = clamp[0][2], clamp[1][2]
        clamp_rows = [cz0 + 15.0, cz0 + 65.0]
        pk = [z + lz for z in zb_rows + clamp_rows + g["zpickup"]]
        for bar in g["zbars"]:
            pk += [bar[0][2] + lz, bar[1][2] + lz] + [z + lz for z in (561.0, 586.0, 611.0)]
        x_lines = [-zr, zr, -20.0, 20.0, -(p_half - 10), p_half - 10]
        self.plate, pxl, pzl = self.grid("plate", x_lines, p_half, pz0 + lz, pz1 + lz, pk, (py0 + py1)/2, pt, mat,
                                         "Spindle plate", laminations=g["laminations"])
        # Z bars: steel beams screwed to the plate along their length (composite, held by friction)
        for bar in g["zbars"]:
            (bx0, by0, bz0), (bx1, by1, bz1) = bar
            xc = (bx0 + bx1)/2
            xl = self.nearest(pxl, xc)
            zs_b = [z for z in pzl if bz0 + lz - 1e-6 <= z <= bz1 + lz + 1e-6]
            bn = {}
            rows = [z + lz for z in (493.0, 529.0, 561.0, 586.0, 611.0, 643.0, 679.0)]
            for z in zs_b:
                bn[z] = m.node((hx + xc, (by0 + by1)/2, z), "plate")
                if self.zbar == "composite":
                    m.rigid(self.plate[(xl, z)], bn[z])
                elif min(abs(z - r) for r in rows) < 13:     # a screw row, or the nearest grid line to one
                    if self.zbar == "screws":
                        self.joint(self.plate[(xl, z)], bn[z], m.xyz[bn[z]], "Z bar screws")
                    else:                                   # slip: shares deflection, not strain
                        q = m.node(m.xyz[bn[z]], "plate"); m.rigid(self.plate[(xl, z)], q)
                        m.spring(q, bn[z], [BIG, BIG, 0.0, 0.0, BIGR, BIGR], "Z bar screws")
            for a, b2 in zip(zs_b, zs_b[1:]):
                m.beam(bn[a], bn[b2], rect(by1 - by0, bx1 - bx0), STEEL, "Z bars", up=(0, 1, 0))
        # Z blocks: rail side on the Z rail (composite with the saddle), carriage side on the plate
        for k in g["zblocks"]:
            cx, _, cz = centre(k)
            sgn = np.sign(cx)
            rn, r = rails[sgn]
            z = cz + lz
            zr_key = self.nearest(list(rn), z)
            xl = self.nearest(pxl, cx)
            self.block(rn[zr_key], self.plate[(xl, self.nearest(pzl, z))], (hx + cx, r[0][1], z),
                       [(0, 0, 1), (0, 1, 0), (1, 0, 0)], "Z blocks")
        # ---- clamp and spindle
        sp = g["spindle"]
        sx, sy, _ = centre(sp)
        self.spindle_y = sy
        zc = (cz0 + cz1)/2 + lz
        nose = sp[0][2] + lz
        zs = stations(nose, sp[1][2] + lz, [z + lz for z in clamp_rows] + [zc], 30.0)
        spn = {z: m.node((hx + sx, sy, z), "spindle") for z in zs}
        for a, b in zip(zs, zs[1:]):
            m.beam(spn[a], spn[b], tube(80.0, 60.0), STEEL, "Spindle body", up=(0, 1, 0), rho=0.0)
        for z in zs:
            m.mass(spn[z], 4.8e-3/len(zs))
        K = m.node((hx + sx, sy, zc), "clamp")
        for z in clamp_rows:
            for x in (-zr, zr):
                m.rigid(K, self.plate[(self.nearest(pxl, x), self.nearest(pzl, z + lz))])
        kn = param("clamp_kn", self.v)
        D, Lc = 80.0, cz1 - cz0
        kt, kr = kn*D*Lc, kn*D*Lc**3/12
        sc = spn[self.nearest(zs, zc)]
        m.spring(K, sc, [kt, kt, BIG, kr, kr, BIGR], "Clamp grip")
        vol = np.prod([clamp[1][i] - clamp[0][i] for i in range(3)]) - pi*40**2*Lc
        m.mass(K, vol*ALU["rho"])
        self.tip = m.node((hx + sx, sy, g["tip"] + lz), "tool tip")
        m.rigid(spn[nose], self.tip)
        self.parts["clamp"] = dict(kt=kt, kr=kr, centre=zc - lz, lever=zc - g["tip"])
        self.pxl, self.pzl, self.sxl, self.szl = pxl, pzl, sxl, szl

    # ---------------------------------------------------------------- table
    def table(self):
        B, m, g, v = self.B, self.m, self.B.g, self.v
        ty, hx = self.ty, self.hx
        dz = YSHEET["t"] if B.ysheet else 0.0       # the Y rails, table and Y screw stand on the sheet
        t_top = (YSHEET["t"]**3 + B.t**3)**(1/3) if B.ysheet else None   # sheet and wall, not bonded
        self.dz = dz
        # Y rails on the two Y beams built with the frame
        yr = g["yrails"]
        r_lo, r_hi = yr[0][0][1], yr[0][1][1]
        beams = []
        for side, r, land in zip(("Y beam L", "Y beam R"), yr, g["ylands"]):
            ym = self.ymembers[side]
            (x0, y0, z0), (x1, y1, z1) = ym["lo"], ym["hi"]
            ys, bn = ym["ys"], ym["nodes"]
            # rail and land on the top wall
            rx = centre(r)[0]
            pos = rx - (x0 + B.t/2)
            foot = (land[1][0] - land[0][0]) if land else (r[1][0] - r[0][0])
            kc, kt, kw, kr = wall_ring((x1 - x0) - B.t, (z1 - z0) - B.t, B.t, round(pos, 3), round(foot, 3),
                                       side in B.grout, t_top)
            kw *= param("wall", v); kr *= param("wall", v)
            self.parts["y_wall"] = (kc, kt)
            sec_r, mat_r = self.rail_section(land, along="Y")
            rz = centre(r)[2] + dz
            rys = [y for y in ys if r_lo - 1e-6 <= y <= r_hi + 1e-6]
            rn = {y: m.node((rx, y, rz), "Y rail") for y in rys}
            for a, b in zip(rys, rys[1:]):
                m.beam(rn[a], rn[b], sec_r, mat_r, "Y rails and lands", up=(0, 0, 1))
            for y, L in zip(rys, tributary(rys, r_lo, r_hi)):
                p = (rx, y, z1)
                w1 = m.node(p, "wall"); m.rigid(bn[y], w1)
                w2 = m.node(p, "rail foot"); m.rigid(rn[y], w2)
                m.spring(w1, w2, [BIG*L/30, kw*L, BIG*L/30, kr*L, 0, 0], "Y beam wall under Y rails",
                         frame=[(0, 1, 0), (0, 0, 1), (1, 0, 0)])
            beams.append(dict(x=rx, rail=rn, top=r[1][2] + dz))
        if B.bed:
            self.bed_table(beams, dz)
            return
        # bearers
        bearer_mat = ALU if B.metal else self.ply
        JOINTS = (-150.0, 150.0, -60.0, 60.0, 0.0)          # slat screws over the blocks and at X +/-60
        if not B.metal:          # continuous deck: strips on a grid of lines about 40 mm apart
            d = g["deck"]
            deck_x = stations(d[0][0], d[1][0], list(JOINTS), 40.0)[1:-1]
        bearers = []
        for bb in g["bearers"]:
            (x0, y0, z0), (x1, y1, z1) = bb
            yc, zc = (y0 + y1)/2 + ty, (z0 + z1)/2 + dz
            keys = [x for x in (JOINTS if B.metal else deck_x) if x0 - 1e-6 <= x <= x1 + 1e-6]
            xs = stations(x0, x1, keys, 30.0)
            bn = {x: m.node((x, yc, zc), "bearer") for x in xs}
            sec = rect(z1 - z0, y1 - y0)
            for a, b in zip(xs, xs[1:]):
                m.beam(bn[a], bn[b], sec, bearer_mat, "Bearers", up=(0, 0, 1))
            bearers.append(dict(y=yc, z=zc, top=z1 + dz, nodes=bn, x0=x0, x1=x1))
        ybars = {}
        if B.blockbars:          # one steel bar on both Y blocks of each rail, the length of the slats less
            s_lo = min(p[0][1] for p in g["slats"]) + BLOCK_BAR["end"] + ty     # 5 mm at each end
            s_hi = max(p[1][1] for p in g["slats"]) - BLOCK_BAR["end"] + ty
            zb = BED["pad_top"] - BLOCK_BAR["t"]/2 + dz
            for cx in sorted({round(centre(k)[0], 3) for k in g["yblocks"]}):
                keys = [centre(k)[1] + ty for k in g["yblocks"]] + [br["y"] for br in bearers]
                ys_b = stations(s_lo, s_hi, keys, 30.0)
                wn = {y: m.node((cx, y, zb), "Y bar") for y in ys_b}
                for a, b in zip(ys_b, ys_b[1:]):
                    m.beam(wn[a], wn[b], rect(BLOCK_BAR["t"], BLOCK_BAR["w"]), STEEL, "Y bars", up=(0, 0, 1))
                ybars[cx] = wn
                for br in bearers:               # each bearer screwed to the bar where it crosses
                    if br["x0"] <= cx <= br["x1"]:
                        x = self.nearest(list(br["nodes"]), cx)
                        q = m.node(tuple(m.xyz[br["nodes"][x]]), "bearer foot")
                        m.rigid(wn[self.nearest(ys_b, br["y"])], q)
                        m.spring(q, br["nodes"][x], [BIG, BIG, BIG, BIGR, BIGR, BIGR], "Y bar to bearer screws")
        # Y blocks
        for k in g["yblocks"]:
            cx, cy, cz = centre(k)
            y = cy + ty
            beam = min(beams, key=lambda bm: abs(bm["x"] - cx))
            bear = min(bearers, key=lambda br: abs(br["y"] - y) + (0 if br["x0"] <= cx <= br["x1"] else 1e6))
            ry = self.nearest(list(beam["rail"]), y)
            if B.blockbars:
                wn = ybars[round(cx, 3)]
                carriage = wn[self.nearest(list(wn), y)]
            else:
                carriage = bear["nodes"][self.nearest(list(bear["nodes"]), cx)]
            self.block(beam["rail"][ry], carriage,
                       (cx, y, beam["top"]), [(0, 1, 0), (0, 0, 1), (1, 0, 0)], "Y blocks")
        # slats (metal) or the continuous deck (starter)
        ysp = self.spindle_y
        y_nut = g["Ynut"][1] + ty
        if B.metal:
            pieces = g["slats"]
        else:                    # continuous deck: strips on a grid of lines about 40 mm apart
            xl = deck_x
            bw = tributary(xl, d[0][0], d[1][0])
            pieces = [((x - w/2, d[0][1], d[0][2]), (x + w/2, d[1][1], d[1][2])) for x, w in zip(xl, bw)]
        lines = []
        slat_mat = ALU if B.metal else self.ply
        for (x0, y0, z0), (x1, y1, z1) in pieces:
            xc, zc = (x0 + x1)/2, (z0 + z1)/2 + dz
            keys = [br["y"] for br in bearers] + [ysp, ysp - WORK/2, ysp + WORK/2, y_nut]
            ys = stations(y0 + ty, y1 + ty, keys, 30.0)
            sn = {y: m.node((xc, y, zc), "slat") for y in ys}
            sec = rect(z1 - z0, x1 - x0)
            J = None if B.metal else (x1 - x0)*(z1 - z0)**3/6/(1 - slat_mat["nu"])
            for a, b in zip(ys, ys[1:]):
                m.beam(sn[a], sn[b], sec, slat_mat, "Slats or deck", up=(0, 0, 1), J=J,
                       rho=slat_mat["rho"] if B.metal else slat_mat["rho"]/2)
            lines.append(dict(x=xc, x0=x0, x1=x1, z=zc, nodes=sn, ys=ys))
        if not B.metal:          # continuous deck: transverse members join the three strips
            ys = lines[0]["ys"]
            for line in lines[1:]:
                if line["ys"] != ys:
                    raise ValueError("deck strips have different stations")
            dy = tributary(ys, ys[0], ys[-1])
            for y, L in zip(ys, dy):
                sec = rect(pieces[0][1][2] - pieces[0][0][2], L)
                J = L*(pieces[0][1][2] - pieces[0][0][2])**3/6/(1 - slat_mat["nu"])
                for a, b in zip(lines, lines[1:]):
                    m.beam(a["nodes"][y], b["nodes"][y], sec, slat_mat, "Slats or deck", up=(0, 0, 1), J=J,
                           rho=slat_mat["rho"]/2)
        # slats to bearers: at each crossing (centre slat to the split rear bearer at X +/-60)
        for line in lines:
            for br in bearers:
                y = self.nearest(line["ys"], br["y"])
                # metal slats are screwed over the blocks (and the centre slat at X +/-60); the
                # starter deck is bonded to the bearers along their length
                xs = [x for x in br["nodes"] if line["x0"] - 1e-6 <= x <= line["x1"] + 1e-6
                      and (x in JOINTS if B.metal else abs(x - line["x"]) < 1e-6)]
                for x in xs:
                    q = m.node((x, br["y"], br["z"]), "slat foot"); m.rigid(line["nodes"][y], q)
                    m.spring(q, br["nodes"][x], [BIG, BIG, BIG, BIGR, BIGR, BIGR], "Slat to bearer joints")
        # workpiece: a rigid block WORK x WORK clamped to the table under the tool, loaded at the
        # tool tip. It holds every table node under its footprint (at least the nearest line).
        under = [l for l in lines if abs(l["x"] - hx) <= WORK/2 + 1e-6]
        if not under:
            under = [min(lines, key=lambda l: abs(l["x"] - hx))]
        held = [l["nodes"][y] for l in under for y in l["ys"] if abs(y - ysp) <= WORK/2 + 1e-6]
        self.work = m.node((hx, ysp, g["tip"] + self.lz), "workpiece")
        W0 = held[0]
        m.rigid(W0, self.work)
        for n in held[1:]:
            m.rigid(W0, n)
        centre_line = min(lines, key=lambda l: abs(l["x"]))
        self.y_nut_master = centre_line["nodes"][self.nearest(centre_line["ys"], y_nut)]
        # hardboard cap (4 mm, 900 kg/m^3) as mass on the slats
        cap = 440*480*4*0.9e-9
        nn = sum(len(l["nodes"]) for l in lines)
        for l in lines:
            for n in l["nodes"].values():
                m.mass(n, cap/nn)
        self.lines, self.bearers = lines, bearers

    def bed_table(self, beams, dz):
        """The owner's bed options in place of the slats, bearers and hardboard cap.
        sandwich: a 6 mm bottom skin, four 50 x 16 steel bars along Y and a 6 mm top skin faced
        to 5, bonded and screwed, on a 16 mm steel riser on each Y block pad.
        laminate: two 6 mm sheets bonded into one plate faced to 11 mm, on 50 x 16 steel bearers
        where the aluminium ones were; laminate2 and laminate4: the same plate on 44 x 16 steel bars
        along Y the length of the bed less 5 mm at each end (LAMINATE["along"]), bonded and screwed to it."""
        B, m, g = self.B, self.m, self.B.g
        ty, hx = self.ty, self.hx
        ysp = self.spindle_y
        y_nut = g["Ynut"][1] + ty
        rows = sorted({round(centre(k)[1], 3) for k in g["yblocks"]})
        (bx0, bx1), (by0, by1) = BED["x"], BED["y"]
        z0 = BED["pad_top"] + BED["riser"] + dz          # underside of the bed, where the slats' was
        keys = [r + ty for r in rows] + [ysp, ysp - WORK/2, ysp + WORK/2, y_nut, BED["relief"][1] + ty,
                by0 + BLOCK_BAR["end"] + ty, by1 - BLOCK_BAR["end"] + ty]
        ys = stations(by0 + ty, by1 + ty, keys, 25.0)
        supports = {}                                     # (x, row y) -> node the Y block carries
        if B.bed == "sandwich":
            xs = sorted({bx0, bx1, -197.5, 197.5, -150.0, 150.0, -110.0, 110.0, -70.0, 70.0, -20.0, 0.0, 20.0}
                        | {x for w in BED["webs"] for x in w})
            relief = lambda x, y: abs(x) < BED["relief"][0] - 1e-6 and y > BED["relief"][1] + ty + 1e-6
            bot = self.hgrid("bed bottom", xs, ys, z0 + BED["bottom"]/2, BED["bottom"], STEEL, "Bed", skip=relief)
            top = self.hgrid("bed top", xs, ys, z0 + BED["bottom"] + BED["core"] + BED["top"]/2, BED["top"],
                             STEEL, "Bed")
            zc = z0 + BED["bottom"] + BED["core"]/2
            for xa, xb in BED["webs"]:
                xc = (xa + xb)/2
                wn = {y: m.node((xc, y, zc), "bed web") for y in ys}
                for a, b in zip(ys, ys[1:]):
                    m.beam(wn[a], wn[b], rect(BED["core"], xb - xa), STEEL, "Bed", up=(0, 0, 1))
                for y in ys:                              # bonded and screwed: the bar's section is rigid
                    for x in (xa, xc, xb):
                        for skin in (top, bot):
                            if (x, y) in skin:
                                m.rigid(wn[y], skin[(x, y)])
                for r in rows:
                    supports[(xc, r + ty)] = wn[self.nearest(ys, r + ty)]
            surface, nut_plate = top, bot
            riser = 44*50*BED["riser"]*STEEL["rho"]
        else:
            along = LAMINATE["along"].get(B.bed, ())
            xs = sorted({bx0, bx1, -197.5, 197.5, -175.0, 175.0, -150.0, 150.0, -125.0, 125.0, -100.0, 100.0,
                         -75.0, 75.0, -60.0, 60.0, -45.0, 45.0, -20.0, 0.0, 20.0}
                        | {x + d for x in along for d in (-BLOCK_BAR["w"]/2, 0.0, BLOCK_BAR["w"]/2)})
            t = LAMINATE["t"]
            plate = self.hgrid("bed plate", xs, ys, z0 + t/2, t, STEEL, "Bed")
            # bars along Y, bonded and screwed under the plate, 5 mm short of each end; on the block
            # bars (blockbars) the bars over the blocks stand on them, the two bonded into one 32 mm bar
            ys_b = [y for y in ys if by0 + BLOCK_BAR["end"] + ty - 1e-6 <= y <= by1 - BLOCK_BAR["end"] + ty + 1e-6]
            for xc in along:
                on_blocks = abs(abs(xc) - 150.0) < 1.0
                depth = BED["riser"] + (BLOCK_BAR["t"] if B.blockbars and on_blocks else 0.0)
                wn = {y: m.node((xc, y, z0 - depth/2), "bed bar") for y in ys_b}
                for a, b in zip(ys_b, ys_b[1:]):
                    m.beam(wn[a], wn[b], rect(depth, BLOCK_BAR["w"]), STEEL, "Bed bars", up=(0, 0, 1))
                for y in ys_b:
                    for x in (xc - BLOCK_BAR["w"]/2, xc, xc + BLOCK_BAR["w"]/2):
                        m.rigid(wn[y], plate[(x, y)])
                if on_blocks:                             # on the rail's two Y blocks
                    for r in rows:
                        supports[(xc, r + ty)] = wn[self.nearest(ys_b, r + ty)]
            for (x0, y0, zb0), (x1, y1, zb1) in ([] if along else g["bearers"]):   # steel where the aluminium were
                yc = (y0 + y1)/2 + ty
                yk = self.nearest(ys, yc)
                bxs = [x for x in xs if x0 - 1e-6 <= x <= x1 + 1e-6]
                bn = {x: m.node((x, yc, (zb0 + zb1)/2 + dz), "bearer") for x in bxs}
                for a, b in zip(bxs, bxs[1:]):
                    m.beam(bn[a], bn[b], rect(zb1 - zb0, y1 - y0), STEEL, "Bearers", up=(0, 0, 1))
                for x in bxs:                             # screwed to the plate along its length
                    q = m.node((x, yc, z0), "bed foot"); m.rigid(plate[(x, yk)], q)
                    m.spring(q, bn[x], [BIG, BIG, BIG, BIGR, BIGR, BIGR], "Bed to bearer screws")
                for r in rows:
                    if abs(r + ty - yc) < 1.0:
                        for x in (-150.0, 150.0):
                            if x in bn:
                                supports[(x, r + ty)] = bn[x]
            surface, nut_plate = plate, plate
            riser = 0.0
        for k in g["yblocks"]:
            cx, cy, cz = centre(k)
            y = cy + ty
            beam = min(beams, key=lambda bm: abs(bm["x"] - cx))
            key = min(supports, key=lambda s: abs(s[0] - cx) + abs(s[1] - y))
            ry = self.nearest(list(beam["rail"]), y)
            self.block(beam["rail"][ry], supports[key], (cx, y, beam["top"]), [(0, 1, 0), (0, 0, 1), (1, 0, 0)],
                       "Y blocks")
            if riser:
                m.mass(supports[key], riser)
        lines = [dict(x=x, x0=x, x1=x, z=None, nodes={y: surface[(x, y)] for y in ys if (x, y) in surface}, ys=ys)
                 for x in xs]
        under = [l for l in lines if abs(l["x"] - hx) <= WORK/2 + 1e-6] or [min(lines, key=lambda l: abs(l["x"] - hx))]
        held = [l["nodes"][y] for l in under for y in l["ys"] if abs(y - ysp) <= WORK/2 + 1e-6 and y in l["nodes"]]
        held = list(dict.fromkeys(m._root(n) for n in held))   # skin nodes on a bar move with the bar
        self.work = m.node((hx, ysp, g["tip"] + self.lz), "workpiece")
        W0 = held[0]
        m.rigid(W0, self.work)
        for n in held[1:]:
            m.rigid(W0, n)
        # the nut's machined pickup (60 x 46) is screwed under the bed: it holds the bed over its footprint
        yk = self.nearest(ys, y_nut)
        self.y_nut_master = nut_plate[(0.0, yk)]
        r0 = m._root(self.y_nut_master)
        foot = {m._root(nut_plate[(x, y)]) for x in (-20.0, 0.0, 20.0) for y in ys
                if abs(y - y_nut) <= 23.0 + 1e-6 and (x, y) in nut_plate}
        for r in foot - {r0}:
            m.rigid(r0, r)
        self.lines, self.bearers = lines, []

    # ---------------------------------------------------------------- drives
    def drive_k(self, L):
        parts = dict(nut=param("nut", self.v), housing=param("housing", self.v),
                     screw=SCREW_E*pi/4*SCREW_ROOT**2/L, fk=param("fk", self.v))
        return 1/sum(1/k for k in parts.values()), parts

    def drives(self):
        B, m, g, v = self.B, self.m, self.B.g, self.v
        hx, ty, lz = self.hx, self.ty, self.lz
        self.drive_parts = {}
        # ---- X: nut on the saddle, FK12 in the MBA on the bridge front wall
        nx = g["Xnut"]; fk = g["Xfk"]; mba = g["Xmba"]
        Nx = m.node((hx + nx[0], nx[1], nx[2]), "X nut")
        for x in (-20.0, 20.0):
            for z in g["xpickup"]:
                m.rigid(Nx, self.saddle[(x, self.nearest(self.szl, z))])
        m.mass(Nx, 0.5e-3)
        Fx = m.node(tuple(fk), "X FK")
        mot = m.node(tuple(centre(g["Xmotor"])), "X motor"); m.rigid(Fx, mot)
        m.mass(mot, MOTOR_KG*1e-3, MOTOR_KG*1e-3*(57.3**2/6))
        (mx0, my0, mz0), (mx1, my1, mz1) = mba
        (bx0, by0, bz0), (bx1, by1, bz1) = g["bridge"]
        kn, ka, kx = wall_patch((bz1 - bz0) - B.t, (by1 - by0) - B.t, B.t,
                                round((mz0 + mz1)/2 - (bz0 + B.t/2), 3), round(mz1 - mz0, 3), round(mx1 - mx0, 3),
                                "Bridge" in B.grout)
        f = param("wall", v)
        p = ((mx0 + mx1)/2, self.bridge_face, (mz0 + mz1)/2)
        a = m.node(p, "X MBA base"); m.rigid(Fx, a)
        w = m.node(p, "wall"); m.rigid(self.bridge[self.nearest(self.xs, p[0])], w)
        m.spring(a, w, [BIG, f*kn, BIG, f*kx, BIGR, f*ka], "X MBA on the bridge wall",
                 frame=[(1, 0, 0), (0, 1, 0), (0, 0, 1)])
        mount_x = dict(k_normal=f*kn, k_tilt=f*ka, offset=abs(self.bridge_face - fk[1]))
        Lx = abs(fk[0] - (hx + nx[0]))
        k, parts = self.drive_k(Lx)
        m.axial(Nx, Fx, k, "X drive")
        self.drive_parts["X"] = dict(L=Lx, k=k, parts=parts, mount=mount_x)
        # ---- Z: nut on the plate, FK12 in the MBA on the saddle
        nz = g["Znut"]; fk = g["Zfk"]; mba = g["Zmba"]
        Nz = m.node((hx + nz[0], nz[1], nz[2] + lz), "Z nut")
        for x in (-20.0, 20.0):
            for z in g["zpickup"]:
                m.rigid(Nz, self.plate[(x, self.nearest(self.pzl, z + lz))])
        m.mass(Nz, 0.5e-3)
        Fz = m.node((hx + fk[0], fk[1], fk[2]), "Z FK")
        (mx0, my0, mz0), (mx1, my1, mz1) = mba
        top = g["saddle"][1][2]
        for x in (-20.0, 20.0):
            for z in self.szl:
                if mz0 - 1e-6 <= z <= min(mz1, top) + 1e-6:
                    m.rigid(Fz, self.saddle[(x, z)])
        m.mass(Fz, 0.7e-3)          # MBA, FK and coupling
        mot = m.node(tuple(np.add(centre(g["Zmotor"]), (hx, 0, 0))), "Z motor"); m.rigid(Fz, mot)
        m.mass(mot, MOTOR_KG*1e-3, MOTOR_KG*1e-3*(57.3**2/6))
        Lz = abs(fk[2] - (nz[2] + lz))
        k, parts = self.drive_k(Lz)
        m.axial(Nz, Fz, k, "Z drive")
        self.drive_parts["Z"] = dict(L=Lz, k=k, parts=parts)
        # ---- Y: nut under the centre slat, FK12 in the MBA on the screw spine
        ny = g["Ynut"]; fk = g["Yfk"]; mba = g["Ymba"]
        Ny = m.node((ny[0], ny[1] + ty, ny[2] + self.dz), "Y nut")
        m.rigid(self.y_nut_master, Ny)
        m.mass(Ny, 0.6e-3)
        Fy = m.node((fk[0], fk[1], fk[2] + self.dz), "Y FK")
        (mx0, my0, mz0), (mx1, my1, mz1) = mba
        (sx0, sy0, sz0), (sx1, sy1, sz1) = g["spine"]
        kn, ka, kx = wall_patch((sx1 - sx0) - B.t, (sz1 - sz0) - B.t, B.t,
                                round((mx0 + mx1)/2 - (sx0 + B.t/2), 3), round(mx1 - mx0, 3), round(my1 - my0, 3),
                                "Screw spine" in B.grout, (YSHEET["t"]**3 + B.t**3)**(1/3) if B.ysheet else None)
        f = param("wall", v)
        p = ((mx0 + mx1)/2, (my0 + my1)/2, sz1 + self.dz)
        a = m.node(p, "Y MBA base"); m.rigid(Fy, a)
        sp = self.ymembers["Screw spine"]
        gnd = m.node(p, "spine wall"); m.rigid(sp["nodes"][self.nearest(sp["ys"], p[1])], gnd)
        m.spring(a, gnd, [BIG, f*kn, BIG, f*kx, BIGR, f*ka], "Y MBA on the spine wall",
                 frame=[(0, 1, 0), (0, 0, 1), (1, 0, 0)])
        mount_y = dict(k_normal=f*kn, k_tilt=f*ka, offset=abs(fk[2] - sz1))
        Ly = abs(fk[1] - (ny[1] + ty))
        k, parts = self.drive_k(Ly)
        m.axial(Ny, Fy, k, "Y drive")
        self.drive_parts["Y"] = dict(L=Ly, k=k, parts=parts, mount=mount_y)

    # ---------------------------------------------------------------- results
    def solve(self):
        m = self.m
        m.build()
        F = np.zeros((m.ndof, 4))
        for j in range(3):
            vec = np.zeros(6); vec[j] = 1.0
            F[:, j] = m.load_vector([(self.tip, vec), (self.work, -vec)])
        F[:, 3] = m.gravity()
        Q = np.linalg.solve(m.K, F)
        u = m.expand(Q)
        rel = u[self.tip] - u[self.work]           # 6 x 4
        self.Q = Q
        self.C = rel[:3, :3]                       # mm per N: column j = unit load along j
        self.gravity_rel = rel[:, 3]
        self.gravity_abs = (u[self.tip][:, 3], u[self.work][:, 3])
        return self.C

    def breakdown(self, j):
        e = self.m.energy_by_group(self.Q[:, j])
        total = sum(e.values())
        return {k: v/total for k, v in sorted(e.items(), key=lambda kv: -kv[1])}
