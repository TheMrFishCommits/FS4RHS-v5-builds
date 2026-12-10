"""The owner's table options of 9 December 2026, on the build chosen the same day. Model only.

Config 1 (chosen): 12 mm plates (saddle and spindle plate from 160 x 12 aluminium), a steel pad under
each X and Y block with the rails on the tubes, one steel bar per Z rail bonded and screwed to the
spindle plate (zbar12 with the Z bars fully composite), grout in the bridge and both columns
(grout option 1).
Config 2: config 1 with a steel bar joining the blocks on each X and Y rail too (BLOCK_BAR), the Y
bars the length of the bed less 5 mm at each end.

Options, in machine.py (BED, LAMINATE, YSHEET, BLOCK_BAR); none is in the recipes yet:
  steel bed  the slats, bearers and hardboard replaced by two 6 mm sheets bonded and screwed into
             one 440 x 450 plate faced to 11 mm, on two 44 x 16 steel bars along Y over the blocks,
             5 mm short of each end of the bed (on config 2 they stand on the Y bars).
  Y plate    one 450 x 900 x 6 steel sheet over the three Y tubes from their front end; the Y rails,
             screw supports, motor bracket and table stand on it, 6 mm higher.
  X plate    one 1040 x 150 x 6 steel plate over the bridge's whole front (X -632 to 408), the X rails,
             BF12 and MBA12-C straight on it; the head and the X drive move 6 mm forward on it (since 10 Dec
             2026; the X plate rows in options.json were rerun with it on 10 Dec, replacing the 9 Dec rows
             run with the 900 plate at X -570 to 330, the screw supports on packs, the head not moved).
  and, on config 1 only, the earlier beds: the plate on crossbars, on four bars, and the sandwich.

Poses: the centre, and the nine corners, sides and middle of the table with the tool 108 mm above
it, the table ends taken with the 100 mm work block flush with the end of the table (each
option's own table length), not half off it as in summary.md. Each option runs in its own process.

    python stiffness/options.py          runs every option, writes options.md and options.json
    python stiffness/options.py c1x ...  runs only those keys, merged into the existing options.json
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import Assembly, Build, BED        # noqa: E402
from run_stiffness import CUTS, GROUT, SPINDLE, modes, tool_compliance        # noqa: E402

STAGE, FILL, ZBAR = "zbar12", 1, "composite"
CONFIG1 = ("Config 1, as chosen: 12 mm plates; X and Y rails on the tubes with a steel pad under each block; Z bars "
           "bonded and screwed to the spindle plate; grout in the bridge and both columns (59 kg)")
CONFIG2 = ("Config 2: config 1 with one 158 x 44 x 16 steel bar across both X blocks of each X rail on the saddle and "
           "one 44 x 16 steel bar under both Y blocks of each Y rail, the length of the bed less 5 mm at each end, all "
           "bonded and screwed in place of the block pads, as the Z bars are")
SLAT_BED = "Table as drawn: three 18 mm aluminium slats (480 long) on three 50 x 16 aluminium bearers, 4 mm hardboard cap"
STEEL_BED = ("Steel bed: the slats, bearers and hardboard replaced by two 6 mm sheets bonded and screwed into one "
             "440 x 450 plate faced to 11 mm, on two 440 x 44 x 16 steel bars along Y, one over each rail's blocks "
             "(5 mm short of each end of the bed)")
Y_PLATE = ("Y plate: one 450 x 900 x 6 steel sheet screwed over the three Y tubes from their front end (Y -424 to "
           "476); the Y rails, screw supports, motor bracket and table stand on it, 6 mm higher; the Y motor "
           "overhangs its back end")
X_PLATE = ("X plate: one 1040 x 150 x 6 steel plate over the bridge's whole front wall (X -632 to 408; two pieces, "
           "900 + 140, butted at X 268 and screwed to the wall, modelled as one), the X rails, BF12 and MBA12-C "
           "straight on it; the head and the X drive move 6 mm forward on it")
SLATS = (-238.0, 242.0)          # the three aluminium slats, table Y at TableY 0
OPTIONS = [      # key, number, short name, Build options, table ends, comment
    ("c1", "1", "Config 1", dict(), SLATS, f"{CONFIG1}. {SLAT_BED}."),
    ("c2", "2", "Config 2", dict(blockbars=True), SLATS,
     f"{CONFIG2} (Y bars 470 long). {SLAT_BED}, its bearers screwed to the Y bars."),
    ("c1bed", "3", "Config 1, steel bed", dict(bed="laminate2"), BED["y"],
     f"{CONFIG1}. {STEEL_BED}, on the block pads."),
    ("c1plate", "4", "Config 1, Y plate", dict(ysheet=True), SLATS, f"{CONFIG1}. {Y_PLATE}. {SLAT_BED}."),
    ("c1both", "5", "Config 1, steel bed and Y plate", dict(bed="laminate2", ysheet=True), BED["y"],
     f"{CONFIG1}. {STEEL_BED}, on the block pads. {Y_PLATE}."),
    ("c2bed", "6", "Config 2, steel bed", dict(bed="laminate2", blockbars=True), BED["y"],
     f"{CONFIG2} (Y bars 440 long). {STEEL_BED}, standing on the Y bars and bonded to them (a 32 mm bar: the "
     "second 16 mm lifts the bed clear of the Y nut and motor bracket)."),
    ("c2plate", "7", "Config 2, Y plate", dict(blockbars=True, ysheet=True), SLATS,
     f"{CONFIG2} (Y bars 470 long). {Y_PLATE}. {SLAT_BED}, its bearers screwed to the Y bars."),
    ("c2both", "8", "Config 2, steel bed and Y plate", dict(bed="laminate2", blockbars=True, ysheet=True), BED["y"],
     f"{CONFIG2} (Y bars 440 long). {STEEL_BED}, standing on the Y bars. {Y_PLATE}."),
    ("c1x", "9", "Config 1, X plate", dict(xplate=True), SLATS, f"{CONFIG1}. {X_PLATE}. {SLAT_BED}."),
    ("c1bedx", "10", "Config 1, steel bed and X plate", dict(bed="laminate2", xplate=True), BED["y"],
     f"{CONFIG1}. {STEEL_BED}, on the block pads. {X_PLATE}."),
    ("c1platex", "11", "Config 1, Y plate and X plate", dict(ysheet=True, xplate=True), SLATS,
     f"{CONFIG1}. {Y_PLATE}. {X_PLATE}. {SLAT_BED}."),
    ("c1all", "12", "Config 1, steel bed, Y plate and X plate", dict(bed="laminate2", ysheet=True, xplate=True),
     BED["y"], f"{CONFIG1}. {STEEL_BED}, on the block pads. {Y_PLATE}. {X_PLATE}."),
    ("c2x", "13", "Config 2, X plate", dict(blockbars=True, xplate=True), SLATS,
     f"{CONFIG2} (Y bars 470 long). {X_PLATE}. {SLAT_BED}, its bearers screwed to the Y bars."),
    ("c2bedx", "14", "Config 2, steel bed and X plate", dict(bed="laminate2", blockbars=True, xplate=True),
     BED["y"], f"{CONFIG2} (Y bars 440 long). {STEEL_BED}, standing on the Y bars. {X_PLATE}."),
    ("c2platex", "15", "Config 2, Y plate and X plate", dict(blockbars=True, ysheet=True, xplate=True), SLATS,
     f"{CONFIG2} (Y bars 470 long). {Y_PLATE}. {X_PLATE}. {SLAT_BED}, its bearers screwed to the Y bars."),
    ("c2all", "16", "Config 2, steel bed, Y plate and X plate",
     dict(bed="laminate2", blockbars=True, ysheet=True, xplate=True), BED["y"],
     f"{CONFIG2} (Y bars 440 long). {STEEL_BED}, standing on the Y bars. {Y_PLATE}. {X_PLATE}."),
    ("c1cross", "A", "Config 1, steel plate on crossbars", dict(bed="laminate"), BED["y"],
     f"{CONFIG1}. The same 11 mm laminated plate on three 50 x 16 steel crossbars where the aluminium bearers were."),
    ("c1four", "B", "Config 1, steel plate on four bars", dict(bed="laminate4"), BED["y"],
     f"{CONFIG1}. {STEEL_BED}, with two more 440 x 44 x 16 bars along Y at X -75 and +75 as ribs (not on blocks)."),
    ("c1sandwich", "C", "Config 1, steel sandwich", dict(bed="sandwich"), BED["y"],
     f"{CONFIG1}. The slats, bearers and hardboard replaced by a 440 x 450 steel sandwich: 6 mm bottom skin, four "
     "50 x 16 steel bars along Y, 6 mm top skin faced to 5 mm, bonded and screwed, on a 16 mm steel riser on each "
     "Y block pad."),
    ("c1sandwichplate", "D", "Config 1, steel sandwich and Y plate", dict(bed="sandwich", ysheet=True), BED["y"],
     f"{CONFIG1}. The steel sandwich of C. {Y_PLATE}."),
    ("c1w4", "1-4", "Config 1 on 4 mm RHS", dict(wall_t=4.0), SLATS,
     f"{CONFIG1}, but every frame tube 150 x 100 x 4 RHS instead of x 5. {SLAT_BED}."),
    ("c2allw4", "16-4", "Config 2, steel bed, Y plate and X plate, on 4 mm RHS",
     dict(bed="laminate2", blockbars=True, ysheet=True, xplate=True, wall_t=4.0), BED["y"],
     f"{CONFIG2} (Y bars 440 long). {STEEL_BED}, standing on the Y bars. {Y_PLATE}. {X_PLATE}. Every frame tube "
     "150 x 100 x 4 RHS instead of x 5."),
]
SPY = 26.0                       # spindle axis Y (Gauge tool), where the work block is centred
X3 = (-224.0, 0.0, 224.0)
TABLE_LABELS = ("slat", "bearer", "Y bar", "bed bar", "bed top", "bed bottom", "bed web", "bed plate")


def poses(ends, spy=SPY):
    """spy: the spindle axis Y of the build (Build.spy): 26 on the 12 mm plates, 2 on the 24 mm ones, 6 less
    with the X plate (the head moves forward on it; until 10 Dec 2026 SPY was used on every row)."""
    front = spy - (ends[0] + 50.0)          # work block flush with the front end of the table
    rear = spy - (ends[1] - 50.0)           # and with the rear end
    return [(0.0, 0.0, 0.0)] + [(x, y, 50.0) for x in X3 for y in (rear, 0.0, front)], (front, rear)


def measure(B, ends=None, breakdown=True, raw=False):
    """Everything an option row holds, for one Build (Build(...) or Build.from_code(code)): stiffness at the
    ten poses, the weakest middle and table-end poses, the table mass, six modes on the bench and the bounce
    on the stand, and (breakdown) where the deflection comes from at each weakest table-end pose. ends: the
    table's Y ends at TableY 0 (default the build's own, Build.table_ends). raw: also the unrounded values."""
    ends = ends or B.table_ends
    grid, (front, rear) = poses(ends, B.spy)
    ks, kraw = {}, {}
    for p in grid:
        A = Assembly(B, p, zbar=ZBAR)
        C = A.solve()
        kraw[p] = [1/C[j, j]/1000 for j in range(3)]
        ks[p] = [round(v, 3) for v in kraw[p]]
        if p == (0.0, 0.0, 0.0):
            A0 = A
    table_kg = sum(        # the hardboard cap is lumped on the slats
        mass for n, (mass, *_) in A0.m.lumped.items() if A0.m.label[n] in TABLE_LABELS)*1e3
    ends_k = {p: k for p, k in ks.items() if p[1] != 0.0}
    weakest = {a: min(ends_k, key=lambda p: ends_k[p][j]) for j, a in enumerate("XYZ")}
    middle = {a: min((p for p in ks if p[1] == 0.0), key=lambda p: ks[p][j]) for j, a in enumerate("XYZ")}
    r = dict(table_ends=list(ends), table_y=dict(front=front, rear=rear), spindle_y=B.spy,
             poses={str(p): k for p, k in ks.items()},
             centre=ks[(0.0, 0.0, 0.0)],
             between=[min(k[j] for p, k in ks.items() if p[1] == 0.0) for j in range(3)],
             end=[min(k[j] for k in ends_k.values()) for j in range(3)],
             weakest={a: list(p) for a, p in weakest.items()}, weakest_middle={a: list(p) for a, p in middle.items()})
    if breakdown:
        r["breakdown_weakest"] = {}
        for j, a in enumerate("XYZ"):
            A = Assembly(B, weakest[a], zbar=ZBAR)
            A.solve()
            total = A.C[j, j]*1e5
            r["breakdown_weakest"][a] = {g: round(v*total, 1) for g, v in list(A.breakdown(j).items())[:8]}
    rigid = modes(Assembly(B, (0.0, 0.0, 0.0), stand=1e4, zbar=ZBAR), 6, raw=raw)
    bounce = modes(A0, 1, raw=raw)          # the centre pose's model, on the stand
    r.update(table_kg=round(table_kg, 1), modes=[dict(hz=m["hz"], main=m["main"], tool=m["tool_dir"]) for m in rigid],
             stand_hz=bounce[0]["hz"])
    if raw:
        r["raw"] = dict(poses={str(p): k for p, k in kraw.items()}, table_kg=table_kg,
                        modes=[m["hz_raw"] for m in rigid], stand_hz=bounce[0]["hz_raw"])
    return r


def run_one(opt):
    key, num, name, kw, ends, comment = opt
    t0 = time.time()
    B = Build(STAGE, grout=GROUT[FILL][0], **kw)
    m = measure(B, ends)
    r = dict(num=num, name=name, comment=comment, table_ends=ends, table_y=m["table_y"], poses=m["poses"],
             centre=m["centre"], between=m["between"], end=m["end"], weakest=m["weakest"],
             breakdown_weakest=m["breakdown_weakest"], table_kg=m["table_kg"], modes=m["modes"], stand_hz=m["stand_hz"])
    print(f"{num} {key:10s} centre {r['centre']} end {r['end']} mode {r['modes'][0]['hz']} Hz "
          f"table {r['table_kg']:.1f} kg ({time.time() - t0:.0f} s)", flush=True)
    return key, r


def run(keys=()):
    import os
    from multiprocessing import Pool
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    todo = [o for o in OPTIONS if not keys or o[0] in keys]
    with Pool(min(len(todo), os.cpu_count() or 1)) as pool:
        done = dict(pool.map(run_one, todo, chunksize=1))
    if keys:                     # merge into the results already written
        old = json.loads((HERE/"options.json").read_text(encoding="utf-8"))
        done = {**{k: v for k, v in old.items() if k not in done}, **done}
    return {key: done[key] for key, *_ in OPTIONS if key in done}


def cut_um(k3, fl, fa):
    ch = max(1/k3[0], 1/k3[1]) + 1e3/SPINDLE["radial"]
    cz = 1/k3[2] + 1e3/SPINDLE["axial"]
    return fl*ch, fa*cz


def write(res):
    f3 = lambda v: " / ".join(f"{x:.2f}" for x in v)
    L = ["# The owner's table options on the chosen build (generated by options.py)", "",
         "Model only: none of these options is in the recipes yet. Stiffness of the tool tip relative to the work, "
         "structure only, N/µm, X / Y / Z; higher is stiffer. *Middle*: the weakest of the three poses with the "
         "work at table Y 0, between the Y blocks (left, middle, right). *Table end*: the weakest of the six poses "
         "at the table's front and rear ends, with the 100 mm work block flush with the end of each option's own "
         "table (in [summary.md](summary.md) the block hangs half off the 480 mm table, so its *weakest* figures are "
         "lower). Tool 108 mm above the table except at the centre. *First mode*: lowest resonance on a rigid "
         "bench. *On the stand*: the machine bouncing on the stand's joists. *Table*: mass that moves on the Y axis, "
         "less the blocks and the nut.", ""]
    head = ["| No. | Config | Centre | vs 1, % | Middle | vs 1, % | Table end | vs 1, % | First mode | On the stand | Table | "
            "Comments |", "|---|---|---|---|---|---|---|---|---|---:|---:|---|"]
    b0 = next(r for r in res.values() if r["num"] == "1")
    vs = lambda r, f: "–" if r is b0 else " / ".join(f"{(x/y - 1)*100:+.0f}" for x, y in zip(r[f], b0[f]))
    row = lambda r: (f"| {r['num']} | {r['name']} | {f3(r['centre'])} | {vs(r, 'centre')} | {f3(r['between'])} | "
                     f"{vs(r, 'between')} | {f3(r['end'])} | {vs(r, 'end')} | "
                     f"{r['modes'][0]['hz']:.0f} Hz ({r['modes'][0]['main']}, tool {r['modes'][0]['tool']}) | "
                     f"{r['stand_hz']:.0f} Hz | {r['table_kg']:.1f} kg | {r['comment']} |")
    main = [k for k in res if res[k]["num"].isdigit()]
    other = [k for k in res if not res[k]["num"].isdigit()]
    L += head + [row(res[k]) for k in main]
    if other:
        L += ["", "Other rows: other beds on config 1 (A to D) and 4 mm RHS walls (1-4, 16-4):", ""] + head + [row(res[k]) for k in other]
    keys = list(res)
    L += ["", "## Deflection in typical cuts", "",
          "µm, structure plus spindle bearings, lateral / axial, the lateral force in the weaker horizontal "
          "direction; first at the table centre, then at the weakest table-end pose of each direction. The cutter's "
          "own bending is not included: a 6 mm carbide cutter at 30 mm stick-out adds "
          + ", ".join(f"{tool_compliance(6.0, 30.0)*fl*1e3:.0f} µm at {fl} N" for fl in sorted({c[1] for c in CUTS if c[1]}))
          + ".", ""]
    for title, pick in (("At the centre", lambda r: r["centre"]), ("At the table end", lambda r: r["end"])):
        L += [f"### {title}", "", "| Cut | Lateral N | Axial N | " + " | ".join(res[k]["num"] for k in keys) + " |",
              "|---|---:|---:|" + "---:|"*len(keys)]
        for name, fl, fa in CUTS:
            cells = []
            for k in keys:
                lat, ax = cut_um(pick(res[k]), fl, fa)
                cells.append(f"{lat:.0f} / {ax:.0f}" if fl else f"– / {ax:.0f}")
            L.append(f"| {name} | {fl} | {fa} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["## Lowest resonances, centre pose", "",
          "Hz on a rigid bench, with the part that carries most of the moving mass and the direction the tool moves "
          "relative to the work.", "",
          "| Mode | " + " | ".join(res[k]["num"] for k in keys) + " |", "|---|" + "---|"*len(keys)]
    for i in range(6):
        L.append(f"| {i + 1} | " + " | ".join(f"{res[k]['modes'][i]['hz']:.0f} Hz, {res[k]['modes'][i]['main']}, "
                                              f"tool {res[k]['modes'][i]['tool']}" for k in keys) + " |")
    L += ["", "## Where the deflection comes from at the table end", "",
          "µm per 100 N at the weakest table-end pose of each direction, the largest groups.", ""]
    for a in "XYZ":
        groups = []
        for k in keys:
            for g in res[k]["breakdown_weakest"][a]:
                if g not in groups:
                    groups.append(g)
        L += [f"### {a}", "", "| | " + " | ".join(res[k]["num"] for k in keys) + " |", "|---|" + "---:|"*len(keys)]
        L.append("| Pose (HeadX, TableY, LiftZ) | " + " | ".join(
            ", ".join(f"{v:+.0f}" for v in res[k]["weakest"][a]) for k in keys) + " |")
        for g in groups:
            L.append(f"| {g} | " + " | ".join(f"{res[k]['breakdown_weakest'][a].get(g, 0.0):.1f}"
                                            if g in res[k]["breakdown_weakest"][a] else "–" for k in keys) + " |")
        L.append("")
    (HERE/"options.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    res = run(tuple(sys.argv[1:]))
    (HERE/"options.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    write(res)
    print("wrote options.md and options.json")
