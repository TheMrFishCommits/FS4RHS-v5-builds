# Stiffness and deflection of the v5 builds

A calculated study of the eleven v5 builds, first made on 8 December 2026 and extended on 9 December 2026 with the tapped frame ([change 36](../CHANGES-v5.md)), the two steel land builds ([change 37](../steel/README.md)), the four grout fills of the frame ([change 38](../grout/README.md)) and the two Z bar builds ([change 39](../zbar/README.md)). Nothing here was measured. It is a model to compare the builds and to find the weak links, not a substitute for the loaded-indicator test in [head.md](../../../../verify/design-review/head.md).

[Every configuration, with comments](summary.md) · [Same, as CSV](summary.csv) · [Detail tables](tables.md) · [Table options on the chosen build](options.md) · [Every offered combination](sweep.md) · [Raw results](results.json) · [Model](machine.py) · [Solver](fe.py) · [Solver checks](check_fe.py) · [Code checks](check_codes.py) · [Runner](run_stiffness.py) · [Sweep](sweep.py)

## Result files

Every figure in this folder comes from a script here; rerun it to reproduce the figure. Results run before 9 December 2026 counted the saddle's and the spindle plate's mass twice ([Corrections](#corrections)); every file below was rerun after the fix.

| File | What it holds | Made by | Last run |
|---|---|---|---|
| [results.json](results.json) | Everything from the main study, raw: per build the 27-pose grid, the assumption variants, the breakdowns, drives and modes; the 55 summary configurations | `python stiffness/run_stiffness.py` (`--stages=a,b` for some builds only) | 9 Dec 2026 |
| [summary.md](summary.md), [summary.csv](summary.csv) | The 55 configurations, 11 builds × 5 grout fills, one row each with a comment saying exactly which it is | the same run | 9 Dec 2026 |
| [tables.md](tables.md) | Per build: the 27-pose grid, assumption ranges, where the deflection comes from, drives, modes | the same run | 9 Dec 2026 |
| [options.json](options.json), [options.md](options.md) | The owner's options on the chosen build: configs 1 and 2 with the steel bed, Y plate and X plate (rows 1 to 16), other beds (A to D) and rows 1 and 16 on 4 mm RHS (1-4, 16-4); stiffness at 10 poses, cuts, modes, breakdowns, table mass, with a comment on each row | `python stiffness/options.py` (all, one process per option), or `python stiffness/options.py c1x c2x ...` (those keys, merged into options.json) | 9 Dec 2026 |
| [oneoff-bed8.json](oneoff-bed8.json) | One-off, not an option: an 8 mm steel bed (as rolled, and faced to 7 mm) and the laminate with its sheets not bonded, against the bonded 11 mm laminate on the builds of rows 3 and 16; same fields as options.json plus the cuts | `python stiffness/oneoff_bed8.py` (six processes, about 7 minutes) | 9 Dec 2026 |
| [oneoff-fill.json](oneoff-fill.json) | One-off: option row 2 (config 2) with the frame tubes empty (grout fill 0), the configurator's easy metal build `M-12-B-B-Z-G0-SL-Y0-X0`; same fields as options.json plus the cuts, the fill and the configurator code | `python stiffness/oneoff_fill.py` (one process, under a minute) | 10 Dec 2026 |
| [sweep.jsonl](sweep.jsonl) | Every offered configuration code, one JSON line each: stiffness at the ten option poses with the centre, middle and table end and their weakest poses, six modes on the bench, the bounce on the stand, the table mass, the cuts, the solver, the model version and the time; or a `skipped` line naming what the model lacks | `python -B stiffness/sweep.py` (12 processes; a rerun does only the codes not yet done) | 10 Dec 2026 |
| [sweep.md](sweep.md) | From sweep.jsonl: the run, the skip reasons, the 30 stiffest combinations, the stiffest without plates and per bed, each option's main effect and the strongest pair interactions, every row with a comment naming its combination | the same run, or `python -B stiffness/sweep.py --report` | 10 Dec 2026 |
| [sweep-w4.jsonl](sweep-w4.jsonl) | Every code of sweep.jsonl with 4 mm RHS walls, model only; the same fields plus `wall_t` | `python -B stiffness/sweep.py --wall=4 --procs=12` | 11 Dec 2026 |
| [sweep-sp.jsonl](sweep-sp.jsonl) | Every steel-bed code of sweep.jsonl with the one-piece 15 mm plate (SP) as its bed, model only, status "model only" | `python -B stiffness/sweep.py --bed=SP --procs=12` | 11 Dec 2026 |
| [sweep.py](sweep.py) | The sweep: reads the offered codes from the configurator's statuses at run time, runs each with `Build.from_code` and `options.measure`, writes sweep.jsonl and sweep.md | – | – |
| [check_codes.py](check_codes.py) | Checks `Build.from_code` (geometry, the head move against the eight built X1 recipes, every stored row rebuilt from its code) and the two solvers against each other | `python -B stiffness/check_codes.py --solver=numpy --out=a.json`, the same with scipy, then `--compare a.json b.json` | 10 Dec 2026 |

The options exist only in the model, as switches: `Build(stage, wall_t=5.0, grout=(), bed=None, ysheet=False, blockbars=False, xplate=False, xbars=None, ybars=None)` and `Assembly(build, pose, variant="nominal", bonded=True, stand=1.0, zbar="screws")`; the sizes are the constants `BED`, `LAMINATE`, `YSHEET`, `BLOCK_BAR` and `XPLATE` in [machine.py](machine.py). Since 10 December 2026 `Build.from_code(code)` makes the build of any configuration code (for example `M-12-B-B-Z-G1-SL-Y1-X1`), with the X, Y and Z supports chosen independently ([Every combination](#every-combination-phase-d-10-december-2026)). The solver is scipy's sparse one unless `FE_SOLVER=numpy` ([Checks of the solver](#checks-of-the-solver)).

## Results

Stiffness of the tool tip relative to the workpiece, N/µm, X / Y / Z, frame tubes empty. Higher is stiffer; 4 N/µm is 25 µm under 100 N. Structure only: the spindle's bearings and the cutter come on top. *Between bearers*: the weakest pose with the work between the table bearers. *Weakest*: a table end with the tool 108 mm above the table.

| Build | Centre | Soft to stiff assumptions, centre | Between bearers | Weakest |
|---|---|---|---|---|
| Plywood starter | 1.20 / 1.06 / 1.82 | 0.8–1.8 / 0.7–1.5 / 1.3–2.4 | 0.43 / 0.67 / 1.09 | 0.18 / 0.18 / 0.17 |
| Metal, aluminium lands | 3.92 / 3.53 / 4.95 | 2.6–5.1 / 2.4–4.6 / 3.8–5.9 | 1.86 / 3.00 / 3.39 | 1.13 / 1.34 / 1.25 |
| Metal, spaced | 3.47 / 3.18 / 4.30 | 2.4–4.5 / 2.2–4.1 / 3.3–5.2 | 1.75 / 2.73 / 3.01 | 1.07 / 1.25 / 1.10 |
| **Steel lands** | **4.28 / 3.74 / 5.39** | 2.8–5.7 / 2.6–4.9 / 4.1–6.5 | 1.96 / 3.26 / 3.66 | 1.19 / 1.39 / 1.30 |
| **Steel Z lands, X and Y spaced** | **3.74 / 3.25 / 4.50** | 2.5–4.9 / 2.2–4.2 / 3.4–5.4 | 1.82 / 2.74 / 3.19 | 1.09 / 1.28 / 1.13 |
| **Z bars** | **3.57 / 3.80 / 4.41** | 2.4–4.6 / 2.5–5.0 / 3.4–5.3 | 1.78 / 3.21 / 3.06 | 1.08 / 1.33 / 1.11 |
| 12 mm plates, aluminium lands | 3.45 / 1.88 / 4.54 | 2.4–4.5 / 1.4–2.4 / 3.5–5.5 | 1.75 / 1.71 / 3.20 | 1.01 / 0.93 / 0.97 |
| 12 mm plates, spaced | 2.78 / 1.76 / 3.97 | 2.0–3.6 / 1.3–2.3 / 3.1–4.8 | 1.56 / 1.57 / 2.75 | 0.92 / 0.87 / 0.85 |
| **12 mm plates, steel lands** | **3.81 / 1.94 / 4.86** | 2.6–5.0 / 1.4–2.5 / 3.8–5.9 | 1.86 / 1.79 / 3.42 | 1.06 / 0.95 / 1.00 |
| **12 mm plates, steel Z lands** | **3.39 / 1.79 / 4.25** | 2.3–4.4 / 1.3–2.3 / 3.3–5.1 | 1.73 / 1.62 / 3.06 | 0.98 / 0.91 / 0.88 |
| **12 mm plates, Z bars** | **2.92 / 3.11 / 4.40** | 2.1–3.7 / 2.2–4.0 / 3.4–5.2 | 1.60 / 2.45 / 2.91 | 0.94 / 1.09 / 0.87 |

With the frame filled with grout, centre, X / Y / Z (all 55 configurations, with their weakest poses and resonances, are in [summary.md](summary.md)):

| Build | Empty | 1: bridge and columns, 59 kg | 2: and Y beams and spine, 137 kg | 3: and ties 3 and 4, 98 kg | 4: every tube, 200 kg |
|---|---|---|---|---|---|
| Metal, aluminium lands | 3.92 / 3.53 / 4.95 | 4.21 / 3.69 / 5.56 | 4.27 / 3.81 / 5.72 | 4.21 / 3.69 / 5.57 | 4.27 / 3.81 / 5.73 |
| Steel lands | 4.28 / 3.74 / 5.39 | 4.56 / 3.91 / 6.05 | 4.62 / 4.04 / 6.22 | 4.56 / 3.91 / 6.06 | 4.63 / 4.04 / 6.23 |
| Steel Z lands | 3.74 / 3.25 / 4.50 | 4.03 / 3.45 / 5.12 | 4.11 / 3.58 / 5.28 | 4.03 / 3.45 / 5.13 | 4.11 / 3.58 / 5.28 |
| 12 mm plates, steel Z lands | 3.39 / 1.79 / 4.25 | 3.61 / 1.85 / 4.69 | 3.67 / 1.89 / 4.82 | 3.61 / 1.86 / 4.70 | 3.67 / 1.89 / 4.83 |
| Z bars | 3.57 / 3.80 / 4.41 | 3.84 / 4.08 / 5.01 | 3.91 / 4.26 / 5.16 | 3.84 / 4.08 / 5.01 | 3.91 / 4.27 / 5.16 |
| 12 mm plates, Z bars | 2.92 / 3.11 / 4.40 | 3.09 / 3.30 / 4.88 | 3.13 / 3.42 / 5.03 | 3.09 / 3.30 / 4.89 | 3.13 / 3.42 / 5.03 |

Typical cuts at the table centre, structure plus spindle bearings, lateral deflection in µm (the 6 mm cutter's own bending in brackets):

| Cut | Force | Starter | Metal | Steel lands | Steel Z lands | Z bars | 12 mm, steel lands | 12 mm, steel Z lands | 12 mm, Z bars |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Aluminium finishing, 6 mm, 0.2 mm radial | 30 N | 29 (+7) | 9 (+7) | 9 (+7) | 10 (+7) | 9 (+7) | 16 (+7) | 17 (+7) | 11 (+7) |
| Aluminium adaptive, 6 mm, 0.6 mm radial, 12 deep | 140 N | 136 (+33) | 43 (+33) | 41 (+33) | 47 (+33) | 43 (+33) | 76 (+33) | 82 (+33) | 51 (+33) |
| Mild steel adaptive, 6 mm, 0.3 mm radial, 6 deep | 120 N | 116 (+28) | 37 (+28) | 35 (+28) | 40 (+28) | 37 (+28) | 65 (+28) | 70 (+28) | 44 (+28) |
| Drilling 6 mm in aluminium, axial | 300 N | 175 | 71 | 66 | 77 | 78 | 72 | 81 | 78 |

The forces are estimates from specific cutting force and chip thickness for those cuts; scale the deflections with your own.

## What the numbers say

1. **Steel lands under every rail make the stiffest build**: 9, 6 and 9 % above the aluminium lands in X, Y and Z. Most of the gain is at the bridge: the stiffer and wider land spreads each X rail's load over more of the bridge's 5 mm front wall (that wall's share of the Y deflection falls from 3.2 to 2.3 µm per 100 N).
2. **Steel Z lands with X and Y spaced** gain 8, 2 and 5 % over the spaced build and stay 5 to 9 % below the aluminium lands. The Z lands stiffen the saddle side of the Z guides; the X lands, which this build does not have, are worth more.
3. **On the 12 mm plates no land helps Y much** (1.76 to 1.94 N/µm whatever the lands). A fore-and-aft force bends the 12 mm spindle plate between the clamp and the upper Z blocks and tilts the lower blocks: 34 of the 56 µm per 100 N on the steel Z build. The lands are on the other side of the Z blocks. Stiffening the spindle plate itself is what would recover Y, and the Z bars do that (13).
4. **Grout: most of the gain comes from the bridge and columns.** Option 1 (59 kg) adds 7, 5 and 12 % on the metal build; the Y beams and spine (option 2, 137 kg) add a little more, through the Y beam walls under the Y rails; base ties 3 and 4 (option 3) add nothing measurable, and option 4 is option 2 with 63 kg more. The model counts the grout's stiffness in the tubes and behind the walls under the rails and brackets, not behind the walls at the frame's bolted joints, so options 2 to 4 may do somewhat better than shown.
5. **Grout raises the first structural resonance by 4 to 8 Hz** (metal: 86 to 92 Hz) and lowers the whole machine's bounce on its stand from about 24 to 18 Hz (200 kg more on the same joists). Grout also damps; the model has no damping.
6. **At a table end the table dominates in every build**, grout or not: the slats overhang the bearers by 112.5 mm and the bearers overhang the Y blocks by 70 mm. Heavy cuts and drilling are stiffest between the bearers (table Y −98 to +102) and between the rails (X ±150).
7. **The metal build's centre deflection is spread over many parts**, in µm per 100 N: X: X drive 4.1, X blocks 2.8, clamp grip 2.6, Z blocks 2.3, X rails 2.0; Y: spindle plate 6.3, Y drive 4.1, bridge wall under the X rails 3.2, Z blocks 2.7, clamp grip 2.6; Z: bridge wall 3.5, Z drive 3.2, columns 3.2.
8. **Bonding or screwing the 24 mm plate's two laminations matters**: left loose, the Y stiffness falls by about a third (metal 3.53 to 2.42 N/µm). With Z bars it falls only 2 % (3.80 to 3.73).
9. **4 mm RHS walls** cost about 9, 13 and 21 % in X, Y and Z.
10. **The drives are 20 to 31 N/µm axially**; in each, the FK12 bearings (75 N/µm) and the screw shaft are the soft parts.
11. **Self-weight is small and faced away**: the tool's sag varies by about 3.5 µm over the travel on the metal builds. A 20 kg vice and work sinks the table about 8 µm at the centre and 120 µm at a corner.
12. **The lowest structural resonance is the saddle top rocking fore and aft with the Z motor**: 86 Hz on the metal build and with steel lands, 79 with the pads or steel Z lands, 77 with Z bars (their 1.1 kg more on the Z slide); the 12 mm builds' shorter saddle puts it at 86 to 99 Hz, the Z slide rocking. Frame tubes empty.
13. **Z bars recover the 12 mm plates' Y.** One 44 × 200 × 16 steel bar per Z rail, joining its two Z blocks and screwed to the spindle plate at seven rows, ribs the plate where a fore-and-aft force bent it: Y rises 77 % over the 12 mm spaced build (1.76 to 3.11 N/µm) and Z 11 %; on the 24 mm plates Y rises 19 % to 3.80, the highest of any build. X hardly moves (+3 to 5 %): lands under the X rails remain worth more for X and Z. The figures assume the screws hold the bar by friction; a bar bonded all along gives 3.36 / 3.21 / 4.45 on 12 mm, one free to slip 2.91 / 2.47 / 4.26 ([zbar/README.md](../zbar/README.md)).

## The owner's options on the chosen build (model only)

Asked on 9 December 2026, after choosing a build, and measured in the model only: none of these is in the recipes. **Config 1** is that build: 12 mm plates, a steel pad under each X and Y block with the rails on the tubes, Z bars bonded and screwed to the spindle plate, grout in the bridge and both columns. **Config 2** adds a 44 × 16 steel bar joining the two blocks on each X and Y rail, as the Z bars do (X: 158 long, bonded and screwed to the saddle; Y: the length of the bed less 5 mm at each end, the bearers or the bed screwed to it). On either, three uses of the owner's 6 mm steel sheet (450 × 900, on hand):

- **Steel bed**: two 6 mm sheets bonded and screwed into one 440 × 450 plate, faced to 11 mm, on two 440 × 44 × 16 steel bars along Y over each rail's blocks, in place of the slats, bearers and hardboard. On config 2 the bars stand on the Y bars, the two bonded into one 32 mm bar: the second 16 mm is what lifts the bed clear of the Y nut housing (top Z 250) and motor bracket (top Z 260).
- **Y plate**: one 450 × 900 × 6 sheet over the three Y tubes from their front end to Y 476; the Y rails, screw supports, motor bracket and table stand on it, 6 mm higher, and the Y motor overhangs its back end.
- **X plate**: as run on 9 December 2026, one 150 × 900 × 6 plate on the bridge front wall under both X rails, centred on them (the 1000 mm rails overhang it 50 mm at each end), with the head where it was. Since 10 December the plate covers the bridge's whole front (1040 × 150 × 6) and the head stands 6 mm forward on it; the rows below are kept as run ([The X plate as built](#the-x-plate-as-built-10-december-2026), old against new).

Stiffness, N/µm, X / Y / Z. *Table end*: the weakest of six poses with the 100 mm work block flush with the end of each option's own table (the steel bed is 450 long, the slats 480) and the tool 108 mm above it. Cuts: a 140 N aluminium roughing pass (lateral) and 6 mm drilling at 300 N (axial), structure plus spindle bearings. *Table on Y*: what moves on the Y blocks, less the blocks and the nut. [options.md](options.md) has every row's exact comment, the middle-of-table poses, all the cuts, six modes each and where the deflection comes from; [options.json](options.json) has all ten poses of each.

| No. | Config | Centre | vs 1, % | Table end | vs 1, % | Roughing / drilling at the table end, µm | First mode | Table on Y |
|---|---|---|---|---|---|---|---|---:|
| 1 | Config 1 (as chosen), slat table | 3.58 / 3.42 / 4.95 | – | 1.32 / 1.58 / 1.91 | – | 109 / 167 | 91 Hz | 12.6 kg |
| 2 | Config 2: config 1 with X and Y block bars | 3.76 / 3.44 / 4.97 | +5 / +1 / +0 | 1.45 / 1.78 / 2.09 | +9 / +13 / +10 | 100 / 153 | 91 Hz | 17.8 kg |
| 3 | 1 with the steel bed | 3.87 / 3.55 / 5.24 | +8 / +4 / +6 | 2.52 / 2.39 / 2.80 | +90 / +52 / +47 | 62 / 117 | 91 Hz | 22.0 kg |
| 4 | 1 with the Y plate | 3.73 / 3.60 / 5.17 | +4 / +6 / +5 | 1.44 / 1.71 / 2.14 | +8 / +8 / +12 | 101 / 150 | 92 Hz | 12.6 kg |
| 5 | 1 with the steel bed and Y plate | 4.00 / 3.74 / 5.50 | +12 / +9 / +11 | 2.69 / 2.56 / 3.23 | +103 / +63 / +70 | 58 / 103 | 92 Hz | 22.0 kg |
| 6 | 2 with the steel bed | 4.09 / 3.58 / 5.29 | +14 / +5 / +7 | 2.77 / 2.69 / 2.99 | +109 / +70 / +57 | 56 / 110 | 91 Hz | 26.8 kg |
| 7 | 2 with the Y plate | 3.92 / 3.63 / 5.19 | +9 / +6 / +5 | 1.57 / 1.94 / 2.38 | +19 / +23 / +25 | 93 / 136 | 91 Hz | 17.8 kg |
| 8 | 2 with the steel bed and Y plate | 4.23 / 3.77 / 5.55 | +18 / +10 / +12 | 2.95 / 2.88 / 3.48 | +122 / +82 / +82 | 52 / 96 | 91 Hz | 26.8 kg |
| 9 | 1 with the X plate | 3.68 / 3.64 / 5.32 | +3 / +6 / +8 | 1.34 / 1.60 / 1.96 | +1 / +2 / +3 | 108 / 163 | 94 Hz | 12.6 kg |
| 10 | 1 with the steel bed and X plate | 3.99 / 3.79 / 5.66 | +11 / +11 / +15 | 2.56 / 2.45 / 2.91 | +94 / +55 / +53 | 61 / 113 | 94 Hz | 22.0 kg |
| 11 | 1 with the Y and X plates | 3.84 / 3.85 / 5.58 | +7 / +13 / +13 | 1.45 / 1.74 / 2.21 | +9 / +10 / +16 | 100 / 146 | 95 Hz | 12.6 kg |
| 12 | 1 with the steel bed, Y plate and X plate | **4.12 / 4.00 / 5.96** | +15 / +17 / +21 | **2.74 / 2.63 / 3.39** | +107 / +67 / +78 | 57 / 99 | 95 Hz | 22.0 kg |
| 13 | 2 with the X plate | 3.87 / 3.66 / 5.35 | +8 / +7 / +8 | 1.47 / 1.82 / 2.16 | +11 / +15 / +13 | 99 / 149 | 94 Hz | 17.8 kg |
| 14 | 2 with the steel bed and X plate | 4.22 / 3.82 / 5.72 | +18 / +12 / +16 | 2.82 / 2.76 / 3.12 | +113 / +75 / +64 | 54 / 106 | 94 Hz | 26.8 kg |
| 15 | 2 with the Y and X plates | 4.04 / 3.88 / 5.61 | +13 / +13 / +13 | 1.59 / 1.98 / 2.47 | +20 / +25 / +29 | 92 / 132 | 94 Hz | 17.8 kg |
| 16 | 2 with the steel bed, Y plate and X plate | **4.37 / 4.04 / 6.03** | +22 / +18 / +22 | **3.00 / 2.97 / 3.66** | +127 / +88 / +92 | 51 / 92 | 94 Hz | 26.8 kg |
| A | 1, the bed plate on crossbars instead | 3.88 / 3.52 / 5.16 | +8 / +3 / +4 | 2.22 / 1.70 / 2.35 | +68 / +8 / +23 | 86 / 137 | 91 Hz | 22.1 kg |
| B | 1, the bed plate on four bars | 3.91 / 3.68 / 5.36 | +9 / +8 / +8 | 2.67 / 2.52 / 2.93 | +102 / +60 / +54 | 59 / 112 | 91 Hz | 26.8 kg |
| C | 1, a steel sandwich bed instead | 3.93 / 3.54 / 5.50 | +10 / +4 / +11 | 3.12 / 2.63 / 3.07 | +135 / +67 / +61 | 57 / 108 | 91 Hz | 29.0 kg |
| D | 1, the sandwich and the Y plate | 4.05 / 3.70 / 5.79 | +13 / +8 / +17 | 3.31 / 2.80 / 3.56 | +150 / +78 / +87 | 53 / 94 | 92 Hz | 29.0 kg |
| 1-4 | 1 on 4 mm RHS instead of 5 | 3.31 / 2.91 / 4.00 | -8 / -15 / -19 | 1.25 / 1.46 / 1.59 | -6 / -7 / -17 | 116 / 199 | 83 Hz | 12.6 kg |
| 16-4 | 16 on 4 mm RHS instead of 5 | 4.21 / 3.81 / 5.50 | +18 / +12 / +11 | 2.91 / 2.85 / 3.32 | +119 / +81 / +74 | 53 / 100 | 90 Hz | 26.8 kg |

1. **The steel bed is the option that matters, at the table's ends and sides**: on config 1 it raises the table end by 90, 52 and 47 % (roughing there deflects 62 µm instead of 109) and the centre by 8, 4 and 6 %. It adds 9.4 kg to the table on Y (12.6 to 22 kg) and its fore-and-aft mode falls from 172 to 139 Hz, still well above the first mode.
2. **The bed's bars should run along Y, over the blocks.** The same plate on 50 × 16 crossbars where the aluminium bearers are (row A) is 12, 29 and 16 % weaker at the table end: lengthwise bars carry the plate out towards its ends, where the crossbars leave it overhanging 100 mm. Two more bars as ribs (row B) add only 5 or 6 %. The sandwich (rows C and D, the two sheets spaced 16 mm apart on four bars) is 24 % stiffer in X at the table end, 10 % in Y and Z, for 7 kg more and twice the cutting and bonding.
3. **The block bars add 7 to 13 % at the table end and 5 or 6 % in X at the centre**, whichever bed; Y and Z at the centre hardly move. They put 1.75 kg more on the X slide and 5 kg more on the table.
4. **The Y plate adds 3 to 6 % at the centre and 7 to 16 % at the table end**, through the tube walls under the Y rails, with no mass on any moving part. It raises everything on the Y base by 6 mm and the Y rails then follow the sheet's flatness.
5. **The X plate adds 3, 6 and 8 % at the centre and raises the first resonance from 91 to 94 Hz**, the only option that moves it (in that mode the saddle and Z slide rock fore and aft on the X rails, and the plate stiffens the bridge wall under them). At the table end it adds 1 to 4 %: there the table dominates.
6. **All three on config 1 (row 12)**: 4.12 / 4.00 / 5.96 at the centre (+15, +17 and +21 %) and 2.74 / 2.63 / 3.39 at the table end (+107, +67 and +78 %); roughing at the table end 57 µm and drilling 99 µm instead of 109 and 167. **With the block bars as well (row 16)**: 4.37 / 4.04 / 6.03 and 3.00 / 2.97 / 3.66 (+22, +18, +22 % and +127, +88, +92 %), roughing 51 µm, for 4.8 kg more on the table and 1.75 kg on the X slide.
7. **The steel bed's top is lower than today's.** Faced, it is at Z 273 (279 with the Y plate), below the tool's lowest reach (Z 282) and 11 mm below today's hardboard, so it needs a sacrificial board of at least 10 mm on top. The model keeps the tool at the same height, so on the steel bed the work block is 11 mm taller than on the slats, which slightly understates the bed.
8. **On 4 mm RHS** (every frame tube 150 × 100 × 4) config 1 loses 8, 15 and 19 % at the centre and 6, 7 and 17 % at the table end, and its first mode falls from 91 to 83 Hz. Row 16 loses only 4, 6 and 9 % at the centre and 3, 4 and 9 % at the table end (first mode 94 to 90 Hz): the Y and X plates stiffen the very walls the thinner tube loses. Row 16 on 4 mm is still 18, 12 and 11 % above config 1 on 5 mm at the centre and 119, 81 and 74 % at the table end.
9. **An 8 mm plate instead of the laminate (one-off, [oneoff_bed8.py](oneoff_bed8.py), not an option).** The same two 44 × 16 bars along Y, only the plate changed. Against the bonded 2 × 6 mm laminate faced to 11 mm, one 8 mm plate loses 3, 8 and 5 % at the centre and 25, 12 and 10 % at the table end on config 1 (21, 10 and 7 % on row 16); the loss is in X at the sides and ends, where the plate overhangs the bars by 70 mm and bends on its own. It is still 43, 33 and 32 % above the slats at the table end. It saves 4.7 kg on the table, the bed's own mode rises from 139 to 151 Hz and the first mode does not move. Faced to 7 mm it loses about a third at the table end, the same as the laminate would if its sheets were only screwed and not bonded: the bond is worth as much as 4 mm of steel. Its top is at Z 270 (3 mm lower than the laminate), so the sacrificial board must be at least 13 mm.

| Build | Plate | Centre | vs laminate, % | Middle | vs laminate, % | Table end | vs laminate, % | Table end vs 1, % | Roughing / drilling at the table end, µm | First mode | Table on Y |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | laminate, bonded, 11 mm | 3.87 / 3.55 / 5.24 | | 2.96 / 2.84 / 3.73 | | 2.52 / 2.39 / 2.80 | | +90 / +52 / +47 | 62 / 117 | 91 Hz | 22.0 kg |
| 3 | 8 mm, as rolled | 3.77 / 3.28 / 4.98 | -3 / -8 / -5 | 2.33 / 2.54 / 3.51 | -22 / -10 / -6 | 1.89 / 2.10 / 2.51 | -25 / -12 / -10 | +43 / +33 / +32 | 77 / 130 | 91 Hz | 17.3 kg |
| 3 | 8 mm faced to 7 | 3.69 / 3.10 / 4.81 | -5 / -13 / -8 | 2.02 / 2.33 / 3.38 | -32 / -18 / -9 | 1.63 / 1.97 / 2.38 | -35 / -18 / -15 | +23 / +25 / +25 | 89 / 136 | 91 Hz | 15.7 kg |
| 3 | laminate, not bonded | 3.70 / 3.11 / 4.83 | -4 / -12 / -8 | 2.05 / 2.33 / 3.39 | -31 / -18 / -9 | 1.66 / 2.04 / 2.43 | -34 / -15 / -13 | +25 / +29 / +27 | 88 / 134 | 91 Hz | 22.0 kg |
| 16 | laminate, bonded, 11 mm | 4.37 / 4.04 / 6.03 | | 3.38 / 3.21 / 4.45 | | 3.00 / 2.97 / 3.66 | | +127 / +88 / +92 | 51 / 92 | 94 Hz | 26.8 kg |
| 16 | 8 mm, as rolled | 4.27 / 3.75 / 5.73 | -2 / -7 / -5 | 2.68 / 2.86 / 4.19 | -21 / -11 / -6 | 2.36 / 2.66 / 3.40 | -21 / -10 / -7 | +78 / +68 / +78 | 63 / 98 | 94 Hz | 22.2 kg |
| 16 | 8 mm faced to 7 | 4.19 / 3.54 / 5.53 | -4 / -12 / -8 | 2.35 / 2.61 / 4.03 | -31 / -19 / -9 | 2.07 / 2.40 / 3.27 | -31 / -19 / -11 | +56 / +52 / +72 | 71 / 102 | 94 Hz | 20.6 kg |
| 16 | laminate, not bonded | 4.20 / 3.54 / 5.54 | -4 / -12 / -8 | 2.36 / 2.61 / 4.04 | -30 / -19 / -9 | 2.09 / 2.42 / 3.29 | -30 / -18 / -10 | +58 / +53 / +72 | 70 / 101 | 94 Hz | 26.8 kg |

*Not bonded* models the two sheets as bending separately ((6³ + 5³)^⅓ = 6.99 mm) with the mass of 11 mm; it also cuts their in-plane stiffness to 6.99 mm, so it is slightly pessimistic. *Middle*: the weakest pose at TableY 0. Cuts as in the table above.

10. **Config 2 with no grout (one-off, [oneoff_fill.py](oneoff_fill.py), 10 Dec 2026).** The configurator's *easy metal build* (12 mm plates, X and Y block bars, Z bars, aluminium slats, no lands, no plates, frame tubes empty) is row 2 without the 59 kg of grout in the bridge and columns. Leaving the grout out costs 7, 6 and 10 % at the centre and 2, 2 and 5 % at the table end, where the table dominates; it is still 7, 11 and 5 % stiffer at the table end than config 1 with its grout. The first resonance falls from 91 to 86 Hz (the same mode, the Z slide; grout raises it 4 to 8 Hz on every build, point 5 under *What the numbers say*) and the bounce on the stand rises from 20 to 25 Hz, the frame being 59 kg lighter. Roughing at the table end deflects 102 µm instead of 100.

| No. | Build | Centre | vs row 2, % | Middle | vs row 2, % | Table end | vs row 2, % | Table end vs 1, % | Roughing / drilling at the table end, µm | First mode | On the stand | Table on Y | Comments |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | Config 2, grout fill 1 (bridge and columns, 59 kg): options.json row 2 | 3.76 / 3.44 / 4.97 | – | 1.81 / 2.68 / 3.20 | – | 1.45 / 1.78 / 2.09 | – | +9 / +13 / +10 | 100 / 153 | 91 Hz | 20 Hz | 17.8 kg | As in the options table above. Configurator `M-12-B-B-Z-G1-SL-Y0-X0`, CAD stage `zbar12-B-SL-Y0-X0`. |
| 2/G0 | Config 2, grout fill 0 (frame tubes empty): oneoff-fill.json `c2g0` | 3.51 / 3.23 / 4.46 | -7 / -6 / -10 | 1.76 / 2.59 / 2.98 | -3 / -3 / -7 | 1.42 / 1.74 / 1.99 | -2 / -2 / -5 | +7 / +11 / +5 | 102 / 160 | 86 Hz | 25 Hz | 17.8 kg | Owner request 10 Dec 2026, the configurator's featured *easy metal build*: configurator `M-12-B-B-Z-G0-SL-Y0-X0`, CAD stage `zbar12-B-SL-Y0-X0` with no grout. Model, poses and table ends as row 2; only the grout differs. |

## The X plate as built (10 December 2026)

Two changes on 10 December 2026, both to follow the CAD:

- **The plate.** By the owner's request it now covers the bridge's whole front: 6 mm steel from X −632 to 408 (1040 × 150 × 6, 7.3 kg), in place of the 900 long plate at X −570 to 330 (6.4 kg). The X rails, the BF12 and the MBA12-C sit straight on it, with no packs; the MBA12-C, until then on a pack beyond the plate's end and modelled on the wall alone, now stands on plate and wall like the rails (`machine.XPLATE`). It is two pieces butted at X 268: 900 long from X −632 (the BF12 and most of both rails) and 140 to X 408 (the MBA12-C and the right X stop terminal). The joint falls between the rail screws at X 240 and 300, both pieces are faced across it after fitting (a step under 0.02 mm), and ten countersunk M5 hold them to the wall, eight and two. **Assumption:** the model takes the two pieces as one continuous plate, the screws and the rails across the joint making them act as one. Cutting the plate's strips along X at the joint (`XPLATE["joint"] = 268.0`, nothing carried across the butt) changes no stiffness on rows 9 and 16 by more than 0.006 %, so the assumption does not matter. [x_plate.py](../x_plate.py) is being redrawn to match.
- **The head.** The plate stands the X rails 6 mm proud of the wall, and the CAD moves everything they carry forward with them: the X blocks, the saddle, the Z rails, blocks and bars, the spindle plate, the clamp, the spindle and the tool, and the X drive. Until 10 December the model put the plate under the rails but left the head where it was. It now moves the head 6 mm forward (every body named *X …* or *Z …* and `machine.HEAD_BODIES`), the plate a rigid spacer between each rail or bracket and the wall. `check_codes.py` compares the moved geometry with the eight built X-plate recipes: none of the 60 to 66 bodies the model reads differs. The work block follows the spindle, 6 mm further forward too.

The effect is small, and nearly all of it is the head's move: at the centre X loses 1.6 to 2.0 % and Z 0.4 to 0.7 %, and Y gains 0.5 to 0.9 %; at the table end nothing changes by more than 0.02 N/µm; the first mode falls by 0.2 to 0.4 Hz. The longer plate on its own adds 0.05 to 0.12 % at the centre (X) and up to 0.24 % at the table end (Z), and its extra kilogram takes 0.1 or 0.2 Hz off the first mode.

The options rows above were run on 9 December with the 900 plate and the head where it was, and are kept as they were (options.json, options.md and the options table; [feeds_speeds.py](../cutting/feeds_speeds.py) reads row 16-4). [sweep.jsonl](sweep.jsonl) has every X-plate code with the new plate and the move, and `python stiffness/options.py c1x c1bedx c1platex c1all c2x c2bedx c2platex c2all c2allw4` would rerun these rows with them. Old: the 900 plate, head not moved; new: the 1040 plate, head and work block 6 mm forward. N/µm, X / Y / Z:

| Row | Code | Centre, old | Centre, new | Middle, old | Middle, new | Table end, old | Table end, new | First mode, old / new | Comments |
|---|---|---|---|---|---|---|---|---|---|
| 9 | `M-12-P-P-Z-G1-SL-Y0-X1` | 3.68 / 3.64 / 5.32 | 3.62 / 3.67 / 5.30 | 1.80 / 2.69 / 3.31 | 1.80 / 2.70 / 3.29 | 1.34 / 1.60 / 1.96 | 1.34 / 1.60 / 1.95 | 94.3 / 94.0 Hz | options.json `c1x`: config 1 with the X plate |
| 10 | `M-12-P-P-Z-G1-SB-Y0-X1` | 3.99 / 3.79 / 5.66 | 3.93 / 3.81 / 5.63 | 3.03 / 2.92 / 3.94 | 3.03 / 2.94 / 3.92 | 2.56 / 2.45 / 2.91 | 2.56 / 2.45 / 2.90 | 94.3 / 94.0 Hz | options.json `c1bedx`: config 1 with the steel bed and X plate |
| 11 | `M-12-P-P-Z-G1-SL-Y1-X1` | 3.84 / 3.85 / 5.58 | 3.77 / 3.88 / 5.56 | 1.96 / 2.90 / 3.62 | 1.95 / 2.91 / 3.59 | 1.45 / 1.74 / 2.21 | 1.45 / 1.74 / 2.20 | 94.7 / 94.4 Hz | options.json `c1platex`: config 1 with the Y and X plates |
| 12 | `M-12-P-P-Z-G1-SB-Y1-X1` | 4.12 / 4.00 / 5.96 | 4.06 / 4.03 / 5.92 | 3.22 / 3.14 / 4.38 | 3.22 / 3.17 / 4.35 | 2.74 / 2.63 / 3.39 | 2.74 / 2.63 / 3.37 | 94.7 / 94.4 Hz | options.json `c1all`: config 1 with the steel bed, Y plate and X plate |
| 13 | `M-12-B-B-Z-G1-SL-Y0-X1` | 3.87 / 3.66 / 5.35 | 3.79 / 3.69 / 5.33 | 1.84 / 2.76 / 3.35 | 1.83 / 2.76 / 3.33 | 1.47 / 1.82 / 2.16 | 1.46 / 1.81 / 2.15 | 94.1 / 93.7 Hz | options.json `c2x`: config 2 with the X plate |
| 14 | `M-12-B-B-Z-G1-SB-Y0-X1` | 4.22 / 3.82 / 5.72 | 4.15 / 3.84 / 5.69 | 3.17 / 2.99 / 3.99 | 3.17 / 3.01 / 3.97 | 2.82 / 2.76 / 3.12 | 2.82 / 2.75 / 3.11 | 94.0 / 93.7 Hz | options.json `c2bedx`: config 2 with the steel bed and X plate |
| 15 | `M-12-B-B-Z-G1-SL-Y1-X1` | 4.04 / 3.88 / 5.61 | 3.96 / 3.90 / 5.58 | 2.00 / 2.98 / 3.67 | 1.99 / 2.98 / 3.63 | 1.59 / 1.98 / 2.47 | 1.59 / 1.97 / 2.46 | 94.4 / 94.1 Hz | options.json `c2platex`: config 2 with the Y and X plates |
| 16 | `M-12-B-B-Z-G1-SB-Y1-X1` | 4.37 / 4.04 / 6.03 | 4.30 / 4.06 / 5.99 | 3.38 / 3.21 / 4.45 | 3.38 / 3.23 / 4.42 | 3.00 / 2.97 / 3.66 | 3.00 / 2.96 / 3.64 | 94.4 / 94.1 Hz | options.json `c2all`: config 2 with the steel bed, Y plate and X plate |
| 16-4 | `M-12-B-B-Z-G1-SB-Y1-X1` on 4 mm RHS | 4.21 / 3.81 / 5.50 | 4.15 / 3.84 / 5.47 | 3.27 / 3.08 / 4.03 | 3.27 / 3.11 / 4.01 | 2.91 / 2.85 / 3.32 | 2.91 / 2.85 / 3.31 | 90.1 / 89.9 Hz | options.json `c2allw4`: row 16 with every frame tube 150 × 100 × 4 |

## Every combination (phase D, 10 December 2026)

Every configuration the configurator offers gets its own FE run: no estimates, no interpolation. [sweep.py](sweep.py) reads the codes at run time from the configurator's statuses (`configurator/site/models/partsets.json` if it lists every code's status, else `configurator/tools/compose-fixtures/statuses.json`), takes every metal or starter code whose status is *built*, *composable* or *needs-partset*, times the five grout fills, and runs each one. Codes the configurator adds later are picked up by the next run.

- **The build.** `Build.from_code(code)`: the X, Y and Z supports each from their own code token (A aluminium land, S steel land, P steel pad, B block bar on X or Y, Z bar on Z), 12 or 24 mm plates, the bed, the grout fill and the Y and X plates. A code no stage builds is composed: the built stage with the same build and plates that matches most of its supports, with each other axis's rails, lands, blocks (and Z bars) from a built stage with that support (`machine.geometry`; `check_codes.py` checks that every body the model reads, other than the supports, is the same in every stage with the same plates, that a built code recomposes to its own recipe, and that the two steel Z builds recompose from others with no difference). The X block bar is 158 mm long on 12 mm plates and 166 on 24 (the X pads' outer ends, as `block_bars.py` draws it).
- **Model and poses.** Those of the options study ([options.py](options.py), `options.measure`): nominal stiffnesses, 5 mm RHS, the Z bars bonded and screwed, the ten poses with the work block flush with each end of the code's own table, centred on the spindle (Y 26 on 12 mm plates, 2 on 24 mm, 6 less with the X plate). The X plate is the 1040 mm one with the head 6 mm forward on it ([The X plate as built](#the-x-plate-as-built-10-december-2026)).
- **What each line holds.** Stiffness at the centre, the middle and the table end with their weakest poses, all ten poses, six modes on a rigid bench, the bounce on the stand, the table mass, the cuts at the centre and the table end, the solver, the model version, the sha256 of machine.py and fe.py, and the time.
- **What the model cannot represent yet.** On 10 December 2026 phase D refused, with what it lacked, the starter with any option, the plywood deck on the metal build, Y block bars under the SC or SW bed and a steel bed on land-raised Y blocks; phase D2 models all four ([The four new families](#the-four-new-families-phase-d2-10-december-2026)), and only the starter on 12 mm plates is refused. Such a code gets a line `{"code", "skipped": "model lacks ..."}` and the run goes on. On 10 December 2026 the configurator offered none of them.
- **Reruns.** `python -B stiffness/sweep.py` runs only what has no result from the current model (new codes, skipped ones, errors) and rewrites sweep.md; change `MODEL` in sweep.py when the model changes and everything is run again. `--report` rewrites sweep.md only.
- **Solver.** scipy's sparse LU, once per model, for every load case and breakdown; the modes with scipy's `eigsh` on the same flexibility form as before. Before it became the default every stored row was run both ways ([Checks of the solver](#checks-of-the-solver)).
- **Results of the run (10 December 2026).** All 6405 codes were solved: 0 skipped, 0 errors, none left to run. The run took 2422 s (40.4 min) of wall time on 12 processes with 2 threads each (about 2.6 codes a second), 8.07 h of process time; the same run with the numpy solver would have taken some 17 times longer ([Checks of the solver](#checks-of-the-solver)). sweep.jsonl holds one line per code (11.7 MB), sweep.md the rankings, main effects and interactions. Every code is unique and no value is NaN. Three codes rebuilt by hand from the stages reproduce the rows above: M-24-A-A-A-G0-SL-Y0-X0 centre 3.92 / 3.53 / 4.95, M-24-S-S-S-G0-SL-Y0-X0 4.28 / 3.74 / 5.39, M-24-P-P-P-G0-SL-Y0-X0 3.47 / 3.18 / 4.30. The weakest table-end axis spans 0.27 to 3.95 N/µm, median 1.69. The Z bars rows differ from the first tables on purpose: those use the stage default (Z bars joined by their screw rows, centre 3.57 / 3.80 / 4.41 on `M-24-P-P-Z-G0-SL-Y0-X0`), the sweep and the options study the bonded-and-screwed bar (`zbar="composite"`, 3.71 / 3.83 / 4.42 on the same code), as in options.py.

| Row | Code | Table end X / Y / Z, N/µm | Centre X / Y / Z | First mode | Comments |
|---|---|---|---|---|---|
| Stiffest | `M-24-S-P-Z-G4-SW-Y1-X1` | 4.10 / 3.95 / 4.59 | 5.37 / 5.61 / 7.63 | 91 Hz | The 2026-12-10 model, scipy, the 1040 mm X plate with the head 6 mm forward; 24 mm plates, steel X lands, Z bars, grout fill 4, steel sandwich bed, Y plate and X plate |
| Stiffest with no Y or X plate | `M-24-S-P-Z-G4-SW-Y0-X0` | 3.87 / 3.67 / 3.89 | 5.18 / 4.74 / 6.97 | 90 Hz | Same model; the same machine without the two plates, 35th overall |
| Softest metal | `M-12-A-P-P-G0-SL-Y0-X0` | 1.23 / 1.13 / 1.80 | 2.88 / 1.82 / 4.29 (middle) | 92 Hz | Same model; 12 mm plates, aluminium X lands, empty frame, aluminium slats, no plates. Two other 12 mm builds are within 0.01 N/µm (`M-12-P-P-P-G0-SL-Y0-X0` 1.20 / 1.13 / 1.75) |
| Softest of all | `P-24-A-A-A-G0-DK-Y0-X0` | 0.29 / 0.27 / 0.41 | 1.20 / 1.06 / 1.82 | 69 Hz | Same model; the plywood starter, the same numbers as its row in the first table |

What each option moves (mean over every pair of codes that differ in that option only, weakest table-end axis; the range is in sweep.md, the 2026-12-10 model, scipy):

| Option | Weakest table-end axis | Comments |
|---|---|---|
| Bed: steel sandwich / plate on four bars / steel bed on two bars / plate on crossbars | +89 / +78 / +70 / +23 % | Against aluminium slats; mostly table-end X (+92 to +141 %) and Y (+49 to +63 %); the centre moves 3 to 12 % |
| Z bars | +26 % (+2 to +74) | Against Z steel pads; centre Y +62 %, table-end Y +34 %, first mode -2 % |
| Grout fill 4 / 2 / 3 / 1 | +4.6 / +4.6 / +2.2 / +2.2 % | Against the empty frame; fills 3 and 1 and fills 4 and 2 are twins; first mode +4 to +6 % |
| Y block bars / steel lands / aluminium lands | +8.1 / +4.4 / +2.2 % | Against Y steel pads; the Y plate is +6.3 % on top |
| X steel lands / aluminium lands / block bars | +2.6 / +1.2 / +0.3 % | Against X steel pads; centre X +10 / +4 / +3 %; the X plate is +1.5 % (centre Z +7 %, Y +6 %) |
| Z steel lands / aluminium lands | +5.5 / +4.7 % | Against Z steel pads; centre X +17 / +14 % |

The bed is the biggest lever and the Z bars the next; the rest are single figures. The strongest interaction is Z bars with a steel bed (+14 to +27 % beyond the product of the two effects); the Y lands on a Y plate lose 4 to 5 % of Z at the table end.

## The four new families (phase D2, 10 December 2026)

Four design streams proved families the configurator does not offer yet, each with an FE spec in its DESIGN.md. `Build.from_code` now models all of them, so every code the generator can compose gets a real FE run; only the starter on 12 mm plates (impossible) still raises `NotModelled`. Every code that was offered before gives the same numbers to the last bit: the 78 stored rows ([check_codes.py](check_codes.py) gate 1, after the X plate rows of options.json were rerun with the 1040 mm plate) and 36 codes of sweep.jsonl rerun by sweep.py (the starter at all five fills, five codes of each bed, six with block bars), every field identical; [check_fe.py](check_fe.py) passes.

| Family | Codes (× 5 fills) | What the model does | Comments |
|---|---:|---|---|
| s1: SB, S4, SC, SW straight on Y lands (Y = A or S) | 1024 | Nothing new: the Y rail on its land (rail and land composite, the land's foot on the tube wall), the blocks 16 mm higher, the bed at the same height (`BED["pad_top"]` is the block seat, the pad top or the block top, both Z 246). Only the guard went. | Stream 1 [DESIGN.md](../streams/s1-lands-bed/DESIGN.md) section 4. The pads' 1.06 kg is not in the model on either support, as before |
| s2: Y block bars (Y = B) under SC and SW | 256 | SC: the crossbars moved 50 mm out (`CROSSBAR_SHIFT`) onto the ends of 350 mm Y bars (table Y −173 to 177), two M5 at each crossing (6-DOF stiff spring), the four pads as risers (rigid, 0.276 kg each) the plate bears on in Z only. SW: a 250 mm bar per rail (−123 to 127), each block on its bar, the bar node rigid to the web node the riser stood on. `Assembly.ybar`, `bed_table`. | Stream 2 [DESIGN.md](../streams/s2-crossbar-bars/DESIGN.md) section 7, the owner's "moved" layout; the "kept" SC layout is not modelled |
| s3: the plywood deck (DK) on the metal build | 512 | The starter's continuous 18 mm deck (strips about 40 mm apart, keyed on the screw lines `DECK_SCREW_X` and 0, transverse members, half the plywood mass each way) over the slats' outline, on the unchanged aluminium bearers, joined to them only on the screw lines (the 12 M6 hold-downs and the 16 guide screws: the spec's nominal "screwed"). Cap as mass. | Stream 3 [DESIGN.md](../streams/s3-metal-deck/DESIGN.md) section 4. "Bonded" (every crossing) differs by under 3 % (stream 3) and is not a code |
| s4: the plywood starter (P-24) with every option | 1535 | The head's material follows the build (`head_metal`: plywood saddle and spindle plate on P), the table's the bed (`deck`, `ply_bearers`): DK keeps the starter's plywood table, SL and the steel beds take the metal build's table (`METAL_TABLE`, from the `metal` recipe, equal in every M stage). The X, Y and Z supports come from the M-24 stages (`geometry` pools them for P; stream 4 proved them equal). Z bars on the plywood plate have their screw rows at Z 545, 590, 615. Z rails straight on the plywood saddle (Z = P or Z) bear on it through a spring (`PLY_BEARING`). | Stream 4 [DESIGN.md](../streams/s4-starter-options/DESIGN.md) section 7. X1 uses the 1040 mm plate, the head 6 mm forward, as on M |

Assumptions of stream 4, as the spec leaves them open:

- **Z rails on plywood** (`PLY_BEARING`): normal stiffness per mm of rail ply_E/20 × 20 mm foot / 24 mm saddle (wood's through-thickness modulus about a twentieth of its bending one), roll the same pressure over the foot, stiff along and across. Nominal: 375 N/mm per mm. Aluminium or steel lands on the plywood stay rigid to it, as the starter's model always had them, so the Z = P and Z = Z penalty against Z = A is an upper bound of the difference.
- **X and Z bars on plywood** are bonded and screwed (composite), as on M and as the sweep runs the Z bars; the "screws" bracket of the spec (5 or 6 sleeved screws only) is not run. The Z bar screw rows (Z 545, 590, 615) move the plate grid's keys.
- **Plywood bracket.** The sweep runs nominal plywood, as for the starter. The soft and stiff variants (every PARAMS entry at its low or high value, plywood with them) give, for G1, centre X / Y / Z and table end:

| Code | Soft | Nominal | Stiff | Comments |
|---|---|---|---|---|
| `P-24-A-A-A-G1-DK-Y0-X0` | 0.77 / 0.69 / 1.31; end 0.21 / 0.19 / 0.30 | 1.22 / 1.07 / 1.90; end 0.29 / 0.27 / 0.42 | 1.82 / 1.54 / 2.56; end 0.38 / 0.37 / 0.55 | The starter as built; phase D2 model (machine.py ab4fea7612f9), options.measure, scipy |
| `P-24-A-A-P-G1-DK-Y0-X0` | 0.54 / 0.59 / 1.04; end 0.19 / 0.18 / 0.28 | 0.82 / 0.91 / 1.51; end 0.26 / 0.26 / 0.39 | 1.17 / 1.29 / 2.06; end 0.35 / 0.34 / 0.51 | Z rails straight on the plywood saddle: centre X −33 % against the starter, first mode 54 Hz against 72 |
| `P-24-B-B-Z-G1-SB-Y1-X1` | 1.22 / 1.55 / 1.67; end 1.07 / 1.28 / 1.25 | 1.86 / 2.39 / 2.37; end 1.56 / 1.86 / 1.73 | 2.59 / 3.35 / 3.18; end 2.07 / 2.49 / 2.28 | Every option on the starter; its M-24 twin gives 4.80 / 5.02 / 6.20, end 3.22 / 3.88 / 3.94: the plywood head halves it |

### Against the streams' prototypes

Each family's codes run through `Build.from_code` and the measurement the stream used (options.measure for streams 1 and 2, run_stiffness.summary_measure for stream 3), against the prototype's own numbers. N/µm, X / Y / Z; *end* the weakest table-end pose (stream 3: the weakest of the summary poses).

| Code | Phase D2 | Prototype | Difference | Comments |
|---|---|---|---|---|
| `M-12-P-A-Z-G1-SB-Y0-X0` | centre 3.94 / 3.65 / 5.23; end 2.55 / 2.49 / 3.11 | 3.94 / 3.65 / 5.23; 2.55 / 2.49 / 3.11 | 0.000 % | Phase D2 machine.py ab4fea7612f9, scipy, against stream 1 `fe_estimate.py` → `fe-estimate.json` (14:55, Build(tokens) on the phase D machine.py). Mode 91.3 Hz, table 22.0 kg both |
| `M-12-P-S-Z-G1-SB-Y0-X0` | 3.97 / 3.67 / 5.29; 2.63 / 2.56 / 3.23 | the same | 0.000 % | As above |
| `M-12-P-A-Z-G1-S4-Y0-X0` | 3.98 / 3.79 / 5.41; 2.71 / 2.62 / 3.25 | the same | 0.000 % | As above |
| `M-12-P-S-Z-G1-SC-Y0-X0` | 3.97 / 3.62 / 5.21; 2.31 / 1.78 / 2.66 | the same | 0.000 % | As above |
| `M-12-P-S-Z-G1-SW-Y0-X0` | 4.04 / 3.67 / 5.65; 3.34 / 2.81 / 3.60 | the same | 0.000 % | As above |
| `M-12-P-S-Z-G1-SB-Y1-X0` | 4.06 / 3.79 / 5.50; 2.80 / 2.68 / 3.51 | the same | 0.000 % | As above; all 15 rows of `fe-estimate.json` (10 on lands, 5 on pads) agree to 0.000 % in centre, middle and end |
| `M-12-P-B-Z-G1-SC-Y0-X0` | 3.89 / 3.52 / 5.13; middle 2.69 / 2.75 / 3.58; end 2.46 / 2.20 / 2.69 | the same | 0.000 % | Phase D2 against stream 2 `fe_s2.py` → `fe-s2.json` (15:03, machine.py 76bdadbb02c5), SC "moved". Modes 91.3 / 125.8 / 135.3 Hz and table 25.9 kg both |
| `M-12-P-B-Z-G1-SW-Y0-X0` | 3.93 / 3.54 / 5.51; 3.59 / 2.84 / 3.90; 3.16 / 2.69 / 3.12 | the same | 0.000 % | As above, SW with 250 mm bars; modes 91.3 / 104.5 Hz, 31.8 kg both |
| `M-12-P-P-Z-G1-DK-Y0-X0` | centre 2.42 / 2.10 / 3.45; between 0.58 / 0.96 / 1.71; weakest 0.15 / 0.16 / 0.14 | the same | 0.000 % | Phase D2 against stream 3 `fe_estimate.py` → `fe-estimate.json` (14:27), DK screwed; 90.9 Hz, stand 20.9 Hz both |
| `M-24-A-A-A-G1-DK-Y0-X0` | 3.05 / 2.26 / 3.69; 0.60 / 1.07 / 1.80; 0.21 / 0.21 / 0.21 | the same | 0.000 % | As above; 91.7 Hz, stand 20.1 Hz |
| `M-12-B-B-Z-G1-DK-Y0-X0` | 2.53 / 2.12 / 3.51; 0.59 / 1.05 / 1.75; 0.16 / 0.17 / 0.15 | the same | 0.000 % | As above, with block bars |
| `P-24-A-A-A-G1-SL-Y0-X0` | 1.42 / 1.46 / 2.72; end 0.88 / 1.01 / 1.56 | none (stream 4) | – | Its table equals `M-24-A-A-A-G1-SL-Y0-X0`'s body for body and in mass (12.6 kg); that twin gives 4.21 / 3.69 / 5.56, end 1.42 / 1.79 / 2.26. The starter as built (DK) 1.22 / 1.07 / 1.90, end 0.29 / 0.27 / 0.42, unchanged |

Every prototype is reproduced to the printed digits: the specs were built into machine.py as the prototypes built them.

### Running the families

`python -B stiffness/sweep.py --family=s1,s2,s3,s4` (or `--family=all`) runs every code of those families at all five fills (`FAMILIES` in sweep.py: 5120, 1280, 2560 and 7675 codes, 16 635 in all), appending to sweep.jsonl and skipping any code already there; `--codes=CODE,..` or `--codes=@file` runs a list the same way, `--sample=N` N codes of each family, `--out=PATH` another file. These runs write no sweep.md: once the generator offers the codes, `python -B stiffness/sweep.py --report` ranks them with the rest. At the phase D rate (about 2.6 codes a second on 12 processes) the four families take some 1.8 h.

Smoke test (`--family=all --sample=20 --out=<scratch>`, 10 December 2026): 80 codes in 49 s on 10 processes, every one solved.

| Family | Codes | Solved | Weakest table-end axis, N/µm | Weakest centre axis | First mode, Hz | Comments |
|---|---:|---:|---|---|---|---|
| s1 | 20 | 20 | 1.27 to 3.17 | 1.90 to 5.24 | 85.8 to 103.7 | Phase D2 model (machine.py ab4fea7612f9), scipy; softest `M-12-A-A-P-G0-SC-Y1-X0`, stiffest `M-24-A-S-P-G1-SW-Y0-X1`; status *excluded* until integrated |
| s2 | 20 | 20 | 1.48 to 3.82 | 1.88 to 4.37 | 83.0 to 101.7 | Same model; softest `M-12-B-B-P-G2-SC-Y0-X0`, stiffest `M-24-B-B-Z-G2-SW-Y1-X0` |
| s3 | 20 | 20 | 0.33 to 0.43 | 1.41 to 2.80 | 78.6 to 105.3 | Same model; the deck's 140 mm overhang sets every table end, whatever the supports (status *not-offered*) |
| s4 | 20 | 20 | 0.27 to 1.59 | 0.81 to 1.85 | 50.7 to 74.6 | Same model; softest `P-24-B-S-A-G3-DK-Y0-X0` (the starter's table), stiffest `P-24-B-B-Z-G2-S4-Y1-X0` |

## 4 mm walls and the one-piece steel bed (11 December 2026, model only)

Two options were added to the sweep. Both are in the model only: the CAD, the configurator and `sweep.jsonl` are unchanged. The default run (`python -B stiffness/sweep.py`, with 5 mm walls and the offered beds) gives the same lines as before, and so does the `MODEL` string. Ten codes rerun after the edits match sweep.jsonl in every field. The comparison and the bests are in [compare-2026-12-11-wall4-onepiece-bed.md](compare-2026-12-11-wall4-onepiece-bed.md).

- **`--wall=4`.** Every code that sweep.jsonl has a result for (23 040) is rerun with `Build.from_code(code, wall_t=4.0)`. Results go to sweep-w4.jsonl, and each line records `wall_t`.
  - **What 4 mm changes.** The FE changes only the tube sections, the grout cores (inside radius 1.5 t) and the walls' ring stiffness.
  - **Grout.** `run_stiffness.grout_kg(wall_t)` recounts the grout for the bigger core. grout-volumes.csv was measured inside 5 mm walls. Each tube gains its core's extra section (481 mm² for 150 × 100) times its cut length, at 2.25 kg/L. Fills 1 to 4 come to 61 / 142 / 102 / 208 kg, against 59 / 137 / 98 / 200 at 5 mm.
  - **The CAD is still drawn at 5 mm.** No recipe, grout core or cut list has changed.
  - **Thread engagement.** The M5 tapped holes in the walls get about 5 threads of engagement in a 4 mm wall (0.8 mm pitch), against about 6 in 5 mm. A pull-out check is still owed before 4 mm could be offered. The model takes the tapped holes as solid at either wall.
- **`--bed=SP`.** Every steel-bed code (SB, SC, S4 or SW) of sweep.jsonl is rerun with SP as its bed. That gives 3840 codes, written to sweep-sp.jsonl.
  - **The bed.** SP is the owner's one-piece bed: one 16 mm steel plate faced by 1 mm to 15, 440 × 450 like the other steel beds (`BED["y"]`, which `Build.table_ends` uses for every steel bed).
  - **The hole grid.** The plate has a grid of mounting holes, taken as M8 on 50 mm (6.8 mm through, 1.45 % of the area). It is modelled as a small loss: E and G × (1 − 3f) = 0.956, and mass × (1 − f). That costs 0.7 to 1.1 % of the weakest table end.
  - **The holds.** Three holds were modelled: straight on the Y blocks (`plate0`), on two 44 × 16 bars as SB is held (`plate2`), and on four bars as S4 is held (`plate4`). Each is a `Build` bed value; `PLATE` holds the sizes.
  - **The hold chosen.** The code SP stands for `SP_HOLD = "plate2"`, the plate on two bars. On seven representative codes it matches SW, level on average (−2.6 to +4.4 %), and its table on Y is 1.2 kg lighter (27.8 kg against 29.0). It is one plate and two bars, the way SB is already made.
  - **Four bars** add 1 to 5 % of stiffness for 4.9 kg more on Y.
  - **On the blocks.** This hold is the lightest (23.0 kg) but only as stiff as S4. At Z 246 the plate would also foul the Y ball-nut flange, the FK12, the MBA12-C and the motor, so it needs 16 mm seats.
  - **The comparison table** is in the write-up.
- **Results (11 Dec 2026).** Both runs used 12 processes and scipy, and gave 0 errors and 0 skipped.
  - **SP: 3840 of 3840 codes in 24 min.** Against the same code with SW, SP is level on average (+0.0 %, −7.0 to +5.4 %), and 0.7 kg lighter. It beats SB by 8 %, S4 by 4 % and SC by 36 %.
  - **The Stiffest build stays `M-24-S-S-Z-G4-SW-Y1-X1` at 4.17 N/µm.** Its SP twin gives 4.06 for 1.2 kg less on Y.
  - **SP is the new best on 12 mm plates.** `M-12-B-B-Z-G4-SP-Y1-X1` gives 3.15 against the S4 code's 3.08. On Y block bars SP beats SW in 597 of 640 metal codes.
  - **4 mm walls: 23 040 of 23 040 codes in 2.3 h.** The weakest table end loses 2.9 % at the median, centre Z 10.3 % and the first mode 5.4 %. The Stiffest build gives 4.06 (−2.6 %).
  - **The 4 mm losses are worse without the Y plate.** 851 steel-bed codes lose more than 10 %, almost all of them without the Y plate, because the Y beam's top wall sets table-end Z. The worst loses 27 %.
- **Running them.** Each option has its own default output, a rerun skips the codes already done there, and neither writes sweep.md. `--wall=4 --bed=SP` would give sweep-sp-w4.jsonl.

## What the model is

A finite-element model built from each build's recipe at any pose: beams, plates as beam grids, springs and rigid links. It follows the whole loop from the tool tip to the workpiece:

- **Frame.** All ten tubes as 150 × 100 × 5 rounded RHS beams, joined where they are bolted: the bridge rigid across each column face; each column's foot clamped between ties 3 and 4 and its side bolted to the outer Y beam; the two Y beams and the spine bolted to each other at the seam stations and to the four ties at the crossings. The ties stand on the stand's joists, taken as 1 N/µm springs. Cutting forces are equal and opposite on the tool and the work, so the stand carries little of them: making it rigid raises the stiffness at the tool by 0.2 to 2 % (metal build: X 1 %, Y 0.2 %, Z 2 %). The first version of this study held the columns and Y beams fixed below Z200, which is about the same as a rigid stand.
- **Grout.** A filled tube is a steel and grout section (grout E 30 GPa, uncracked) with the grout's weight. Its walls bear on the grout wherever they are pushed in; where a screw pulls a wall out, the grout is taken not to help.
- **Tube walls.** A rail or a bracket on the face of a tube bends that 5 mm wall. Each wall's local stiffness comes from a ring model of the tube's cross-section (the two walls beside it carry the load in their own plane and restrain its edges through the ring). The rails sit on these walls as beams on an elastic foundation. The X and Y MBA12 brackets sit on a plate model of the wall, with the bracket base clamped and rigid.
- **Lands.** Aluminium (40 × 16) or, on the steel builds, steel (50 × 16), as beams under the rails at their drawn width. Since 10 December 2026 the material is set per axis (X, Y and Z support each from its own code token), and a configuration that no stage builds takes each axis's rails, lands and blocks from a built stage with that support (`machine.geometry`).
- **Guides.** Each HGH20CA block is a spring between its rail and the part it carries: 185 N/µm radial and lateral, with moment stiffness from its contact length. The rails (with their lands) are beams. On the saddle the Z rails and lands act together with the plate, held by friction under their screws.
- **Plates.** The saddle and the spindle plate are plate grids (aluminium or birch plywood), from their recipe outlines, each direction of the grid carrying half the plate's mass. In the spaced builds the steel pads sit between each block and its plate.
- **Head.** The clamp is a rigid block screwed to the plate at its four screws. Its grip on the spindle is a contact stiffness over the 80 × 80 mm bore. The spindle body is a steel tube; the tool tip is the gauge tip, 60 mm below the spindle nose.
- **Drives.** Each screw drive is an axial spring: nut, housing and pickup, the screw shaft from the nut to the FK12, and the FK12 bearings in series. The BF12 end carries no axial load. The motor is taken as held still (closed loop).
- **Table.** Bearers and slats (or the starter's plywood deck as a plate grid), with the Y nut pickup under the centre slat. The owner's options (`machine.BED`, `LAMINATE`, `YSHEET`, `BLOCK_BAR`, `XPLATE`) are switches on `Build`: the steel beds are plate grids, the laminated plate on its 16 mm bars (each bar bonded and screwed along its length, so its cross-section moves with the plate) and the sandwich as two skin grids tied by its four bars; the block bars are steel beams joining each rail's two blocks, bonded to the saddle (X) or carrying the bearers or the bed (Y); the Y plate is a grid screwed along every tube wall and the X plate a grid on the bridge's front wall acting with the bridge at its corners, and under the rails and brackets each is a thicker wall (plate and wall, not bonded). The X plate covers the bridge's whole front (X −632 to 408), one continuous plate although cut from two butted offcuts; everything the bridge front carries (X rails and blocks, saddle, Z axis, spindle, X drive) stands 6 mm further forward on it, the plate a rigid spacer between rail or bracket and wall. The workpiece is a rigid 100 × 100 mm block clamped to the table under the tool, loaded at the tool tip's height.

Every stiffness is relative: equal and opposite forces at the tool tip and on the workpiece, so it includes both the head and the table. Each axis is checked at 27 poses: HeadX −224, 0, +224; TableY −245, 0, +245; LiftZ −50, 0, +50 (tool tip at Z292, 342 and 392, so 8, 58 and 108 mm above the table).

## Assumptions and their ranges

| Item | Nominal | Soft to stiff | Source |
|---|---|---|---|
| HGH20CA block, radial = lateral | 185 N/µm | 100 to 368 | HIWIN HG20C: 232 N/µm at light preload (Z0), 460 at ZA; 80 % for mounting (THK's guidance) |
| SFU1605 nut, not preloaded | 120 N/µm | 60 to 200 | An unpreloaded nut is about half a preloaded one |
| DSG16H housing and pickup | 150 N/µm | 80 to 300 | Estimate |
| FK12 fixed support (7001 pair) | 75 N/µm | 45 to 90 | THK BK12, the same bearing: 88 N/µm |
| Screw shaft | E·A/L, root Ø12.9 | – | |
| Clamp grip contact | 0.3 N/µm per mm² | 0.1 to 1.0 | Typical for a clamped steel–aluminium joint |
| Birch plywood | E 9 GPa, G 600 MPa, rolling shear 250 MPa | E 7 to 11 GPa | |
| Wall stiffness from the ring model | × 1.0 | × 0.7 to 1.3 | The ring has sharp corners and no spreading along the tube |
| Structural grout in the frame tubes | E 30 GPa, 2.25 kg/L, bears on the walls in compression only | – | Typical of a Class A cementitious grout; check the bag's data sheet |
| Stand joists under the ties | 1 N/µm each | rigid bench: +0.2 to 2 % | 90 × 45 joists spanning about 1.1 m |
| Spindle bearings at the tool tip | 40 N/µm radial, 30 axial | 20 to 80, 15 to 60 | Assumed for a 2.2 kW 80 mm water-cooled ER20; added in series, not in the model |

The soft and stiff variants move every one of these at once, so they bracket the answer rather than predict it.

## What it leaves out

- **Joints that slip.** Every bolted joint is taken as tight. A joint that slips, a sleeve with clearance (review HD-1, HD-2) or a block screw that is not clamping adds lost motion that no stiffness figure shows.
- **The frame's bolted joints.** Taken as tight, and the tube walls at those joints as rigid. Grouting would stiffen those walls too, which the options 2 to 4 results do not count.
- **The stand.** Only as springs under the ties. Its own resonances and its effect on the machine's are not studied.
- **Thread engagement.** The tapped M5 holes are taken as solid.
- **The motors.** A closed-loop motor corrects a steady load; under a changing load its stiffness (about 150 to 250 N/µm at the nut for a NEMA 23 on a 5 mm lead) adds to the drives' compliance and lowers the drive resonances.
- **Damping.** None is modelled, so the resonances say where chatter can start, not how bad it is.
- **The cutter and the collet.** Given separately, as carbide cantilevers.

## Corrections

- **9 December 2026: plate masses.** Until then each direction of a plate grid carried the whole plate's mass, so the saddle and the spindle plate (and the starter's deck) were in the modal model twice. Stiffness was not affected. Every resonance in this folder was recalculated: they rose by 1 to 8 Hz (7 or 8 Hz on the 24 mm metal builds, 2 to 4 Hz on the 12 mm builds and the starter), and the bounce on the stand moved by 1 Hz at most. Stiffness was unchanged.

## Checks of the solver

`python stiffness/check_fe.py` compares the solver with textbook results: cantilever bending in both planes with shear, torsion, a simply supported tube, a rigid offset arm, springs in series, the first bending frequency of a cantilever, self-weight sag, and a simply supported square plate under a uniform and a point load. All agree within 0.1 % (1.3 % for the plate). The tube-wall ring model falls between a pinned and a fixed strip, as it should.

**Two solvers (10 December 2026).** [fe.py](fe.py) solves with scipy's sparse LU (`splu`, factored once per model and reused for every load case and breakdown) and finds the modes with scipy's `eigsh` on the same flexibility form as before; `FE_SOLVER=numpy` gives the dense solver every result before 10 December was made with. Before scipy became the default, [check_codes.py](check_codes.py) rebuilt every stored row from its configuration code (22 option rows, the G0 one-off and the 55 summary configurations, 78 in all) and ran each both ways:

- **Gate 1, the codes.** With numpy, every row reproduced its stored numbers exactly (an option row's stiffness at all ten poses and its centre, middle and table end, the breakdown, the table mass, the six modes and the bounce, plus the cuts for the one-off; a summary row's centre, middle, weakest, first mode and bounce), except the nine X-plate rows, which changed with the plate and the head ([The X plate as built](#the-x-plate-as-built-10-december-2026)). With scipy they reproduce too.
- **Gate 2, the solvers.** On all 78 rows the two solvers agree to 1.6 × 10⁻⁹ in every stiffness (the worst: summary zbar12, fill 3, the centre, Z) and 2.6 × 10⁻⁹ in every resonance (the worst: summary zbar, fill 0, the bounce on the stand), with the same mode shapes named; the tolerance was 10⁻⁶. scipy took 592 s of process time for the 78 rows, numpy 10,125 s, and a fraction of the memory (dense numpy needs 5 to 7 GB a process for the steel beds).
- `check_fe.py` passes with either solver.

Regenerate everything with `python stiffness/run_stiffness.py` (about 45 minutes on an idle machine with the numpy solver, much less with scipy; `--quick` for the centre pose only).
