# FS4RHS v5 build files

Generated build files of the FS4RHS v5 CNC machine design: the versions and options of the machine as SolidCraft
files (`.sc`), STEP models, build recipes (`.json`), release records, motion sweeps and stiffness (FE) summary
tables, plus the grout overlay. They are the files linked from the design's web configurator.

**[Open the 3D configurator](https://claude.ai/artifact/92PwEkdMUWqK6wa4ikc66R)** to explore every version and option.

## Layout

Paths are relative to the design folder and are kept exactly as the configurator links them:

- `<version>.step`, `<version>.sc`, `<version>.json` (recipe), `<version>-release.json`, `<version>-sweep.json`
  in the top folder, one set per version (`starter`, `metal`, `spaced`, `steel`, `zbar` and their 12 variants).
- `options/` holds the option builds, named `<version>-<options>` (for example `zbar12-P-SB-Y1-X0`), with the
  same file kinds.
- `grout/` holds the grout overlay, its notes and its generator.
- `stiffness/` holds the FE source tables (`summary.md`, `options.md`).
- Other files are data sources the configurator lists in its footer.

Files are stored byte for byte as generated (`.gitattributes` turns line-ending conversion off).

## Licence

No licence has been chosen yet, so all rights are reserved until one is added.
