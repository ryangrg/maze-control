# Syringe pump

Design files for the four syringe pumps that deliver liquid reward at the maze's corner wells.

Each pump is a NEMA 17 stepper motor that turns an 8 mm lead screw through a flexible coupler.
A slide rides the screw on two 8 mm guide shafts and pushes the syringe plunger. The motor
mount, the syringe block and the control electronics sit on a plywood base, with a housing
over the control end. A reed sensor at each end of the travel stops the slide: one marks the
retracted position at the motor end, the other marks an empty syringe.

In the experiments the pumps stood vertically under the reward arms, were fitted with 30 mL
syringes and fed the wells through Tygon tubing, delivering 100 µl (±5 µl) of sweetened
condensed milk diluted with water per reward.

## Files

| Path | What it is |
|---|---|
| `cad/Syringe_Pump_A_No_Links.f3d` | The whole pump as a Fusion archive, editable in Autodesk Fusion (14 MB). "No Links" is a copy of the pump design with every linked component embedded, so the archive is complete on its own. |
| `cad/Syringe_Pump_A_No_Links.step` | The whole pump as one STEP file (AP214) for any other CAD program (25 MB). |
| `cad/parts/*.step` | One STEP file for each of the eight parts listed below. |
| `print/*.3mf`, `print/*.stl` | Meshes of seven of those parts (all but the plywood base). The STL files are in millimetres. The 3MF files declare inches, the design's unit, which slicers read from the file. |
| `schematic.svg` | The wiring of the control electronics as built. The Nano and the stepper driver are drawn with every pin in each board's order, and the notes below the drawing give the part numbers. |
| `manifest.json` | Generated record of the export: the Fusion document and version, all 97 components of the model with their counts, and the size and SHA-256 of every file. |

## Parts exported individually

| Part | Size (mm) | Volume (cm³) | STEP | Mesh |
|---|---|---|---|---|
| `Pump_Base Wood v9` (plywood) | 457 × 76 × 18 | | yes | |
| `Pump_Stepper_Mount v28` | 12.70 × 76.20 × 50.80 | 33.8 | yes | yes |
| `Pump_Syringe_Block A v29` | 76.20 × 50.80 × 50.80 | 133.0 | yes | yes |
| `Syringe_Pump_Slide v26` | 24.00 × 76.20 × 50.80 | 78.3 | yes | yes |
| `Lead Screw Nut v6` | 15.00 × 22.00 × 22.00 | 1.5 | yes | yes |
| `Control Housing II v5` | 228.60 × 79.37 × 70.65 | 78.2 | yes | yes |
| `nano and rs485 holder v20` | 67.00 × 28.00 × 39.00 | 9.4 | yes | yes |
| `ProtoBoard Mount v2` | 26.99 × 26.99 × 6.60 | 0.6 | yes | yes |

Sizes and volumes are measured from the exported meshes, each in the part's own frame. The base
has no mesh, so its size is the model's bounding box. The design is drawn in inches (76.2 mm is
3 in). File names are the part names with spaces replaced by underscores.

## Other parts in the model

| Qty | Part | Name in the model |
|---|---|---|
| 1 | NEMA 17 stepper motor | `Pump_v52_NEMA 17 Stepper Motor v1` |
| 1 | Lead screw, 8 mm × 170 mm | `Lead Screw M8 170mm v3` |
| 1 | Flexible shaft coupler, 5 mm to 8 mm | `5mm to 8mm flexible shaft coupler v1` |
| 2 | Guide shaft, 8 mm × 200 mm | `8mm x 200m Guide Shaft v1` |
| 2 | Linear bearing, LM8UU (15 mm × 24 mm) | `LM6UU v3` |
| 2 | Reed sensor | `Reed Sensor v1` |
| 1 | Nano-format microcontroller board with header pins | `NANOEveryV3.0 v3`, `nano header pins v2` |
| 1 | RS485-to-TTL converter board | `rs485 to ttl board v1` |
| 1 | Stepper driver board (see below) | `Stepper_Driver_Assembly v4` |
| 1 | Prototype board, 25.4 mm square | `Prototype Board v3` |
| 9 | McMaster-Carr 91737A079, 18-8 stainless fillister head Phillips machine screw | |
| 4 | McMaster-Carr 91251A108, black-oxide alloy steel socket head cap screw | |
| 4 | McMaster-Carr 94669A097, aluminum unthreaded spacer | |
| 1 | 60 mL syringe, and a 3 mL syringe body | `Pump_v52_60mL Syringe v1`, `syringe 3ml v1` |

## The model and the pumps as built

These files are the design as modelled. They differ from the pumps that ran the experiments in
these ways:

- **Stepper driver.** The model's `Stepper_Driver_Assembly` holds a generic L298N module
  (`placa_controlador_nueva`) as a stand-in. The pumps were built with Pololu's compact
  TB67S249FTG carrier (Pololu item 3096), set to 1/32 step, which is what the firmware's STEP
  and DIR outputs drive. `schematic.svg` shows its wiring. The real driver's outline
  and mounting are not in these files.
- **Microcontroller.** The board is drawn with an Arduino Nano Every model. The pumps were
  built with LAFVIN Nano V3.0 boards (ATmega328P), which share the Nano footprint.
- **Syringe.** The model shows a 60 mL syringe. The experiments used 30 mL syringes.
- **Not modelled.** Wiring, the two manual buttons and the red indicator light that the
  firmware uses, and the tubing.

## Not recorded here

- **How each part was made.** Apart from the plywood base, every solid carries Fusion's
  default material, so the files do not say which parts were printed, in what material or
  with what settings.
- **A later stepper mount.** `Pump_Stepper_Mount` here is revision v28. Revision v31 of the
  same part, a different solid in the same outline, is the one placed in the full maze
  assembly. It is not included yet.
- **Drawings.** No dimensioned drawings are attached to this copy of the design.

## How these files were produced

Exported on 2026-11-25 from the Fusion document "Syringe Pump A No Links" (version 3) with
[`tools/fusion/ExportCad`](../../tools/fusion/ExportCad/), a read-only Fusion script. To
regenerate them, install the script as its docstring describes, copy
`export_config.example.json` to `export_config.json` beside it, set `out_dir` to this folder,
open the design in Fusion and run the script.

One caution on `manifest.json`: its `bbox_mm` values are Fusion's bounding boxes, which can be
up to about a millimetre larger than the solid. Take dimensions from the STEP files or the
meshes.

## Firmware and control

- [`Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino`](../../Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino)
  is the firmware the pumps run today, a Modbus RTU server.
  [`Arduino/src/pump/main.cpp`](../../Arduino/src/pump/main.cpp) is its replacement, written
  and not yet on a board. Both use the same pins: STEP 9, DIR 8, advance button 14,
  retract button 15, motor-side sensor 16, syringe-side sensor 17, red light 18.
- The `SyringePump` class in [`Ubuntu/MazeControl_ZMQ.py`](../../Ubuntu/MazeControl_ZMQ.py)
  sends the reward commands from the control program.
- [`Ubuntu/syringe_pump_parameters_list_30ml.example.json`](../../Ubuntu/syringe_pump_parameters_list_30ml.example.json)
  holds the per-pump step counts and speeds.
