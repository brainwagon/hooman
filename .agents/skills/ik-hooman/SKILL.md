---
name: ik-hooman
description: >-
  Pose the 6'0" male Mixamo-rigged human model (human_male_6ft.glb) using Inverse
  Kinematics (IK) from 3D world-space effector targets (hands, feet, look-at point,
  hips position, and optional spine reach). Use this skill whenever the user wants
  to pose the character by specifying where hands, feet, or gaze should reach or
  touch in 3D space (e.g., reaching for an object, crouching to touch the floor,
  climbing, kicking a target, planting feet, or pointing at coordinates).
---

# IK Hooman (Inverse Kinematics Poser for `human_male_6ft.glb`)

This skill solves **biomechanically constrained Inverse Kinematics** for
[human_male_6ft.glb](../../../human_male_6ft.glb) (6'0" / `1.8288 m`, Y-up, +Z-forward,
65-bone Mixamo skeleton). Specify **where** hands, feet, hips, and eyes should be in
3D meters instead of manually tuning joint Euler angles.

## How the IK Solver Works

[ik_pose.py](./scripts/ik_pose.py) uses a layered humanoid IK pipeline:
1. **Hips Placement**: Applies optional `hips.offset` / `hips.rotation` (or auto-drops
   hips slightly if requested via `auto_hips_drop`).
2. **Optional Spine Reach (`spine_lean` / `auto_spine_reach`)**: Uses bounded
   least-squares optimization over `Spine`, `Spine1`, and `Spine2` within safe human
   ROM limits so the torso leans and twists naturally toward distant hand targets.
3. **Clavicle Auto-Lift**: Automatically elevates/protracts `LeftShoulder` /
   `RightShoulder` when hand targets rise above shoulder level (`Y > 1.50 m`) or
   reach forward.
4. **Analytic 2-Bone Limb IK with Pole Vectors (`LeftHand`, `RightHand`, `LeftFoot`, `RightFoot`)**:
   - Uses exact law-of-cosines 2-bone IK + pole-plane frame construction.
   - Enforces **true 1-DOF anatomical hinges**: elbows strictly flex around `Y`
     (`LeftForeArm ≤ 0°`, `RightForeArm ≥ 0°`, `rz = 0°`), knees strictly flex
     around `+X` (`0° .. +138°`, `ry = rz = 0°`).
   - Optionally levels feet flat on the floor (`"keep_flat": true`, with optional
     `"yaw_deg"` / `"pitch_deg"`) and applies forearm pronation/supination (`"forearm_twist_deg"`).
5. **Gaze Look-At (`look_at: [x, y, z]`)**: Aims the head toward a 3D point, splitting
   35% rotation to `Neck` and 65% to `Head` within safe human neck/head limits.
6. **FK Overrides & Foot Grounding**: Layers optional fine-detail `fk_overrides` (e.g.,
   finger curls or wrist tilt), optionally shifts `Hips` vertically (`"ground_feet": true`)
   so the lowest vertex touches `Y = 0.0`, and runs the strict biomechanics audit.

## Workflow

1. **Author an IK Target JSON** (see [references/ik_spec.md](./references/ik_spec.md)
   and [examples/](./examples/)):
   - Remember character scale: feet at `Y = 0.00`, hips at `Y ≈ 0.99`, shoulders at
     `Y ≈ 1.48, X ≈ ±0.20`, head at `Y ≈ 1.70`, crown at `Y = 1.8288`.
   - `+X` = character's **Left**, `-X` = character's **Right**, `+Z` = **Forward**.
   - Provide `targets` for any subset of `LeftHand`, `RightHand`, `LeftFoot`, `RightFoot`,
     plus optional `pole` vectors, `hips`, `look_at`, `spine_lean`, and `fk_overrides`.

2. **Solve IK, Audit Biomechanics & Render 4-View Preview**:
   ```bash
   python3 .agents/skills/ik-hooman/scripts/ik_pose.py \
     --ik path/to/ik_spec.json \
     --render ik_preview.png \
     --skeleton --show-targets --strict
   ```
   - `--show-targets` draws green crosshairs at each 3D effector target and cyan
     diamonds at each pole vector so you can visually verify target convergence.
   - The CLI prints exact per-effector position error (mm) and flags any unreachable targets.

3. **Visually Inspect & Refine**:
   - Inspect `ik_preview.png` via `read_file`.
   - Adjust `hips.offset`, `pole` vectors (to steer elbow/knee flare), or `fk_overrides`
     (finger grips, wrist orientation) until the posture is balanced and natural.

4. **Export Results**:
   - Export a posed `.glb` (non-destructive skeletal pose, or add `--bake-mesh`):
     ```bash
     python3 .agents/skills/ik-hooman/scripts/ik_pose.py \
       --ik path/to/ik_spec.json \
       --out-glb posed_ik.glb \
       --out-pose-json solved_fk_pose.json
     ```
   - The exported `--out-pose-json` is directly compatible with the `pose-hooman` skill
     and `viewer.html`'s `POSES` format!

## Quick Inline Example

```bash
python3 .agents/skills/ik-hooman/scripts/ik_pose.py \
  --ik-json '{"name":"Point Forward","look_at":[0.15,1.55,1.2],"targets":{"RightHand":{"pos":[-0.08,1.50,0.70]}},"ground_feet":true}' \
  --render /tmp/point_ik.png --show-targets --strict
```

## References & Examples

- [IK JSON Schema, Reference Coordinates & Pole Vector Guide](./references/ik_spec.md)
- [Executable Hybrid IK Solver](./scripts/ik_pose.py)
- [Example: Reaching High / Climbing](./examples/ik_reach_high.json)
- [Example: Touching the Floor (Crouch)](./examples/ik_touch_floor.json)
- [Example: Martial Arts High Kick](./examples/ik_high_kick.json)
