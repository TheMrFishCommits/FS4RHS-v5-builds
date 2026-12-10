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
# The owner's one-piece bed (11 Dec 2026, model only, not offered; bed code SP): one 16 mm steel plate faced by 1 mm,
# 440 x 450 as BED, with a grid of tapped mounting holes. Three holds: "plate0" straight on the Y blocks' tops (on the
# pads or spacers at Z 246, rigid over each block's 44 x 50 top; on Y block bars, the bars the bed's length less 5 mm
# at each end, bonded and screwed, as SB's are), "plate2" and "plate4" on 44 x 16 bars along Y as SB and S4. The holes:
# M8 on a 50 mm square grid, 6.8 mm through, f = 1.45 % of the area; the plate's E and G taken down by 1 - 3f (the
# dilute limit for round holes in a plate) and its mass by 1 - f. plate0 at Z 246 would foul the Y ball nut flange (top
# 254), FK12 (257), MBA12-C (260) and motor (259): built, it needs 16 mm seats as SW's risers (stiffness as modelled,
# rigid; 1.1 kg more). SP_HOLD, the hold the code SP stands for: plate2, as stiff as SW for 1.2 kg less (README).
PLATE = dict(t=15.0, hole_d=6.8, pitch=50.0,
             along={"plate0": (), "plate2": LAMINATE["along"]["laminate2"], "plate4": LAMINATE["along"]["laminate4"]})
SP_HOLD = "plate2"
# The owner's steel bars joining the two blocks on each X and Y rail, as the Z bars do (9 Dec 2026):
# 44 x 16, bonded and screwed, in place of the block pads; X: on the saddle, from the outer end of one X
# pad to the other's, 158 long on the 12 mm saddle (blocks at X +/-54) and 166 on the 24 mm one (+/-58,
# block_bars.X_BAR); Y: the length of the bed (or slats) less 5 mm at each end.
BLOCK_BAR = dict(t=16.0, w=44.0, x_len=158.0, x_len24=166.0, end=5.0)
# Stream 2 (10 Dec 2026, crossbar_block_bars.py): Y block bars under SC and SW. Under SC the three crossbars move
# CROSSBAR_SHIFT outwards onto the ends of bars 50 mm longer than the pads' outline (Y -173 to 177) and the four pads go
# up a level as risers the plate bears on; under SW a bar the pads' outline long (Y -123 to 127) carries the risers.
CROSSBAR_SHIFT = 50.0
RISER = dict(w=44.0, l=50.0, t=16.0)
# Stream 3 (metal_deck.py): the plywood deck on the metal bearers is screwed to them only on these lines, the 12 M6
# hold-downs (X +/-190, +/-85, +/-60) and the 16 Y guide screws (X +/-150, over the blocks).
DECK_SCREW_X = (-190.0, -150.0, -85.0, -60.0, 60.0, 85.0, 150.0, 190.0)
# Stream 4 (starter_table): on the starter with SL or a steel bed the metal build's table replaces the plywood one.
PLY_TABLE = ("Y ply bearer -100", "Y ply bearer 100 L", "Y ply bearer 100 R", "Stage3TablePlywoodDeck")
METAL_TABLE = ("Metal bearer -100", "Metal bearer 100 L", "Metal bearer 100 R", "Left fixture slat",
               "Centre fixture slat", "Right fixture slat")
# Stream 4: the Z rails straight on the plywood saddle (Z = P or Z on the starter) bear on it through the 24 mm
# plywood: ASSUMPTION, a through-thickness modulus of ply_E/20 (wood's radial modulus) under the 20 mm rail foot.
PLY_BEARING = 1/20
# The X plate (owner, 10 Dec 2026): 6 mm steel over the bridge's whole front, X -632 to 408 (1040 x 150 x 6,
# 7.3 kg), in place of the 900 long plate at X -570 to 330 (the options rows of 9 Dec). The rails, the BF12 and the
# MBA12-C sit straight on it, no packs. The head moves t forward (-Y) on it, as x_plate.py does (modelled since
# 10 Dec 2026, HEAD_BODIES). Two pieces butted at X 268 (phase B, 10 Dec): 900 long, X -632 to 268 (the BF12 and most
# of both rails), and 140, X 268 to 408 (the MBA12-C and the right X stop terminal); the joint falls between the rail
# screws at X 240 and 300, both pieces are faced across it after fitting (step under 0.02 mm), and 10 countersunk
# M5 hold them to the wall (8 and 2). ASSUMPTION: one continuous plate (joint None), the screws and the rails making
# the pieces act as one. joint=268.0 cuts the plate's strips along X there, nothing carried across the butt: that
# changes no stiffness of option rows 9 and 16 by more than 0.006 % (10 Dec 2026), so the assumption does not matter.
XPLATE = dict(t=6.0, x=(-632.0, 408.0), joint=None)
YSHEET = dict(t=6.0, y=(-424.0, 476.0))                  # one 450 x 900 sheet over the three Y tubes

# Configuration codes (configurator/site/data/manifest.json, "axes"): <build>-<plates>-<X>-<Y>-<Z>-G<fill>-<bed>-
# Y<0|1>-X<0|1>, for example M-12-B-B-Z-G1-SL-Y1-X1. Build.from_code(code) makes the model of one.
CODE_AXES = ("build", "plates", "x", "y", "z", "grout", "bed", "yplate", "xplate")
CODE_VALUES = dict(build=("P", "M"), plates=("24", "12"), x=("A", "S", "P", "B"), y=("A", "S", "P", "B"),
                   z=("A", "S", "P", "Z"), grout=("G0", "G1", "G2", "G3", "G4"),
                   bed=("SL", "DK", "SB", "SC", "S4", "SW", "SP"), yplate=("Y0", "Y1"), xplate=("X0", "X1"))
BED_CODES = {"SL": None, "DK": None, "SB": "laminate2", "SC": "laminate", "S4": "laminate4", "SW": "sandwich",
             "SP": SP_HOLD}
# The built stages whose recipes give the geometry, by their tokens (build, plates, X, Y, Z support). A block
# bar (B) stands where the pad was, so its geometry is the pads' (P) with the bar added by the model.
STAGE_CODES = {"starter": ("P", "24", "A", "A", "A"), "metal": ("M", "24", "A", "A", "A"),
               "spaced": ("M", "24", "P", "P", "P"), "metal12": ("M", "12", "A", "A", "A"),
               "spaced12": ("M", "12", "P", "P", "P"), "steel": ("M", "24", "S", "S", "S"),
               "steelz": ("M", "24", "P", "P", "S"), "steel12": ("M", "12", "S", "S", "S"),
               "steelz12": ("M", "12", "P", "P", "S"), "zbar": ("M", "24", "P", "P", "Z"),
               "zbar12": ("M", "12", "P", "P", "Z")}
# With the X plate, everything the bridge front carries moves XPLATE["t"] forward (-Y), as x_plate.py moves it:
# the X rails, blocks, pads or bars and the X drive (names starting "X "), the Z axis ("Z ") and these. The frame,
# the Y axis and the table stay. Checked against the eight built X1 option recipes (check_codes.py).
HEAD_BODIES = ("Metal X saddle", "Ply X saddle", "Spindle plate", "Ply spindle plate", "Spindle plate front lamination",
               "Spindle plate rear lamination", "Metal spindle clamp", "Water cooled spindle", "Gauge tool",
               "ER20 nose envelope")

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


def support_axis(name):
    """The axis whose rail support a body belongs to: its rails, lands, guide blocks and (Z) block bars; else None."""
    for a in "XYZ":
        if name in (f"{a} rail -1", f"{a} rail 1", f"{a} land -1", f"{a} land 1"):
            return a
        if name.startswith(f"{a} block ") and name.count(" ") == 3 and "spacer" not in name and " bar " not in name:
            return a
    if name in ("Z block bar -55", "Z block bar 55"):
        return "Z"
    return None


@lru_cache(maxsize=None)
def geometry(build, plates, x, y, z):
    """Body boxes for any choice of X, Y and Z support, composed from the built stages' recipes.

    The base is the built stage of the same build and plates that matches the most supports (a built
    combination is its own stage, unchanged). Each axis whose support differs takes its rails, lands, blocks
    (and Z bars) from a built stage with that support on the same plates; the Y support from one with that
    support on either plates. check_codes.py shows that nothing else the model reads differs between stages
    of the same plates, that the X and Z support bodies depend only on the plates and that support, and the Y
    support bodies only on that support. Returns (boxes, {"base": stage, axis: stage, ...})."""
    geo = {"B": "P"}                  # a block bar stands where the pad was; the model adds the bar
    want = (build, plates, geo.get(x, x), geo.get(y, y), z)
    same = [s for s, c in STAGE_CODES.items() if c[:2] == want[:2]]
    if not same:
        raise ValueError(("no built stage with this build and plates", want[:2]))
    base = max(same, key=lambda s: sum(a == b for a, b in zip(STAGE_CODES[s][2:], want[2:])))
    out = dict(boxes(base))
    src = {"base": base}
    for i, a in enumerate("XYZ"):
        if STAGE_CODES[base][2 + i] == want[2 + i]:
            continue
        pool = [s for s, c in STAGE_CODES.items() if (c[0] == build or build == "P") and c[2 + i] == want[2 + i]
                and (a == "Y" or c[1] == plates)]       # P borrows the M stages' supports (stream 4: proven equal)
        pool.sort(key=lambda s: STAGE_CODES[s][1] != plates)
        if not pool:
            raise ValueError(("no built stage with this support", a, want))
        b = boxes(pool[0])
        out = {n: v for n, v in out.items() if support_axis(n) != a}
        out.update({n: v for n, v in b.items() if support_axis(n) == a})
        src[a] = pool[0]
    return out, src


def head_moved(b, dy):
    """The boxes with every body the bridge front carries (HEAD_BODIES and names starting "X " or "Z ") moved dy in Y."""
    out = {}
    for n, (lo, hi) in b.items():
        if n.startswith(("X ", "Z ")) or n in HEAD_BODIES:
            lo = [lo[0], lo[1] + dy, lo[2]]; hi = [hi[0], hi[1] + dy, hi[2]]
        out[n] = (lo, hi)
    return out


class NotModelled(ValueError):
    """A valid configuration code that this model cannot represent yet: args = (what the model lacks, code)."""


def parse_code(code):
    """Configuration code -> {axis: token}, every token checked against CODE_VALUES."""
    t = code.split("-")
    if len(t) != len(CODE_AXES):
        raise ValueError(("a configuration code has 9 tokens", code))
    c = dict(zip(CODE_AXES, t))
    bad = [a for a in CODE_AXES if c[a] not in CODE_VALUES[a]]
    if bad:
        raise ValueError(("unknown tokens", code, bad))
    return c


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


# EPDM pads between the frame and the stand top (opt-in, Build.pad; compare-2026-12-11-epdm-pad.md). Gent's
# shape-factor rule Ec = E0 (1 + 2 k S^2), in series with the bulk modulus K (1/Ec' = 1/Ec + 1/K); G = E0/3 in
# shear. E0, k and K by hardness from Lindley's table (Engineering Design with Natural Rubber, MRPRA; reproduced
# in Gent, Engineering with Rubber), Shore A taken as IRHD and EPDM as natural rubber of the same hardness.
PAD_RUBBER = {60: dict(E0=4.45, k=0.57, K=1150.0), 70: dict(E0=7.35, k=0.53, K=1270.0)}
PAD_PORTS = (6, 27.0)       # socket ports in each tie's bottom wall (foundation/bench-access.csv): the pad is cut there
RHS_RO = 2.0                # RHS outer corner radius / wall (EN 10219-2, t <= 6): the corners do not bear


def wall_on_pad(D, kf, span):
    """Bearing width of a wall `span` wide between two side walls, flexural rigidity D (N mm), on a pad of
    foundation modulus kf (N/mm^3): the force per mm of wall length to press both edges 1 mm into the pad
    (edges pinned, the span a Hermite beam on a Winkler foundation), over kf."""
    n = 40; le = span/n
    K = np.zeros((2*n + 2, 2*n + 2))
    kb = D/le**3*np.array([[12, 6*le, -12, 6*le], [6*le, 4*le**2, -6*le, 2*le**2],
                           [-12, -6*le, 12, -6*le], [6*le, 2*le**2, -6*le, 4*le**2]])
    kw = kf*le/420*np.array([[156, 22*le, 54, -13*le], [22*le, 4*le**2, 13*le, -3*le**2],
                             [54, 13*le, 156, -22*le], [-13*le, -3*le**2, -22*le, 4*le**2]])
    for e in range(n):
        K[2*e:2*e + 4, 2*e:2*e + 4] += kb + kw
    u = np.zeros(2*n + 2); u[0] = u[-2] = 1.0
    free = [i for i in range(2*n + 2) if i not in (0, 2*n)]
    u[free] = np.linalg.solve(K[np.ix_(free, free)], -K[np.ix_(free, [0, 2*n])]@u[[0, 2*n]])
    return (K@u)[[0, 2*n]].sum()/kf


def pad_strip(t, shore, width, length, wall, backed, holes=(0, 0.0)):
    """A pad t mm thick, Shore `shore` A, under a steel tube bottom `width` x `length`: (vertical, shear)
    stiffness per mm of length (N/mm per mm) and the bearing width. The rounded corners do not bear. backed
    (grout in the tube, or a plate): the flat bears whole. Else the flat spans between the side walls and only
    a strip near each bears; S follows that width, so width and S are iterated. Shear acts on the whole flat."""
    r = PAD_RUBBER[shore]
    flat = width - 2*RHS_RO*wall
    hole_a = holes[0]*pi*holes[1]**2/4
    ks = r["E0"]/3*(flat*length - hole_a)/t/length
    ec = lambda S: 1/(1/(r["E0"]*(1 + 2*r["k"]*S**2)) + 1/r["K"])
    if backed:
        S = (flat*length - hole_a)/(t*(2*(flat + length) + holes[0]*pi*holes[1]))
        return ec(S)*(flat*length - hole_a)/t/length, ks, flat
    D = STEEL["E"]*wall**3/(12*(1 - NU**2))
    b = flat
    for _ in range(40):
        b = min(flat, wall_on_pad(D, ec(b/2/(2*t))/t, flat))   # two long strips, b/2 wide, one at each side wall
    return ec(b/2/(2*t))*b/t, ks, b


# ----------------------------------------------------------------------------- the build
class Build:
    """Geometry of one stage, or of any combination of supports, at the neutral pose, read from the recipes."""

    def __init__(self, stage, wall_t=5.0, grout=(), bed=None, ysheet=False, blockbars=False, xplate=False,
                 xbars=None, ybars=None, code=None, deck=None, xangle=None, pad=None):
        """stage: a built stage's name (its recipe gives the geometry), or the tokens (build, plates, X, Y, Z
        support) of a configuration code, the geometry composed per axis (geometry()); Build.from_code(code) makes
        one from a whole code. bed: None (as drawn), "sandwich", "laminate", "laminate2", "laminate4", or the
        one-piece plate's holds "plate0", "plate2" or "plate4" (PLATE, model only); ysheet:
        a 6 mm steel sheet over the three Y tubes under the Y rails and screw supports; blockbars: a steel bar
        joining the blocks on each X and Y rail (xbars, ybars: on one axis only; each defaults to blockbars);
        xplate: a 6 mm steel plate on the bridge front wall under the X rails, the head 6 mm forward on it (the
        owner's options, BED, LAMINATE, YSHEET, BLOCK_BAR, XPLATE). With Y block bars under the laminate (SC) or the
        sandwich (SW) the bars are stream 2's (CROSSBAR_SHIFT, RISER). deck: the plywood deck (bed DK) in place of the
        slats; None means the deck on the starter and the slats on metal. On metal the deck stands on the aluminium
        bearers (stream 3); on the starter the metal table (SL) or a steel bed replaces its plywood table (stream 4).
        The head's material follows the build (head_metal), the table's the bed (ply_bearers, deck). pad: None (the
        frame straight on the stand, as drawn) or (t mm, Shore A 60 or 70[, "limiters"]): an EPDM pad under every
        tie and column keeper, in series with the stand's springs (pad_strip); "limiters": steel spacers under the
        four strap-clamp noses (ties 3 and 4 ends) carry those contacts, the pad stays under the rest."""
        self.pad = pad
        xbars = blockbars if xbars is None else xbars
        ybars = blockbars if ybars is None else ybars
        if isinstance(stage, str):
            b = boxes(stage)
            tokens = STAGE_CODES.get(stage)
            self.sources = {"base": stage}
        else:
            tokens = tuple(stage)
            b, self.sources = geometry(*tokens)
            stage = "-".join(tokens)
        self.stage = stage
        self.code = code
        self.tokens = tokens
        self.bed = bed
        self.blockbars = xbars and ybars
        self.xbars, self.ybars = bool(xbars), bool(ybars)
        self.xplate = xplate
        self.xangle = xangle    # (leg, t) mm: one equal angle under the bridge for the four steel seats; None as drawn
        self.ysheet = ysheet
        self.t = wall_t
        self.grout = frozenset(grout)
        if tokens:          # land material per axis: steel under S, aluminium under A
            self.land_mats = {a: STEEL if tokens[2 + i] == "S" else ALU for i, a in enumerate("XYZ")}
            self.metal, self.thin = tokens[0] == "M", tokens[1] == "12"
        else:               # a recipe outside STAGE_CODES: the rule before 10 Dec 2026, one material from the name
            self.land_mats = {a: STEEL if stage.startswith("steel") else ALU for a in "XYZ"}
            self.metal, self.thin = stage != "starter", stage.endswith("12")
        self.land_mat = self.land_mats["Z"]
        self.xbar_len = BLOCK_BAR["x_len"] if self.thin else BLOCK_BAR["x_len24"]
        self.head_metal = self.metal              # aluminium saddle and spindle plate, else plywood
        self.deck = (not self.metal) if deck is None else bool(deck)
        self.ply_bearers = self.deck and not self.metal       # the starter's own table
        # stream 4: the Z bar screw rows on the plywood plate (Z 545, 590, 615; the clamp feet pass at 520 and 570)
        self.zbar_rows = (561.0, 586.0, 611.0) if self.head_metal else (545.0, 590.0, 615.0)
        if not self.metal and not self.ply_bearers:   # starter with SL or a steel bed: the metal table (starter_table)
            b = {n: v for n, v in b.items() if n not in PLY_TABLE}
            b.update({n: v for n, v in boxes("metal").items() if n in METAL_TABLE})
            self.sources = dict(self.sources, table="metal")
        if xplate:          # the head 6 mm forward on the plate (x_plate.py)
            b = head_moved(b, -XPLATE["t"])
        self.b = b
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
        if not self.ply_bearers:
            g["bearers"] = [b[k] for k in ("Metal bearer -100", "Metal bearer 100 L", "Metal bearer 100 R")]
            g["slats"] = [b[k] for k in ("Left fixture slat", "Centre fixture slat", "Right fixture slat")]
            g["deck"] = None
            if self.deck:   # stream 3: an 18 mm plywood deck over the slats' outline, gaps closed (metal_deck.py)
                s = g["slats"]
                g["deck"] = ([min(p[0][k] for p in s) for k in range(3)], [max(p[1][k] for p in s) for k in range(3)])
                g["slats"] = None
        else:
            g["bearers"] = [b[k] for k in ("Y ply bearer -100", "Y ply bearer 100 L", "Y ply bearer 100 R")]
            g["slats"] = None
            g["deck"] = b["Stage3TablePlywoodDeck"]
        self.g = g
        self.spy = centre(g["spindle"])[1]       # spindle axis Y: where the work block is centred
        top = g["slats"] or [g["deck"]]           # table ends, table Y at TableY 0: the slats, the deck or the bed
        self.table_ends = BED["y"] if bed else (min(p[0][1] for p in top), max(p[1][1] for p in top))
        self.materials()

    @classmethod
    def from_code(cls, code, wall_t=5.0, xangle=None, pad=None):
        """The build of a configuration code, e.g. "M-12-B-B-Z-G1-SL-Y1-X1": X, Y and Z support each chosen on
        its own (A aluminium land, S steel land, P steel pad, B block bar on X or Y, Z bar on Z), 12 or 24 mm
        plates, the bed, the grout fill and the Y and X plates. Since phase D2 (10 Dec 2026) every code is modelled:
        steel beds on Y lands (stream 1), Y bars under SC and SW (stream 2), the deck on metal (stream 3) and the
        starter with every option (stream 4: its plywood head, the supports of the M-24 stages). Only the starter on
        12 mm plates (impossible) raises NotModelled."""
        c = parse_code(code)
        if c["build"] == "P" and c["plates"] == "12":
            raise NotModelled("the plywood starter on 12 mm plates (impossible)", code)
        from run_stiffness import GROUT          # here, not at the top: run_stiffness imports this module
        return cls((c["build"], c["plates"], c["x"], c["y"], c["z"]), wall_t=wall_t,
                   grout=GROUT[int(c["grout"][1:])][0], bed=BED_CODES[c["bed"]], ysheet=c["yplate"] == "Y1",
                   xplate=c["xplate"] == "X1", xbars=c["x"] == "B", ybars=c["y"] == "B", code=code,
                   deck=c["bed"] == "DK", xangle=xangle, pad=pad)

    def materials(self):
        self.plate_mat = "alu" if self.head_metal else "ply"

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

    def stand_spring(self, a, gnd, pad=None):
        """The stand's spring from a frame contact node to the ground. pad: (vertical, shear) stiffness of the
        EPDM pad's share at this contact, in series (Build.pad); None: steel on the stand."""
        kh, kv = self.stand*STAND["horizontal"], self.stand*STAND["vertical"]
        if pad:
            kh, kv = 1/(1/kh + 1/pad[1]), 1/(1/kv + 1/pad[0])
        self.m.spring(a, gnd, [kh, kh, kv, 0, 0, 0], "Stand")

    def pad_share(self, name, lo, hi, x=None):
        """The pad's (vertical, shear) stiffness at the contact of tie `name` at joist x (its length to midway to
        the next joists, or to its ends), or under a column keeper (x None); None without a pad or on a limiter."""
        B = self.B
        if not B.pad:
            return None
        t, shore = B.pad[0], B.pad[1]
        backed = name in B.grout
        if x is None:                                    # the column on its keeper: grout-backed, else its walls
            (kx0, ky0, _), (kx1, ky1, _) = B.b[name.replace("Column", "Foundation") + " bent steel keeper"]
            w, L = sorted((kx1 - kx0, ky1 - ky0))
            kv, ks, _ = pad_strip(t, shore, w + 2*RHS_RO*B.t if backed else w, L, B.t, backed)
            return kv*L, ks*L
        js = [j for j in JOISTS if lo[0] <= j <= hi[0]]
        if len(B.pad) > 2 and B.pad[2] == "limiters" and name in ("Base tie 3", "Base tie 4") and abs(x) == max(map(abs, js)):
            return None
        i = js.index(x)
        trib = (js[i + 1] - x)/2 if i + 1 < len(js) else hi[0] - x
        trib += (x - js[i - 1])/2 if i else x - lo[0]
        kv, ks, _ = pad_strip(t, shore, hi[1] - lo[1], hi[0] - lo[0], B.t, backed, PAD_PORTS)
        return kv*trib, ks*trib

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
                    self.stand_spring(foot, gnd, self.pad_share(name, lo, hi, x))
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
            self.stand_spring(col[c[0][2]], gnd, self.pad_share(name, None, None))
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
                               "X plate", cut_x=XPLATE.get("joint"))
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
        if B.xangle:        # opt-in, in no code (compare-2026-12-11-x-angle.md): one equal angle (leg, t) the bridge's
            # whole length in place of the four steel seats, heel in the bridge's rear bottom corner (one leg under the
            # bridge, one down the columns' front faces), bonded and screwed: composite with the bridge at every station
            xa_l, xa_t = B.xangle
            xa_e = (xa_l*xa_l + xa_l*xa_t - xa_t*xa_t)/(2*(2*xa_l - xa_t))       # centroid from each leg's outer face
            xa_i = xa_t*(xa_l - xa_e)**3/3 + xa_l*xa_e**3/3 - (xa_l - xa_t)*(xa_e - xa_t)**3/3
            xa_sec = dict(A=xa_t*(2*xa_l - xa_t), Iy=xa_i, Iz=xa_i, J=(2*xa_l - xa_t)*xa_t**3/3,
                          Asy=xa_l*xa_t, Asz=xa_l*xa_t)
            xa = {x: m.node((x, by1 - xa_e, bz0 - xa_e), "X angle") for x in xs}
            for x in xs:
                m.rigid(bridge[x], xa[x])
            for p, q in zip(xs, xs[1:]):
                m.beam(xa[p], xa[q], xa_sec, STEEL, "X angle", up=(0, 1, 0))

    def rail_section(self, land, along):
        """Steel-equivalent section of a rail with or without its 16 mm land (aluminium or steel)."""
        lm = self.B.land_mats[along]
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

    def vgrid(self, label, xs, zs, z_ext, y, t, mat, group, cut_x=None):
        """Vertical plate facing Y as a grillage: strips along X and along Z, each with half the mass. cut_x: a
        butt joint there, the strips along X not joined across it (between the stations either side)."""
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
                if cut_x is not None and a < cut_x <= b:
                    m.mass(nodes[(a, z)], mat["rho"]/2*bz[j]*t*(b - a)/2)       # the strip's mass, not its stiffness
                    m.mass(nodes[(b, z)], mat["rho"]/2*bz[j]*t*(b - a)/2)
                    continue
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
        mat = ALU if B.head_metal else self.ply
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
            on_ply = not B.head_metal and not land      # stream 4: the rail straight on the plywood saddle
            for z, L in zip(zs, tributary(zs, zs[0], zs[-1])):
                rn[z] = m.node((hx + x, centre(r)[1], z), "Z rail")
                if not on_ply:
                    m.rigid(self.saddle[(xl, z)], rn[z])
                    continue
                w = r[1][0] - r[0][0]               # rail foot on the plywood, through-bolted (PLY_BEARING)
                kn = PLY_BEARING*self.ply["E"]/st
                p = m.node(tuple(m.xyz[rn[z]]), "saddle face"); m.rigid(self.saddle[(xl, z)], p)
                m.spring(p, rn[z], [BIG*L/30, kn*w*L, BIG*L/30, kn*w**3/12*L, 0, 0], "Z rails on plywood",
                         frame=[(0, 0, 1), (0, 1, 0), (1, 0, 0)])
            sec = dict(A=RAIL["A"], Iz=RAIL["I_height"], Iy=RAIL["I_width"], J=RAIL["J"], Asy=.6*RAIL["A"], Asz=.6*RAIL["A"])
            for a, b in zip(zs, zs[1:]):
                m.beam(rn[a], rn[b], sec, STEEL, "Z rails and lands", up=(0, 1, 0))
            if land:
                ln = {}
                for z in zs:
                    ln[z] = m.node((hx + x, centre(land)[1], z), "Z land"); m.rigid(self.saddle[(xl, z)], ln[z])
                s = rect(land[1][1] - land[0][1], land[1][0] - land[0][0])
                for a, b in zip(zs, zs[1:]):
                    m.beam(ln[a], ln[b], s, B.land_mats["Z"], "Z rails and lands", up=(0, 1, 0))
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
        if B.xbars:              # one steel bar across both X blocks of each rail, bonded and screwed
            half = B.xbar_len/2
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
            pk += [bar[0][2] + lz, bar[1][2] + lz] + [z + lz for z in B.zbar_rows]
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
            rows = [z + lz for z in (493.0, 529.0) + B.zbar_rows + (643.0, 679.0)]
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
        bearer_mat = self.ply if B.ply_bearers else ALU
        JOINTS = (-150.0, 150.0, -60.0, 60.0, 0.0)          # slat screws over the blocks and at X +/-60
        if B.deck:               # continuous deck: strips on a grid of lines about 40 mm apart; on the metal
            d = g["deck"]        # bearers (stream 3) a strip on each screw line
            deck_x = stations(d[0][0], d[1][0], list(JOINTS) if B.ply_bearers else list(DECK_SCREW_X) + [0.0],
                              40.0)[1:-1]
        bearers = []
        for bb in g["bearers"]:
            (x0, y0, z0), (x1, y1, z1) = bb
            yc, zc = (y0 + y1)/2 + ty, (z0 + z1)/2 + dz
            keys = [x for x in (deck_x if B.deck else JOINTS) if x0 - 1e-6 <= x <= x1 + 1e-6]
            xs = stations(x0, x1, keys, 30.0)
            bn = {x: m.node((x, yc, zc), "bearer") for x in xs}
            sec = rect(z1 - z0, y1 - y0)
            for a, b in zip(xs, xs[1:]):
                m.beam(bn[a], bn[b], sec, bearer_mat, "Bearers", up=(0, 0, 1))
            bearers.append(dict(y=yc, z=zc, top=z1 + dz, nodes=bn, x0=x0, x1=x1))
        ybars = {}
        if B.ybars:              # one steel bar on both Y blocks of each rail, the length of the slats less
            top = g["slats"] or [g["deck"]]                                      # 5 mm at each end
            s_lo = min(p[0][1] for p in top) + BLOCK_BAR["end"] + ty
            s_hi = max(p[1][1] for p in top) - BLOCK_BAR["end"] + ty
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
            if B.ybars:
                wn = ybars[round(cx, 3)]
                carriage = wn[self.nearest(list(wn), y)]
            else:
                carriage = bear["nodes"][self.nearest(list(bear["nodes"]), cx)]
            self.block(beam["rail"][ry], carriage,
                       (cx, y, beam["top"]), [(0, 1, 0), (0, 0, 1), (1, 0, 0)], "Y blocks")
        # slats (metal) or the continuous deck (starter)
        ysp = self.spindle_y
        y_nut = g["Ynut"][1] + ty
        if not B.deck:
            pieces = g["slats"]
        else:                    # continuous deck: strips on a grid of lines about 40 mm apart
            xl = deck_x
            bw = tributary(xl, d[0][0], d[1][0])
            pieces = [((x - w/2, d[0][1], d[0][2]), (x + w/2, d[1][1], d[1][2])) for x, w in zip(xl, bw)]
        lines = []
        slat_mat = self.ply if B.deck else ALU
        for (x0, y0, z0), (x1, y1, z1) in pieces:
            xc, zc = (x0 + x1)/2, (z0 + z1)/2 + dz
            keys = [br["y"] for br in bearers] + [ysp, ysp - WORK/2, ysp + WORK/2, y_nut]
            ys = stations(y0 + ty, y1 + ty, keys, 30.0)
            sn = {y: m.node((xc, y, zc), "slat") for y in ys}
            sec = rect(z1 - z0, x1 - x0)
            J = None if not B.deck else (x1 - x0)*(z1 - z0)**3/6/(1 - slat_mat["nu"])
            for a, b in zip(ys, ys[1:]):
                m.beam(sn[a], sn[b], sec, slat_mat, "Slats or deck", up=(0, 0, 1), J=J,
                       rho=slat_mat["rho"] if not B.deck else slat_mat["rho"]/2)
            lines.append(dict(x=xc, x0=x0, x1=x1, z=zc, nodes=sn, ys=ys))
        if B.deck:               # continuous deck: transverse members join the three strips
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
                # starter deck is bonded to the bearers along their length; the deck on the metal bearers is
                # screwed to them on the DECK_SCREW_X lines only (stream 3, its nominal "screwed" joint)
                xs = [x for x in br["nodes"] if line["x0"] - 1e-6 <= x <= line["x1"] + 1e-6
                      and (x in JOINTS if not B.deck else abs(x - line["x"]) < 1e-6 and
                           (B.ply_bearers or min(abs(line["x"] - k) for k in DECK_SCREW_X) < 1e-6))]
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
        along Y the length of the bed less 5 mm at each end (LAMINATE["along"]), bonded and screwed to it.
        plate0, plate2, plate4: the one-piece 15 mm plate (PLATE) on the blocks, or on two or four of those bars."""
        B, m, g = self.B, self.m, self.B.g
        ty, hx = self.ty, self.hx
        ysp = self.spindle_y
        y_nut = g["Ynut"][1] + ty
        rows = sorted({round(centre(k)[1], 3) for k in g["yblocks"]})
        (bx0, bx1), (by0, by1) = BED["x"], BED["y"]
        on_seats = B.bed == "plate0"                      # the one-piece plate straight on the blocks (PLATE)
        z0 = BED["pad_top"] + (0.0 if on_seats else BED["riser"]) + dz      # underside of the bed, where the slats' was
        keys = [r + ty for r in rows] + [ysp, ysp - WORK/2, ysp + WORK/2, y_nut, BED["relief"][1] + ty,
                by0 + BLOCK_BAR["end"] + ty, by1 - BLOCK_BAR["end"] + ty]
        if on_seats:
            keys += [r + ty + d for r in rows for d in (-RISER["l"]/2, RISER["l"]/2)]
        sc_bars = B.ybars and B.bed == "laminate"         # stream 2: SC on Y bars, the crossbars moved out
        sh = CROSSBAR_SHIFT if sc_bars else 0.0
        bearers = [((x0, y0 + (sh if y0 + y1 > 0 else -sh), zb0), (x1, y1 + (sh if y0 + y1 > 0 else -sh), zb1))
                   for (x0, y0, zb0), (x1, y1, zb1) in g["bearers"]] if sc_bars else g["bearers"]
        bar_y = (rows[0] - RISER["l"]/2 - sh, rows[-1] + RISER["l"]/2 + sh)   # stream 2 Y bars, table Y
        if sc_bars:
            keys += [bar_y[0] + ty, bar_y[1] + ty] + [(b0[1] + b1[1])/2 + ty for b0, b1 in bearers] + \
                    [r + ty + d for r in rows for d in (-RISER["l"]/2, RISER["l"]/2)]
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
            one = B.bed in PLATE["along"]                 # the one-piece plate (PLATE), else the laminate
            along = (PLATE if one else LAMINATE)["along"].get(B.bed, ())
            if on_seats and B.ybars:                      # on the Y block bars: they are its bars
                along = PLATE["along"]["plate2"]
            xs = sorted({bx0, bx1, -197.5, 197.5, -175.0, 175.0, -150.0, 150.0, -125.0, 125.0, -100.0, 100.0,
                         -75.0, 75.0, -60.0, 60.0, -45.0, 45.0, -20.0, 0.0, 20.0}
                        | {x + d for x in along for d in (-BLOCK_BAR["w"]/2, 0.0, BLOCK_BAR["w"]/2)}
                        | ({c*150.0 + d for c in (-1, 1) for d in (-RISER["w"]/2, RISER["w"]/2)}
                           if sc_bars or on_seats else set()))
            t = PLATE["t"] if one else LAMINATE["t"]
            mat = STEEL
            if one:                                       # the hole grid (PLATE)
                f = pi/4*PLATE["hole_d"]**2/PLATE["pitch"]**2
                mat = dict(STEEL, E=STEEL["E"]*(1 - 3*f), G=STEEL["G"]*(1 - 3*f), rho=STEEL["rho"]*(1 - f))
            plate = self.hgrid("bed plate", xs, ys, z0 + t/2, t, mat, "Bed")
            # bars along Y, bonded and screwed under the plate, 5 mm short of each end; on the block
            # bars (blockbars) the bars over the blocks stand on them, the two bonded into one 32 mm bar
            ys_b = [y for y in ys if by0 + BLOCK_BAR["end"] + ty - 1e-6 <= y <= by1 - BLOCK_BAR["end"] + ty + 1e-6]
            for xc in along:
                on_blocks = abs(abs(xc) - 150.0) < 1.0
                depth = (0.0 if on_seats else BED["riser"]) + (BLOCK_BAR["t"] if B.ybars and on_blocks else 0.0)
                wn = {y: m.node((xc, y, z0 - depth/2), "bed bar") for y in ys_b}
                for a, b in zip(ys_b, ys_b[1:]):
                    m.beam(wn[a], wn[b], rect(depth, BLOCK_BAR["w"]), STEEL, "Bed bars", up=(0, 0, 1))
                for y in ys_b:
                    for x in (xc - BLOCK_BAR["w"]/2, xc, xc + BLOCK_BAR["w"]/2):
                        m.rigid(wn[y], plate[(x, y)])
                if on_blocks:                             # on the rail's two Y blocks
                    for r in rows:
                        supports[(xc, r + ty)] = wn[self.nearest(ys_b, r + ty)]
            if on_seats and not along:                    # each block screwed under the plate: rigid over its top
                for cx in (-150.0, 150.0):
                    for r in rows:
                        n = m.node((cx, r + ty, z0), "bed seat")
                        for (x, y), q in plate.items():
                            if abs(x - cx) <= RISER["w"]/2 + 1e-6 and abs(y - r - ty) <= RISER["l"]/2 + 1e-6:
                                m.rigid(n, q)
                        supports[(cx, r + ty)] = n
            crossing = []
            for (x0, y0, zb0), (x1, y1, zb1) in ([] if along or one else bearers):   # steel where the aluminium were
                yc = (y0 + y1)/2 + ty
                yk = self.nearest(ys, yc)
                bxs = [x for x in xs if x0 - 1e-6 <= x <= x1 + 1e-6]
                bn = {x: m.node((x, yc, (zb0 + zb1)/2 + dz), "bearer") for x in bxs}
                for a, b in zip(bxs, bxs[1:]):
                    m.beam(bn[a], bn[b], rect(zb1 - zb0, y1 - y0), STEEL, "Bearers", up=(0, 0, 1))
                for x in bxs:                             # screwed to the plate along its length
                    q = m.node((x, yc, z0), "bed foot"); m.rigid(plate[(x, yk)], q)
                    m.spring(q, bn[x], [BIG, BIG, BIG, BIGR, BIGR, BIGR], "Bed to bearer screws")
                crossing.append((yc, bn))
                for r in rows:
                    if abs(r + ty - yc) < 1.0 and not sc_bars:
                        for x in (-150.0, 150.0):
                            if x in bn:
                                supports[(x, r + ty)] = bn[x]
            if sc_bars:          # stream 2: the crossbars screwed to the bar ends, risers on the blocks
                riser_kg = RISER["w"]*RISER["l"]*RISER["t"]*STEEL["rho"]
                for cx in (-150.0, 150.0):
                    yb, wn = self.ybar(cx, ys, bar_y, dz)
                    for yc, bn in crossing:                    # two M5 x 25 at each crossing
                        if cx in bn and bar_y[0] + ty - 1e-6 <= yc <= bar_y[1] + ty + 1e-6:
                            q = m.node((cx, yc, BED["pad_top"] + dz), "bar top"); m.rigid(wn[self.nearest(yb, yc)], q)
                            m.spring(q, bn[cx], [BIG, BIG, BIG, BIGR, BIGR, BIGR], "Crossbar to Y bar screws")
                    for r in rows:                             # rigid riser; the plate bears on its top (Z only)
                        n = wn[self.nearest(yb, r + ty)]
                        supports[(cx, r + ty)] = n
                        rn = m.node((cx, r + ty, z0 - RISER["t"]/2), "riser"); m.rigid(n, rn)
                        m.mass(rn, riser_kg)
                        for y in ys:
                            if abs(y - (r + ty)) <= RISER["l"]/2 + 1e-6:
                                for d in (RISER["w"]/2, 0.0, -RISER["w"]/2):
                                    q = m.node((cx + d, y, z0), "riser top"); m.rigid(rn, q)
                                    m.spring(q, plate[(cx + d, y)], [0.0, 0.0, BIG, 0.0, 0.0, 0.0], "Plate on risers")
            surface, nut_plate = plate, plate
            riser = 0.0
        sw_bars = {}
        for k in g["yblocks"]:
            cx, cy, cz = centre(k)
            y = cy + ty
            beam = min(beams, key=lambda bm: abs(bm["x"] - cx))
            key = min(supports, key=lambda s: abs(s[0] - cx) + abs(s[1] - y))
            ry = self.nearest(list(beam["rail"]), y)
            carriage = supports[key]
            if B.ybars and B.bed == "sandwich":       # stream 2: the riser on the bar, rigid as the pad was
                side = -150.0 if key[0] < 0 else 150.0
                if side not in sw_bars:
                    sw_bars[side] = self.ybar(side, [r + ty for r in rows], bar_y, dz)
                yb, wn = sw_bars[side]
                carriage = wn[self.nearest(yb, y)]
                if carriage not in m.master:
                    m.rigid(supports[key], carriage)
            self.block(beam["rail"][ry], carriage, (cx, y, beam["top"]), [(0, 1, 0), (0, 0, 1), (1, 0, 0)],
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

    def ybar(self, cx, keys, bar_y, dz):
        """Stream 2: one 44 x 16 Y block bar at X cx from table Y bar_y[0] to bar_y[1], in the pads' layer (Z 230 to
        246), with nodes at the stations (25 mm apart at most) and at the keys inside it."""
        m, ty = self.m, self.ty
        lo, hi = bar_y[0] + ty, bar_y[1] + ty
        yb = stations(lo, hi, [k for k in keys if lo < k < hi], 25.0)
        zb = BED["pad_top"] - BLOCK_BAR["t"]/2 + dz
        wn = {y: m.node((cx, y, zb), "Y bar") for y in yb}
        for a, b in zip(yb, yb[1:]):
            m.beam(wn[a], wn[b], rect(BLOCK_BAR["t"], BLOCK_BAR["w"]), STEEL, "Y bars", up=(0, 0, 1))
        return yb, wn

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
        on_plate = B.xplate and XPLATE["x"][0] - 1e-6 <= (mx0 + mx1)/2 <= XPLATE["x"][1] + 1e-6
        kn, ka, kx = wall_patch((bz1 - bz0) - B.t, (by1 - by0) - B.t, B.t,
                                round((mz0 + mz1)/2 - (bz0 + B.t/2), 3), round(mz1 - mz0, 3), round(mx1 - mx0, 3),
                                "Bridge" in B.grout,     # on the X plate: plate and wall, not bonded, as the rails
                                (XPLATE["t"]**3 + B.t**3)**(1/3) if on_plate else None)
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
        Q = m.solve(F)          # fe.SOLVER: sparse LU (scipy) or dense (numpy)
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
