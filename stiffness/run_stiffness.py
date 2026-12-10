"""Run the stiffness study on the v5 builds; write results.json, tables.md, summary.csv and summary.md.

    python stiffness/run_stiffness.py            # everything, about 45 minutes
    python stiffness/run_stiffness.py --quick    # centre pose only, frame empty

Part 1: every build with its frame tubes empty, at all 27 poses, with breakdowns, variants and
resonances (tables.md). Part 2: every build with each of the four grout fills of grout/README.md
as well, at the ten summary poses (summary.csv, summary.md, one row per configuration with a
comment saying exactly which version it is).

All stiffness figures are of the tool tip relative to the workpiece: equal and opposite forces at
the tip and at a rigid 100 x 100 mm workpiece clamped to the table under it, at the tip's height.
"""
import json
import sys
import time
from itertools import product
from math import pi
from pathlib import Path

import numpy as np

from machine import Assembly, Build, PARAMS, WORK, boxes, wall_patch, wall_ring

HERE = Path(__file__).resolve().parent
STAGES = ("starter", "metal", "spaced", "metal12", "spaced12", "steel", "steelz", "steel12", "steelz12", "zbar", "zbar12")
NAMES = {"starter": "Plywood starter", "metal": "Metal, lands", "spaced": "Metal, spaced",
         "metal12": "12 mm plates, lands", "spaced12": "12 mm plates, spaced",
         "steel": "Steel lands", "steelz": "Steel Z lands", "steel12": "Steel lands, 12 mm", "steelz12": "Steel Z lands, 12 mm",
         "zbar": "Z bars", "zbar12": "Z bars, 12 mm"}
COMMENTS = {
    "starter": "Plywood starter: 24 mm birch plywood saddle and spindle plate, 55 x 12 plywood bearers and one 18 mm "
               "plywood deck; 40 x 16 aluminium lands under the X, Y and Z rails; spindle clamp at its first height.",
    "metal": "Metal, lands: 200 x 24 aluminium saddle, spindle plate of two bonded 12 mm aluminium laminations, "
             "40 x 16 aluminium lands under all six rails, 50 x 16 aluminium bearers, aluminium slats, Z side jacks.",
    "spaced": "Metal, spaced: as Metal, lands, but no lands: the X, Y and Z rails sit straight on the tubes and the "
              "saddle and a 44 x 50 x 16 steel pad sits under each of the 12 guide blocks; no Z side jacks.",
    "metal12": "12 mm plates, lands: as Metal, lands, with the saddle and the spindle plate each cut from one "
               "160 x 12 aluminium bar; spindle 24 mm nearer the bridge; no Z side jacks.",
    "spaced12": "12 mm plates, spaced: as Metal, spaced, on the two 160 x 12 aluminium plates.",
    "steel": "Steel lands: as Metal, lands, with 50 x 16 steel lands (the owner's bar) under all six rails in place "
             "of the aluminium; Z lands notched at the Z BF12; no Z side jacks.",
    "steelz": "Steel Z lands: X and Y as Metal, spaced (rails on the tubes, steel pads under the 8 X and Y blocks); "
              "Z rails on 50 x 16 steel lands on the 24 mm saddle; no Z side jacks.",
    "steel12": "Steel lands, 12 mm plates: as Steel lands, on the two 160 x 12 aluminium plates.",
    "steelz12": "Steel Z lands, 12 mm plates: as Steel Z lands, on the two 160 x 12 aluminium plates.",
    "zbar": "Z bars: as Metal, spaced (X and Y rails on the tubes on steel pads, Z rails on the saddle), but each Z "
            "rail's two pads are one 44 x 200 x 16 steel bar joining its two Z blocks, screwed to the 24 mm spindle "
            "plate by the 8 block screws and 3 more between the blocks: spacer and rib.",
    "zbar12": "Z bars, 12 mm plates: as Z bars, on the two 160 x 12 aluminium plates (the bar ribs the 12 mm "
              "spindle plate)."}
FILL_A = ("Bridge", "Column L", "Column R")
GROUT = {0: ((), "Frame tubes empty"),
         1: (FILL_A, "Grout in the bridge and both columns"),
         2: (FILL_A + ("Y beam L", "Y beam R", "Screw spine"), "Grout in the bridge, columns, both Y beams and the spine"),
         3: (FILL_A + ("Base tie 3", "Base tie 4"), "Grout in the bridge, columns and base ties 3 and 4"),
         4: (FILL_A + ("Y beam L", "Y beam R", "Screw spine", "Base tie 1", "Base tie 2", "Base tie 3", "Base tie 4"),
             "Grout in every frame tube")}
# Summary poses (SUMMARY): the centre, and the nine corners, sides and middle of the table with
# the tool 108 mm above it.
HX = (-224.0, 0.0, 224.0)
TY = (-245.0, 0.0, 245.0)
LZ = (-50.0, 0.0, 50.0)
SUMMARY = [(0.0, 0.0, 0.0)] + [(x, y, 50.0) for x in HX for y in TY]
AX = "XYZ"
# Spindle cartridge (bearings and shaft) at the gauge tip, N/mm: assumed for a 2.2 kW 80 mm ER20
# water-cooled spindle; range 20-80 radial, 15-60 axial. Added in series, not in the model.
SPINDLE = dict(radial=40e3, axial=30e3)
CARBIDE_E = 600000.0
TOOLS = [("6 mm carbide, 30 mm stick-out", 6.0, 30.0),
         ("1/4 in carbide, 30 mm stick-out", 6.35, 30.0),
         ("3.175 mm carbide, 20 mm stick-out", 3.175, 20.0)]
# Indicative cutting forces (N): lateral resultant and axial. See README for the estimates.
CUTS = [("Aluminium finishing, 6 mm 3-flute, 0.2 mm radial, 12 deep", 30, 10),
        ("Aluminium adaptive roughing, 6 mm 3-flute, 0.6 mm radial, 12 deep", 140, 30),
        ("Aluminium slot, 6 mm 3-flute, 3 deep", 100, 30),
        ("Mild steel adaptive, 6 mm 4-flute, 0.3 mm radial, 6 deep", 120, 30),
        ("MDF or hardwood slot, 6 mm 2-flute, 6 deep", 50, 15),
        ("Drilling 6 mm in aluminium", 0, 300)]
PAYLOAD = 20.0      # kg of vice and workpiece on the table, for the sag case


def tool_compliance(d, L):
    return L**3/(3*CARBIDE_E*pi*d**4/64)


def stage_label(a):
    return {"bridge": "frame", "column": "frame", "X rail": "frame", "Y beam": "frame", "Y rail": "frame",
            "wall": "frame", "rail foot": "frame", "X FK": "frame", "X MBA base": "frame",
            "spine wall": "frame", "Y FK": "frame", "Y MBA base": "frame",
            "saddle": "saddle", "Z rail": "saddle", "Z land": "saddle", "X nut": "saddle", "Z FK": "saddle",
            "plate": "Z slide", "clamp": "Z slide", "spindle": "Z slide", "tool tip": "Z slide", "Z nut": "Z slide",
            "bearer": "table", "slat": "table", "workpiece": "table", "Y nut": "table", "slat foot": "table"}.get(a, a)


def modes(A, count=8, raw=False):
    """The lowest `count` resonances of an Assembly's model, each with the part that carries most of the moving
    mass and the direction the tool moves relative to the work (raw: also the unrounded frequency, hz_raw)."""
    m = A.m
    if not hasattr(m, "K"):
        A.solve()
    freq, phi = m.modes(count)
    out = []
    for k in range(count):
        u = m.expand(phi[:, k])
        ke = {}
        for n, (mass, *_) in m.lumped.items():
            root = m.roots[n]
            g = stage_label(m.label[root])
            ke[g] = ke.get(g, 0.0) + mass*float(np.dot(u[n, :3], u[n, :3]))
        tot = sum(ke.values()) or 1.0
        rel = u[A.tip, :3] - u[A.work, :3]
        part = max(ke, key=ke.get)
        direction = AX[int(np.argmax(abs(rel)))] if np.linalg.norm(rel) > 0 else "-"
        share = {g: round(v/tot, 3) for g, v in sorted(ke.items(), key=lambda kv: -kv[1]) if v/tot > .05}
        out.append(dict(hz=round(float(freq[k]), 1), moving=share, tool_dir=direction,
                        tool_share=round(float(np.linalg.norm(rel)/max(np.abs(u[:, :3]).max(), 1e-30)), 3), main=part))
        if raw:
            out[-1]["hz_raw"] = float(freq[k])
    return out


def run(quick=False, stages=STAGES):
    t0 = time.time()
    res = dict(units="stiffness N/um; compliance um per 100 N; gravity um and urad", stages={},
               poses=dict(HeadX=HX, TableY=TY, LiftZ=LZ), workpiece_mm=WORK, spindle_cartridge=SPINDLE,
               params={k: list(v) for k, v in PARAMS.items()})
    for stage in stages:
        B = Build(stage)
        st = dict(name=NAMES[stage], poses=[])
        grid = [(0.0, 0.0, 0.0)] if quick else list(product(HX, TY, LZ))
        for pose in grid:
            A = Assembly(B, pose)
            C = A.solve()
            # payload sag: extra load at the workpiece
            f = A.m.load_vector([(A.work, [0, 0, -PAYLOAD*1e-3*9810.0, 0, 0, 0])])
            u = A.m.expand(A.m.solve(f))
            pay = (u[A.tip] - u[A.work])
            row = dict(pose=pose, C=(C*1e5).round(4).tolist(), k=[round(1/C[j, j]/1000, 3) for j in range(3)],
                       gravity=dict(d=(A.gravity_rel[:3]*1000).round(3).tolist(), rot=(A.gravity_rel[3:]*1e6).round(2).tolist()),
                       payload=dict(d=(pay[:3]*1000).round(3).tolist(), rot=(pay[3:]*1e6).round(2).tolist()),
                       drives={a: dict(L=round(v["L"], 1), k=round(v["k"]/1000, 2)) for a, v in A.drive_parts.items()})
            if pose == (0.0, 0.0, 0.0):
                st["breakdown"] = {AX[j]: {g: round(v, 4) for g, v in A.breakdown(j).items()} for j in range(3)}
                st["drives_centre"] = {a: dict(L=round(v["L"], 1), k=round(v["k"]/1000, 2),
                                               parts={p: round(k/1000, 1) for p, k in v["parts"].items()},
                                               mount={p: round(k, 1) for p, k in v.get("mount", {}).items()})
                                       for a, v in A.drive_parts.items()}
                st["clamp"] = A.parts["clamp"]
                st["walls"] = dict(x_rail=[round(v, 1) for v in A.parts["x_wall"]], y_rail=[round(v, 1) for v in A.parts["y_wall"]])
                st["modes"] = modes(Assembly(B, pose, stand=1e4))
                st["stand_modes"] = [m["hz"] for m in modes(A, 3)]
            st["poses"].append(row)
            print(f"{stage:9s} {str(pose):24s} k = {row['k']}  ({time.time() - t0:.0f} s)", flush=True)
        if not quick:
            st["breakdown_weakest"] = {}
            for j, a in enumerate(AX):
                r = min(st["poses"], key=lambda r: r["k"][j])
                A = Assembly(B, tuple(r["pose"]))
                A.solve()
                st["breakdown_weakest"][a] = dict(pose=r["pose"], k=r["k"][j],
                                                  share={g: round(v, 4) for g, v in A.breakdown(j).items()})
        st["variants"] = {}
        for name, kw in (("soft", dict(variant="soft")), ("stiff", dict(variant="stiff")),
                         ("laminations unbonded", dict(bonded=False)), ("4 mm RHS walls", dict(t=4.0)),
                         ("Z bars fully composite", dict(zbar="composite")), ("Z bars free to slip", dict(zbar="slip"))):
            if name == "laminations unbonded" and B.g["laminations"] == 1:
                continue
            if name.startswith("Z bars") and not B.g["zbars"]:
                continue
            Bv = Build(stage, wall_t=kw.pop("t")) if "t" in kw else B
            A = Assembly(Bv, (0.0, 0.0, 0.0), **kw)
            C = A.solve()
            st["variants"][name] = [round(1/C[j, j]/1000, 3) for j in range(3)]
            print(f"{stage:9s} {name:24s} k = {st['variants'][name]}", flush=True)
        res["stages"][stage] = st
    if not quick:
        res["summary"] = summary_rows(t0, stages)
    res["seconds"] = round(time.time() - t0)
    return res


def grout_kg(wall_t=5.0):
    """kg of grout per fill, from grout/grout-volumes.csv (cores drawn inside 5 mm walls). Another wall_t adds to each
    tube the change in its core's section (150 x 100 outside, inside radius 1.5 t as machine.rhs_section) times the
    tube's length (rhs-cut-list.csv), at grout/build_grout.py's 2.25 kg/L; the sleeves and caps are left as drawn."""
    import csv
    with (HERE.parent/"grout"/"grout-volumes.csv").open(newline="") as f:
        rows = {r["Member"]: float(r["Grout kg"]) for r in csv.DictReader(f)}
    if wall_t != 5.0:
        core = lambda t: (150 - 2*t)*(100 - 2*t) - (4 - pi)*(1.5*t)**2
        with (HERE.parent/"rhs-cut-list.csv").open(newline="") as f:
            length = {r["Member"]: float(r["Cut length mm"]) for r in csv.DictReader(f)}
        rows = {m: kg + (core(wall_t) - core(5.0))*length[m]*2.25e-6 if m in length else kg for m, kg in rows.items()}
    return {o: round(sum(rows[m] for m in members)) for o, (members, _) in GROUT.items()}


def summary_measure(B, raw=False):
    """One summary row's figures for a Build (Build(stage, grout=...) or Build.from_code(code)): stiffness at the
    ten SUMMARY poses, the first mode on a rigid bench and the bounce on the stand (raw: the unrounded values)."""
    ks, kraw = {}, {}
    for pose in SUMMARY:
        kraw[pose] = [1/c/1000 for c in np.diag(Assembly(B, pose).solve())]
        ks[pose] = [round(v, 3) for v in kraw[pose]]
    rigid = modes(Assembly(B, (0.0, 0.0, 0.0), stand=1e4), 2, raw=raw)
    bounce = modes(Assembly(B, (0.0, 0.0, 0.0)), 1, raw=raw)
    between = [k for p, k in ks.items() if p[1] == 0.0]
    r = dict(centre=ks[(0.0, 0.0, 0.0)],
             between=[min(k[j] for k in between) for j in range(3)],
             weakest=[min(k[j] for k in ks.values()) for j in range(3)],
             mode1=rigid[0]["hz"], mode1_part=rigid[0]["main"], mode1_dir=rigid[0]["tool_dir"],
             stand_hz=bounce[0]["hz"])
    if raw:
        r["raw"] = dict(poses={str(p): k for p, k in kraw.items()}, modes=[m["hz_raw"] for m in rigid],
                        stand_hz=bounce[0]["hz_raw"])
    return r


def summary_rows(t0, stages=STAGES):
    out = []
    kg = grout_kg()
    for stage in stages:
        for opt, (members, text) in GROUT.items():
            s = summary_measure(Build(stage, grout=members))
            out.append(dict(stage=stage, build=NAMES[stage], fill=opt, fill_text=text, grout_kg=kg[opt],
                            centre=s["centre"], between=s["between"], weakest=s["weakest"],
                            mode1=s["mode1"], mode1_part=s["mode1_part"], mode1_dir=s["mode1_dir"],
                            stand_hz=s["stand_hz"],
                            comment=COMMENTS[stage] + " " + text + (f" ({kg[opt]} kg)." if opt else ".")))
            print(f"summary {stage:9s} fill {opt}: centre {out[-1]['centre']} weakest {out[-1]['weakest']} "
                  f"mode {s['mode1']} Hz ({time.time() - t0:.0f} s)", flush=True)
    return out


def write_summary(res):
    import csv
    rows = res["summary"]
    head = ["Config", "Build", "Frame fill", "Grout kg",
            "X centre", "Y centre", "Z centre", "X between bearers", "Y between bearers", "Z between bearers",
            "X weakest", "Y weakest", "Z weakest", "First mode Hz", "First mode", "On the stand Hz", "Comments"]
    with (HERE/"summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(head)
        for r in rows:
            w.writerow([f"{r['stage']}-{r['fill']}", r["build"], r["fill"], r["grout_kg"], *r["centre"], *r["between"],
                        *r["weakest"], r["mode1"], f"{r['mode1_part']}, tool {r['mode1_dir']}", r["stand_hz"], r["comment"]])
    L = ["# Every configuration (generated by run_stiffness.py)", "",
         "Stiffness of the tool tip relative to the work, structure only, N/µm, X / Y / Z. *Between bearers*: the "
         "weakest of the summary poses with the work between the bearers (TableY 0). *Weakest*: the weakest summary "
         "pose, a table end or corner with the tool 108 mm above the table. *First mode*: the lowest resonance of the "
         "machine's own structure, on a rigid bench. *On the stand*: the whole machine bouncing on the stand's joists. "
         "Frame fill 0 is the frame as drawn; 1 to 4 are the grout options of [grout/README.md](../grout/README.md).", "",
         "| Config | Build | Fill | Grout kg | Centre | Between bearers | Weakest | First mode | On the stand | Comments |",
         "|---|---|---:|---:|---|---|---|---|---:|---|"]
    f3 = lambda v: " / ".join(f"{x:.2f}" for x in v)
    for r in rows:
        L.append(f"| {r['stage']}-{r['fill']} | {r['build']} | {r['fill']} | {r['grout_kg']} | {f3(r['centre'])} | "
                 f"{f3(r['between'])} | {f3(r['weakest'])} | {r['mode1']:.0f} Hz ({r['mode1_part']}, tool {r['mode1_dir']}) | "
                 f"{r['stand_hz']:.0f} Hz | {r['comment']} |")
    (HERE/"summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def fmt(v, d=1):
    return f"{v:.{d}f}"


def tables(res):
    S = res["stages"]
    L = []
    w = L.append
    names = [S[s]["name"] for s in STAGES]
    head = "| | " + " | ".join(names) + " |\n|---|" + "---:|"*len(names)

    def centre(s):
        return next(r for r in S[s]["poses"] if tuple(r["pose"]) == (0.0, 0.0, 0.0))

    def worst(s, j, ty=None):
        return min((r for r in S[s]["poses"] if ty is None or r["pose"][1] == ty), key=lambda r: r["k"][j])

    w("# Stiffness tables (generated by run_stiffness.py)\n")
    w("Stiffness of the tool tip relative to the workpiece, structure only: everything from the spindle "
      "body to the table. The spindle's own bearings and the cutter are added separately below. "
      "N/µm; higher is stiffer. 1 N/µm is 100 µm of deflection under 100 N.\n")
    w("## 1. Stiffness at the tool, centre and weakest pose\n")
    w(head)
    for j, a in enumerate(AX):
        w(f"| {a}, centre | " + " | ".join(fmt(centre(s)["k"][j], 2) for s in STAGES) + " |")
        w(f"| {a}, weakest with the work between the bearers (TableY 0) | " + " | ".join(fmt(worst(s, j, 0.0)["k"][j], 2) for s in STAGES) + " |")
        w(f"| {a}, weakest pose (a table end) | " + " | ".join(fmt(worst(s, j)["k"][j], 2) for s in STAGES) + " |")
        w(f"| {a}, soft to stiff assumptions (centre) | " + " | ".join(
            f"{fmt(S[s]['variants']['soft'][j], 2)} to {fmt(S[s]['variants']['stiff'][j], 2)}" for s in STAGES) + " |")
    w("")
    w("Weakest pose for each build and direction (HeadX, TableY, LiftZ):\n")
    w(head)
    for j, a in enumerate(AX):
        w(f"| {a} | " + " | ".join("{:+.0f}, {:+.0f}, {:+.0f}".format(*worst(s, j)["pose"]) for s in STAGES) + " |")
    w("")
    w("## 2. Where the deflection comes from (centre pose)\n")
    w("Each group's share of the strain energy, times the total: µm per 100 N at the tool. "
      "Groups under 0.3 µm in every build are left out.\n")
    for j, a in enumerate(AX):
        w(f"### {a} (total {', '.join(fmt(1e2/centre(s)['k'][j]/1, 1) for s in STAGES)} µm per 100 N)\n")
        groups = {}
        for s in STAGES:
            tot = 100/centre(s)["k"][j]
            for g, f in S[s]["breakdown"][a].items():
                groups.setdefault(g, {})[s] = f*tot
        rows = sorted(groups.items(), key=lambda kv: -max(kv[1].values()))
        w(head)
        for g, vals in rows:
            if max(vals.values()) < .3:
                continue
            w(f"| {g} | " + " | ".join(fmt(vals.get(s, 0.0), 1) for s in STAGES) + " |")
        w("")
    w("### At the weakest pose\n")
    w("The same breakdown at each build's weakest pose for that direction (table 1), µm per 100 N. "
      "The eight largest groups.\n")
    for j, a in enumerate(AX):
        w(f"#### {a}\n")
        groups = {}
        for s in STAGES:
            bw = S[s]["breakdown_weakest"][a]
            tot = 100/bw["k"]
            for g, f in bw["share"].items():
                groups.setdefault(g, {})[s] = f*tot
        rows = sorted(groups.items(), key=lambda kv: -max(kv[1].values()))
        w(head)
        for g, vals in rows[:8]:
            w(f"| {g} | " + " | ".join(fmt(vals.get(s, 0.0), 1) for s in STAGES) + " |")
        w("")
    w("## 3. With the spindle bearings and a cutter\n")
    w(f"µm per 100 N at the weakest pose. Spindle bearings assumed {SPINDLE['radial']/1000:.0f} N/µm radial and "
      f"{SPINDLE['axial']/1000:.0f} N/µm axial at the tool tip. Carbide cutters are cantilevers from the collet face.\n")
    w(head)
    for j, a in enumerate(AX):
        sp = 1e5/(SPINDLE["radial"] if j < 2 else SPINDLE["axial"])
        w(f"| {a}: structure | " + " | ".join(fmt(100/worst(s, j)["k"][j], 1) for s in STAGES) + " |")
        w(f"| {a}: + spindle bearings | " + " | ".join(fmt(100/worst(s, j)["k"][j] + sp, 1) for s in STAGES) + " |")
    for name, d, Lt in TOOLS:
        c = tool_compliance(d, Lt)*1e5
        w(f"| X or Y: {name} alone | " + " | ".join(fmt(c, 1) for s in STAGES) + " |")
    w("")
    w("## 4. Deflection in typical cuts\n")
    w("µm, structure plus spindle bearings, lateral / axial, with the lateral force in the machine's weaker "
      "horizontal direction: first at the centre, then at each direction's weakest pose. The cutter's own "
      "bending is not included; a 6 mm carbide cutter at 30 mm stick-out adds "
      + ", ".join(f"{tool_compliance(6.0, 30.0)*fl*1e3:.0f} µm at {fl} N" for fl in sorted({c[1] for c in CUTS if c[1]})) + ".\n")
    for title, pick in (("At the centre", lambda s, j: centre(s)), ("At the weakest pose", lambda s, j: worst(s, j))):
        w(f"### {title}\n")
        w("| Cut | Lateral N | Axial N | " + " | ".join(names) + " |\n|---|---:|---:|" + "---:|"*len(names))
        for name, fl, fa in CUTS:
            cells = []
            for s in STAGES:
                ch = max(100/pick(s, j)["k"][j] for j in range(2))/100 + 1e3/SPINDLE["radial"]
                cz = 100/pick(s, 2)["k"][2]/100 + 1e3/SPINDLE["axial"]
                cells.append(f"{fl*ch:.0f} / {fa*cz:.0f}" if fl else f"– / {fa*cz:.0f}")
            w(f"| {name} | {fl} | {fa} | " + " | ".join(cells) + " |")
        w("")
    w("## 5. Drives at the centre pose\n")
    w("Axial stiffness of each screw drive alone, N/µm: nut, housing and pickup, screw shaft between the nut and "
      "the FK12, and the FK12 bearings in series. The MBA bracket's tilt on its wall is in the model, not here.\n")
    w("| Build | Axis | Screw length mm | Nut | Housing | Shaft | FK12 | Drive | Over the travel |\n|---|---|---:|---:|---:|---:|---:|---:|---|")
    for s in STAGES:
        for a in AX:
            d = S[s]["drives_centre"][a]
            ks = [r["drives"][a]["k"] for r in S[s]["poses"]]
            Ls = [r["drives"][a]["L"] for r in S[s]["poses"]]
            p = d["parts"]
            w(f"| {S[s]['name']} | {a} | {d['L']:.0f} | {p['nut']:.0f} | {p['housing']:.0f} | {p['screw']:.0f} | "
              f"{p['fk']:.0f} | {d['k']:.1f} | {min(ks):.1f} to {max(ks):.1f} N/µm ({min(Ls):.0f} to {max(Ls):.0f} mm) |")
    w("")
    w("## 6. Self-weight and payload\n")
    w("Over the X and Y travel at LiftZ 0. Self-weight sag is cut into the table when it is faced, so only "
      f"its variation matters. The payload is {PAYLOAD:.0f} kg of vice and work on the table under the tool.\n")
    w(head)
    rows = [("Tool tip sag under self-weight, µm (range over X and Y)", "gravity", 2, 1000),
            ("Spindle nod under self-weight, µrad about X (range)", "gravity_rot", 0, 1),
            ("Spindle tilt under self-weight, µrad about Y (range)", "gravity_rot", 1, 1),
            (f"Table sag under {PAYLOAD:.0f} kg, µm (range)", "payload", 2, 1)]
    for label, key, k, _ in rows:
        cells = []
        for s in STAGES:
            rs = [r for r in S[s]["poses"] if r["pose"][2] == 0.0]
            if key == "gravity":
                v = [r["gravity"]["d"][k] for r in rs]
            elif key == "gravity_rot":
                v = [r["gravity"]["rot"][k] for r in rs]
            else:
                v = [-r["payload"]["d"][k] for r in rs]
            cells.append(f"{min(v):.1f} to {max(v):.1f}")
        w(f"| {label} | " + " | ".join(cells) + " |")
    w("")
    w("## 7. Lowest resonances (centre pose)\n")
    w("Hz, with the drives as springs (motor held still) and the base fixed. The part with most of the moving "
      "mass and the direction the tool moves relative to the work.\n")
    w("| Mode | " + " | ".join(names) + " |\n|---|" + "---|"*len(names))
    for k in range(6):
        cells = []
        for s in STAGES:
            md = S[s]["modes"][k]
            cells.append(f"{md['hz']:.0f} Hz, {md['main']}, tool {md['tool_dir']}")
        w(f"| {k + 1} | " + " | ".join(cells) + " |")
    w("")
    w("## 8. Variants at the centre pose\n")
    w("Stiffness X / Y / Z, N/µm.\n")
    w(head)
    w("| Nominal | " + " | ".join("/".join(fmt(v, 2) for v in centre(s)["k"]) for s in STAGES) + " |")
    for name in ("soft", "stiff", "laminations unbonded", "4 mm RHS walls", "Z bars fully composite", "Z bars free to slip"):
        w(f"| {name} | " + " | ".join("/".join(fmt(v, 2) for v in S[s]["variants"][name]) if name in S[s]["variants"] else "–"
                                       for s in STAGES) + " |")
    w("")
    w("## 9. Local wall stiffness from the ring model\n")
    w("N/mm per mm of tube length, compression (land or rail bearing at its edges) / tension (screw line).\n")
    w(head)
    w("| Bridge front wall under an X rail | " + " | ".join("/".join(fmt(v, 0) for v in S[s]["walls"]["x_rail"]) for s in STAGES) + " |")
    w("| Y beam top wall under a Y rail | " + " | ".join("/".join(fmt(v, 0) for v in S[s]["walls"]["y_rail"]) for s in STAGES) + " |")
    w("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    quick = "--quick" in sys.argv
    only = [a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--stages=")]
    res = run(quick, tuple(only[0]) if only else STAGES)
    if only and not quick:            # merge into the results of the other stages
        old = json.loads((HERE/"results.json").read_bytes())
        old["stages"].update(res["stages"])
        keep = [r for r in old["summary"] if r["stage"] not in only[0]]
        old["summary"] = sorted(keep + res["summary"], key=lambda r: (STAGES.index(r["stage"]), r["fill"]))
        old["seconds"] = old.get("seconds", 0)
        res = old
    if quick:
        print(json.dumps({s: res["stages"][s]["poses"][0]["k"] for s in res["stages"]}))
        raise SystemExit
    (HERE/"results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    (HERE/"tables.md").write_text(tables(res), encoding="utf-8")
    write_summary(res)
    print("wrote results.json and tables.md in", res["seconds"], "s")
