"""One-off (owner request of 10 December 2026): an option row at another grout fill.

options.py runs every option with grout fill 1 (bridge and both columns). The configurator's
"easy metal build", M-12-B-B-Z-G0-SL-Y0-X0, is config 2 (row 2: 12 mm plates, a steel bar joining the
blocks on each X and Y rail, the Z bars bonded and screwed, aluminium slats) with the frame tubes
empty, so it had no FE of its own. This runs row 2 again with grout fill 0, everything else as
options.py: the same model, poses, table ends (the work block flush with each end of the slat table)
and cuts.

Run (about 5 minutes, one process per case):
    python -B stiffness/oneoff_fill.py      (from packed-v5, in the project venv)
Writes oneoff-fill.json; row 2 itself (fill 1) is in options.json.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CASES = [  # key, base option, grout fill, configurator code
    ("c2g0", "c2", 0, "M-12-B-B-Z-G0-SL-Y0-X0"),
]


def run_case(case):
    key, base, fill, code = case
    import options
    from run_stiffness import GROUT
    options.FILL = fill
    _, num, name, kw, ends, comment = next(o for o in options.OPTIONS if o[0] == base)
    grout = GROUT[fill][1]
    r = options.run_one((key, f"{num}/G{fill}", f"{name}, grout fill {fill}", kw, ends,
                         f"{comment} Grout fill {fill} ({grout}) instead of fill 1."))[1]
    r.update(base_row=num, fill=fill, grout=grout, code=code)
    r["cuts_um"] = {title: {n: [round(v, 1) for v in options.cut_um(pick, fl, fa)] for n, fl, fa in options.CUTS}
                    for title, pick in (("centre", r["centre"]), ("table_end", r["end"]))}
    return key, r


if __name__ == "__main__":
    from multiprocessing import Pool
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    with Pool(len(CASES)) as pool:
        res = dict(pool.map(run_case, CASES, chunksize=1))
    out = {k: res[k] for k, *_ in CASES}
    (HERE/"oneoff-fill.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote oneoff-fill.json")
