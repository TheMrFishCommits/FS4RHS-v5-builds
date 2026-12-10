"""The frame filled with structural grout after the machine is built (CHANGES-v5.md, change 38).

    python grout/build_grout.py            # write frame-grout.json and grout-volumes.csv
    python grout/build_grout.py --export   # and frame-grout.sc / frame-grout.step (SolidCraft CLI)

One frame document holds the ten tubes and one grout core per tube, each its own component, so
that the four fill options asked for on 9 December 2026 are sets of components:

    option 1  bridge and columns                                   (tier A)
    option 2  + the three long base tubes: Y beams L and R, spine  (tiers A, B)
    option 3  + base ties 3 and 4, which clamp the columns         (tiers A, C)
    option 4  every tube                                           (tiers A, B, C, D)

The tubes come from metal.json (the frame is the same in every build). Each core fills its tube
to the inside of the walls, rounded at the inside corner radius, less 0.05 mm all round so that
no face is shared. Inside each core:
- every M12 bolt that crosses the tube keeps a 22 mm sleeve (a plastic tube fitted over the bolt
  before the pour) so that the bolt can still be withdrawn, and every 27 mm socket port under a
  tie keeps its socket path to the bolt above it;
- every screw tip that enters the tube (rail screws, BF12 and MBA12 feet, seat, holders, setter,
  chain tray) has a 10 x 12 mm cap void, a push-on cap or a wax plug fitted before the pour, so
  that the screw can still be taken out.
Ports: a 20 mm fill hole and an 8 mm vent hole in the top of the bridge, the Y beams and the
spine, plugged after the pour; the columns fill from their open tops (chain tray off); the ties
fill through a temporary dam on one end and vent through the dam on the other. Temporary 3 mm
dams close every open tube end during the pour.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from math import pi
from pathlib import Path

HERE = Path(__file__).resolve().parent
V5 = HERE.parent
sys.path[:0] = [str(V5), str(V5.parents[1])]
from verify_starter import groups, shape      # noqa: E402

CLI = Path(os.environ["LOCALAPPDATA"])/"Programs"/"SolidCraft"/"solidcraft-cli.exe"
T, R_OUT = 5.0, 12.5
R_IN = R_OUT - T
GAP = 0.05
SLEEVE, PORT_SLEEVE, CAP, CAP_DEPTH = 22.0, 27.0, 10.0, 12.0
FILL, VENT, DAM = 20.0, 8.0, 3.0
DENSITY = 2.25e-6              # kg/mm^3, hardened grout (check against the bag's data sheet)
BAG_LITRES = 11.0              # litres of grout per 20 kg bag, typical for a Class A structural grout
TIERS = {"Bridge": "A", "Column L": "A", "Column R": "A",
         "Y beam L": "B", "Y beam R": "B", "Screw spine": "B",
         "Base tie 3": "C", "Base tie 4": "C", "Base tie 1": "D", "Base tie 2": "D"}
OPTIONS = {1: "A", 2: "AB", 3: "AC", 4: "ABCD"}
OPTION_TEXT = {1: "Bridge and columns", 2: "Bridge, columns, Y beams and spine",
               3: "Bridge, columns and base ties 3 and 4", 4: "Every tube"}
COLOUR = {"A": "#d9822b", "B": "#c9b458", "C": "#8fb07a", "D": "#a3a3a3"}
# Ports in the top face (member: fill and vent positions along the tube, across position).
TOP_PORTS = {"Bridge": dict(fill=-590.0, vent=392.0, across=252.0),
             "Y beam L": dict(fill=500.0, vent=-411.0, across=-150.0),
             "Y beam R": dict(fill=500.0, vent=-411.0, across=150.0),
             "Screw spine": dict(fill=-406.0, vent=500.0, across=55.0)}


def core_name(m):
    return "Grout " + m.lower()


def tubes():
    with (V5/"rhs-cut-list.csv").open(newline="") as f:
        return {r["Member"]: dict(axis=r["Axis"], lo=[float(r[f"min {a}"]) for a in "XYZ"],
                                  hi=[float(r[f"max {a}"]) for a in "XYZ"]) for r in csv.DictReader(f)}


def box(name, lo, hi, op):
    return dict(command="solid.box", params=dict(corner=[round(v, 4) for v in lo], length=round(hi[0]-lo[0], 4),
                width=round(hi[1]-lo[1], 4), height=round(hi[2]-lo[2], 4), operation=op,
                **({"body_name": name} if op == "new" else {"targets": [name]})))


def cyl(name, base, axis, d, h, op):
    return dict(command="solid.cylinder", params=dict(base=[round(v, 4) for v in base], axis=axis, diameter=d,
                height=round(h, 4), operation=op, **({"body_name": name} if op == "new" else {"targets": [name]})))


def core(member, t):
    """Rounded-rectangle prism filling the tube's inside."""
    a = "XYZ".index(t["axis"])
    u, v = [k for k in range(3) if k != a]
    name = core_name(member)
    lo, hi = list(t["lo"]), list(t["hi"])
    ilo = [lo[k] + (T + GAP if k != a else GAP) for k in range(3)]
    ihi = [hi[k] - (T + GAP if k != a else GAP) for k in range(3)]
    r = R_IN - GAP
    out = []
    b1lo, b1hi = list(ilo), list(ihi)
    b1lo[v] += r; b1hi[v] -= r
    out.append(box(name, b1lo, b1hi, "new"))
    b2lo, b2hi = list(ilo), list(ihi)
    b2lo[u] += r; b2hi[u] -= r
    out.append(box(name, b2lo, b2hi, "join"))
    for cu in (ilo[u] + r, ihi[u] - r):
        for cv in (ilo[v] + r, ihi[v] - r):
            base = [0.0, 0.0, 0.0]
            base[a], base[u], base[v] = ilo[a], cu, cv
            out.append(cyl(name, base, t["axis"], 2*r, ihi[a] - ilo[a], "join"))
    return out


def voids(member, t, rows):
    """Sleeves round the M12 bolts and socket ports, caps over the screw tips."""
    name = core_name(member)
    out = []
    done = set()
    for row in rows:
        if row["Member"] != member:
            continue
        ax = row["Hole axis"]
        k = "XYZ".index(ax)
        p = [float(row[c]) for c in "XYZ"]
        d = float(row["Diameter mm"])
        sign = int(row["Sign into wall"])
        key = (ax, round(p[(k + 1) % 3], 1), round(p[(k + 2) % 3], 1))
        if d >= 13:                                  # M12 through bolt or a socket port
            size = PORT_SLEEVE if d > 20 else SLEEVE
            if (key, size) in done:
                continue
            done.add((key, size))
            base = list(p)
            base[k] = t["lo"][k] - 1
            out.append(cyl(name, base, ax, size, t["hi"][k] - t["lo"][k] + 2, "cut"))
        else:                                        # a screw tip
            inside = p[k] + sign*T
            base = list(p)
            base[k] = inside if sign > 0 else inside - CAP_DEPTH
            out.append(cyl(name, base, ax, CAP, CAP_DEPTH, "cut"))
    return out


def ports(member, t):
    """Fill and vent holes in the top wall, with their plugs; or dams on the open ends."""
    out = []
    a = "XYZ".index(t["axis"])
    if member in TOP_PORTS:
        tp = TOP_PORTS[member]
        top = t["hi"][2]
        for kind, d in (("fill", FILL), ("vent", VENT)):
            base = [0.0, 0.0, top - T - 1]
            base[a] = tp[kind]
            base[1 - a if a < 2 else 0] = tp["across"]
            out.append(cyl(member, base, "Z", d, T + 2, "cut"))
            plug = f"Grout {kind} plug {member.lower()}"
            out.append(cyl(plug, [base[0], base[1], top - T], "Z", d - .2, T + 2, "new"))
    if t["axis"] != "Z":                             # temporary dams on both open ends
        for end, x in (("start", t["lo"][a] - DAM), ("end", t["hi"][a])):
            lo, hi = list(t["lo"]), list(t["hi"])
            lo[a], hi[a] = x, x + DAM
            dam = f"Grout dam {member.lower()} {end}"
            out.append(box(dam, lo, hi, "new"))
            if member.startswith("Base tie"):        # ties: fill through one dam, vent through the other
                c = [(t["lo"][k] + t["hi"][k])/2 for k in range(3)]
                c[2] = t["hi"][2] - T - 12
                base = list(c)
                base[a] = x - .1
                out.append(cyl(dam, base, t["axis"], FILL if end == "start" else VENT, DAM + .2, "cut"))
    return out


def set_wall(wall):
    """Stream 6: the cores inside another wall (4 mm: outside corner R10, inside R6), as for the 5 mm default."""
    global T, R_OUT, R_IN
    T, R_OUT = float(wall), 2.5*wall
    R_IN = R_OUT - T


def build():
    T_ = tubes()
    if T == 5.0:
        machine = json.loads((V5/"metal.json").read_bytes())["commands"]
    else:                                            # stream 6: the tubes and M12 stacks at this wall
        import build_packed
        machine = build_packed.stage_commands("metal", wall=int(T))
    with (V5/"rhs-drill-map.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    cmds = [c for c in machine if c["command"] == "parameters.add"]
    names = list(TIERS)
    cmds += [c for c in machine if c["command"].startswith("solid.")
             and (c["params"].get("body_name") or (c["params"].get("targets") or [None])[0]) in names]
    for m in names:
        cmds += ports(m, T_[m])
    for m in names:
        cmds += core(m, T_[m]) + voids(m, T_[m], rows)
    cmds.append(dict(command="appearance.assign", params=dict(bodies=names, color="#41646e")))
    for tier, colour in COLOUR.items():
        cmds.append(dict(command="appearance.assign", params=dict(
            bodies=[core_name(m) for m, t in TIERS.items() if t == tier], color=colour)))
    extra = sorted({c["params"].get("body_name") for c in cmds if c["command"].startswith("solid.")
                    and c["params"].get("body_name", "").startswith(("Grout dam", "Grout fill", "Grout vent"))})
    cmds.append(dict(command="appearance.assign", params=dict(bodies=extra, color="#c23b3b")))
    return cmds, T_


def volumes(cmds):
    g = groups([c for c in cmds if c["command"].startswith("solid.")])
    out = {}
    for m in TIERS:
        ops = g[core_name(m)]
        s = shape(ops[0], (0, 0, 0))
        for op in ops[1:]:
            b = shape(op, (0, 0, 0))
            s = s + b if op["params"]["operation"] == "join" else s - b
        out[m] = s.volume()
    return out


def main(export=False, wall=5):
    set_wall(wall)
    tag = "" if wall == 5 else f"-w{wall}"
    cmds, T_ = build()
    (HERE/f"frame-grout{tag}.json").write_text(json.dumps(dict(commands=cmds), separators=(",", ":")))
    vol = volumes(cmds)
    with (HERE/f"grout-volumes{tag}.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Member", "Tier", "Options", "Grout litres", "Grout kg", "Bags of 20 kg"])
        for m, v in vol.items():
            opts = " ".join(str(o) for o, tiers in OPTIONS.items() if TIERS[m] in tiers)
            w.writerow([m, TIERS[m], opts, round(v/1e6, 2), round(v*DENSITY, 1), round(v/1e6/BAG_LITRES, 2)])
        for o, tiers in OPTIONS.items():
            v = sum(v for m, v in vol.items() if TIERS[m] in tiers)
            w.writerow([f"Option {o}: {OPTION_TEXT[o]}", tiers, o, round(v/1e6, 1), round(v*DENSITY, 0),
                        round(v/1e6/BAG_LITRES, 1)])
    for o, tiers in OPTIONS.items():
        v = sum(v for m, v in vol.items() if TIERS[m] in tiers)
        print(f"option {o}: {v/1e6:.1f} L, {v*DENSITY:.0f} kg, {v/1e6/BAG_LITRES:.1f} bags")
    if export:
        recipe = HERE/f"frame-grout{tag}.json"
        subprocess.run([str(CLI), "run", str(recipe), "--quiet", "--save", str(recipe.with_suffix(".sc")),
                        "--out", str(recipe.with_suffix(".step"))], check=True)
        print(f"wrote frame-grout{tag}.sc and frame-grout{tag}.step")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--wall", type=int, default=5, choices=(5, 4), help="RHS wall, mm (stream 6: 4 writes *-w4 files)")
    a = ap.parse_args()
    main(a.export, a.wall)
