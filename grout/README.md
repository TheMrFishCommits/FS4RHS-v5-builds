# Frame filled with structural grout

An option for any build, added by [change 38](../CHANGES-v5.md) on 9 December 2026 at the owner's request: once the machine is built, trammed and run in, some or all of the ten frame tubes are filled with a cementitious structural grout (the owner's choice: Davco Lanko 702 Durabed, a Class A high-strength grout in 20 kg bags).

[Frame document](frame-grout.sc) · [STEP](frame-grout.step) · [Recipe](frame-grout.json) · [Volumes by tube](grout-volumes.csv) · [Source](build_grout.py) · [Stiffness with each fill](../stiffness/summary.md)

## One document, four options

The frame document holds the ten tubes and one grout core per tube, each its own component (`Grout bridge`, `Grout column L`, …). The four options are sets of these components, coloured by tier:

| Option | Tubes filled | Tiers | Grout | Mass | 20 kg bags |
|---|---|---|---:|---:|---:|
| 1 | Bridge and both columns | A (orange) | 26 L | 59 kg | 3 |
| 2 | Option 1 and both Y beams and the spine: the tubes the Y rails and the Y screw bolt to | A, B (yellow) | 61 L | 137 kg | 6 |
| 3 | Option 1 and base ties 3 and 4, which clamp the columns | A, C (green) | 44 L | 98 kg | 5 |
| 4 | Every tube | A, B, C, D (grey) | 89 L | 200 kg | 9 |

Bags assume about 11 L of mixed grout per 20 kg bag and 10 % spare. The masses assume 2.25 kg/L. Check both on the bag's data sheet; the data sheet was not readable here.

## What it buys

Stiffness at the tool, N/µm, X / Y / Z, with the work at the table centre ([every build and fill](../stiffness/summary.md)):

| Build | Empty | Option 1 | Option 2 | Option 3 | Option 4 |
|---|---|---|---|---|---|
| Metal, aluminium lands | 3.92 / 3.53 / 4.95 | 4.21 / 3.69 / 5.56 | 4.27 / 3.81 / 5.72 | 4.21 / 3.69 / 5.57 | 4.27 / 3.81 / 5.73 |
| Steel lands | 4.28 / 3.74 / 5.39 | 4.56 / 3.91 / 6.05 | 4.62 / 4.04 / 6.22 | 4.56 / 3.91 / 6.06 | 4.63 / 4.04 / 6.23 |
| Steel Z lands | 3.74 / 3.25 / 4.50 | 4.03 / 3.45 / 5.12 | 4.11 / 3.58 / 5.28 | 4.03 / 3.45 / 5.13 | 4.11 / 3.58 / 5.28 |
| 12 mm plates, steel Z lands | 3.39 / 1.79 / 4.25 | 3.61 / 1.85 / 4.69 | 3.67 / 1.89 / 4.82 | 3.61 / 1.86 / 4.70 | 3.67 / 1.89 / 4.83 |

- **Option 1 gives most of it**: about 7, 5 and 12 % in X, Y and Z, from the bridge's front wall under the X rails no longer bending inwards and from stiffer columns.
- **Option 2** adds 1 to 3 % more, through the Y beam walls under the Y rails and the spine under the Y motor bracket.
- **Ties 3 and 4 (option 3) add nothing measurable**, and option 4 is option 2 with 63 kg more. The model counts the grout in the tubes and behind the walls under the rails and brackets, not behind the walls at the frame's bolted joints, where ties 3 and 4 clamp the columns. Options 2 to 4 may do somewhat better than shown.
- **At a table end the gain is 2 to 4 %**: the table's overhangs dominate there.
- **Resonance.** The first resonance of the machine's own structure rises by 4 to 8 Hz (metal: 86 to 92 Hz). The whole machine's bounce on its stand falls from about 24 to 18 Hz under option 4's 200 kg. Grout damps as well; the model has no damping.

## What the document shows

- **Cores.** Each core fills its tube to the inside of the walls, rounded at the 7.5 mm inside corner radius.
- **Sleeves.** A 22 mm void around every M12 bolt that crosses a filled tube, so the bolt can still be withdrawn: a length of 20 mm PVC conduit taped over the bolt. Under the ties, a 27 mm void from each socket port up to its crossing bolt keeps that bolt re-torquable from below.
- **Screw tips.** A 10 × 12 mm void over every screw tip that enters a tube: the rail screws, the BF12 and MBA12 feet, the Y floating seat, the Y sensor holders, the setter bracket and the chain hangers. Since [change 36](../CHANGES-v5.md) every one of these threads into the wall, so there is no nut inside any tube. Fit a push-on vinyl cap or a plug of wax over each tip, or the screw is grouted in for good.
- **Ports.** A 20 mm fill hole and an 8 mm vent hole in the top of the bridge (X −590 and +392), of each Y beam (Y +500 and −411) and of the spine (Y −406 and +500, at X +55), with their plugs. The columns fill through their open tops, with the chain tray lifted off. The ties fill through a temporary dam on one end and vent through the dam on the other.
- **Dams.** Temporary 3 mm plates on every open tube end during the pour, in red with the plugs.

## Before you pour

- **Everything torqued and checked.** The frame M12s, the rails, the screw supports and the tram. A filled tube cannot be drilled or re-holed afterwards without breaking the grout.
- **Sleeves and caps.** These go on as each bolt and screw is first fitted, during the build: most of them cannot be reached once the machine is together.
- **Weight.** Option 4 adds about 200 kg. The stand was designed for the machine without grout: check the joists, legs and castors before options 2 and 4.
- **Plan the order.** Pour one tube at a time, on a level machine, from the fill port until grout comes out of the vent. Tap the tube along its length as it fills. Pour the columns before the bridge.

## After the pour

- Leave the dams on until the grout has set (the data sheet's final set, then a margin), then fit the printed end caps.
- Recheck the rails and the tram after a week. A Class A grout expands slightly as it sets; the tubes are restrained, but check.
- The grout adds mass and some damping. The [stiffness study](../stiffness/README.md) counts its stiffness and mass, not its damping.

## Not checked

- The grout's data: density, yield, modulus (30 GPa assumed), and whether it flows the length of a 1 m tube through a 20 mm port. Try one short offcut first.
- The stand under the extra weight.
- How well the grout bonds to the inside of the tubes. The stiffness model lets the grout help only where a wall presses onto it.

Regenerate with `python grout/build_grout.py --export`.
