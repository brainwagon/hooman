---
name: pose-hooman
description: >-
  Pose, animate, validate, render, and export the procedural 6'0" male Mixamo-rigged
  human model (human_male_6ft.glb). Use this skill whenever the user asks to pose
  the character, create a custom posture or gesture, render posed views, export a
  posed GLB, add a new preset pose to viewer.html, or verify joint biomechanics on
  the hooman rig.
---

# Pose Hooman (6'0" Male Mixamo Rig)

This skill guides you through creating anatomically realistic poses for
[human_male_6ft.glb](../../../human_male_6ft.glb), verifying them visually, and
exporting posed `.glb` files or adding presets to [viewer.html](../../../viewer.html).

## Coordinate System & Golden Biomechanical Rules

The rig uses glTF 2.0 right-handed **Y-up, +Z-forward**, meters, with identity rest
rotations in T-pose (`+X` = character's **Left**, `-X` = character's **Right**).
Euler rotations are applied as **`R = Rz * Ry * Rx`** (degrees).

Critical sign rules (consult [rig_biomechanics.md](./references/rig_biomechanics.md)
for all 65 bones, ROM limits, and pose recipes):

- **Elbows (`LeftForeArm` / `RightForeArm`)**: Hinge strictly around **Y** (never Z!).
  - `LeftForeArm`: **`ry ∈ [-145°, 0°]`** bends **forward** (`+Y` hyperextends backward!).
  - `RightForeArm`: **`ry ∈ [0°, +145°]`** bends **forward** (`-Y` hyperextends backward!).
  - To bend an elbow *upward* (e.g., waving, saluting, bicep curl), first externally
    rotate the upper arm (`LeftArm` or `RightArm` **`rx ≈ -85°`**) so the palm faces
    forward (`+Z`), then flex the elbow along its true **Y** hinge.
- **Shoulders (`LeftArm` / `RightArm`)**:
  - Lower arm to side: `LeftArm` **`-Z`**, `RightArm` **`+Z`**.
  - Swing arm forward (`+Z`): `LeftArm` **`-Y`**, `RightArm` **`+Y`**.
  - External rotation (turn palm forward `+Z`): **`-X`** on *both* arms.
- **Hips (`LeftUpLeg` / `RightUpLeg`)**: **`-X`** lifts thigh forward (`+Z`); **`+X`** extends backward.
- **Knees (`LeftLeg` / `RightLeg`)**: Hinge strictly around **+X** (**`rx ∈ [0°, +140°]`** bends backward).
- **Fingers**: Curl inward toward palm with **`-Z`** on Left hand and **`+Z`** on Right hand.
- **Mirroring Left ↔ Right**: `[rx, ry, rz]` mirrors cleanly to `[rx, -ry, -rz]`.

## Workflow

1. **Draft a Pose Spec JSON** (see [examples/pose_salute.json](./examples/pose_salute.json)
   and [examples/pose_sitting.json](./examples/pose_sitting.json)):
   - Specify `rotations` using either full (`mixamorig:LeftArm`) or short (`LeftArm`) bone names.
   - Set `"ground_feet": true` to automatically place the lowest vertex on `Y = 0.0`
     (or set explicit `"root_offset": [dx, dy, dz]`).
   - Optionally set `"mirror": "L->R"` or `"R->L"` for symmetric poses.

2. **Validate Biomechanics & Render a 4-View Preview**:
   Run [pose_character.py](./scripts/pose_character.py):
   ```bash
   python3 .agents/skills/pose-hooman/scripts/pose_character.py \
     --pose path/to/pose.json \
     --render pose_preview.png \
     --skeleton
   ```
   - The script automatically audits every joint against human range-of-motion limits
     (pass `--strict` to exit non-zero on any warning) and renders a 4-angle studio sheet
     (Front, 3/4 Front-Left, Left Side, 3/4 Front-Right).

3. **Visually Inspect & Iterate**:
   - Open `pose_preview.png` with `read_file`.
   - Check elbow/knee bend directions, silhouette balance (center of mass over support feet),
     shoulder/hip deformation, and self-intersection (hands/arms clearing torso/thighs).
   - Adjust joint angles in the pose JSON and re-render until natural.

4. **Export Deliverable (as requested)**:
   - **Posed GLB (non-destructive rig pose)**:
     ```bash
     python3 .agents/skills/pose-hooman/scripts/pose_character.py \
       --pose path/to/pose.json \
       --out-glb posed_character.glb
     ```
     (Add `--bake-mesh` only if the user explicitly wants a static baked mesh with no skin deformation.)
   - **Register as a Preset in `viewer.html`**:
     Add the pose entry to `POSES` (and a button in `#poseButtons`) inside
     [build_viewer.py](../../../build_viewer.py), then rebuild:
     ```bash
     python3 build_viewer.py
     ```

## Quick Commands

- List all 65 Mixamo bones:
  ```bash
  python3 .agents/skills/pose-hooman/scripts/pose_character.py --list-bones
  ```
- Inline JSON quick test:
  ```bash
  python3 .agents/skills/pose-hooman/scripts/pose_character.py \
    --pose-json '{"rotations":{"LeftArm":[-85,0,26],"LeftForeArm":[0,-85,0]},"ground_feet":true}' \
    --render /tmp/quick_pose.png
  ```

## References

- [Complete 65-Bone Reference, Axis Tables & Pose Recipes](./references/rig_biomechanics.md)
- [Executable Posing & Export Tool](./scripts/pose_character.py)
- [Example Pose: Salute](./examples/pose_salute.json)
- [Example Pose: Sitting](./examples/pose_sitting.json)
