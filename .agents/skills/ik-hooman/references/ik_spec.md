# `ik-hooman` Specification & Coordinate Reference

## 1. Key Rest-Pose Landmarks (`human_male_6ft.glb`, meters)

Use these exact T-pose joint coordinates to pick realistic 3D IK targets:

| Landmark | Bone | World Position `[x, y, z]` (m) | Segment Lengths |
| --- | --- | --- | --- |
| Root / Pelvis | `mixamorig:Hips` | `[0.000, 0.985, 0.000]` | — |
| Mid Chest | `mixamorig:Spine2` | `[0.000, 1.365, -0.004]` | — |
| Eye Level | `mixamorig:Head` (+9 cm) | `[0.000, 1.724, +0.095]` | Crown at `1.8288 m` |
| Left Shoulder | `mixamorig:LeftArm` | `[+0.202, 1.480, -0.012]` | Upper arm = `0.276 m` |
| Left Elbow | `mixamorig:LeftForeArm` | `[+0.478, 1.481, -0.022]` | Forearm = `0.260 m` |
| Left Wrist (IK effector) | `mixamorig:LeftHand` | `[+0.738, 1.481, -0.010]` | Total arm reach = **`0.536 m`** (+`~0.08 m` with clavicle/spine) |
| Left Hip | `mixamorig:LeftUpLeg` | `[+0.096, 0.925, -0.004]` | Thigh = `0.417 m` |
| Left Knee | `mixamorig:LeftLeg` | `[+0.098, 0.508, +0.008]` | Shin = `0.420 m` |
| Left Ankle (IK effector) | `mixamorig:LeftFoot` | `[+0.100, 0.088, -0.010]` | Total leg reach = **`0.837 m`** (ankle is `0.088 m` above sole!) |

Right-side joints mirror `x -> -x`.

> **Tip on Foot Targets**: `LeftFoot` and `RightFoot` are the **ankle** joints, which sit **`0.088 m` above the ground** when standing flat! To place a flat foot on the floor at `(x, z)`, target `[x, 0.088, z]` with `"keep_flat": true`.

---

## 2. IK Spec JSON Schema

```json
{
  "name": "Pose Display Name",
  "hips": {
    "offset": [0.0, 0.0, 0.0],
    "rotation": [0.0, 0.0, 0.0]
  },
  "spine_lean": {
    "target": [0.2, 1.5, 0.6],
    "weight": 0.45
  },
  "auto_spine_reach": true,
  "auto_clavicle": true,
  "look_at": [0.2, 1.6, 1.0],
  "targets": {
    "LeftHand": {
      "pos": [0.30, 1.50, 0.50],
      "pole": [0.45, 1.15, -0.15],
      "forearm_twist_deg": 0.0
    },
    "RightHand": {
      "pos": [-0.30, 1.10, 0.25],
      "pole": [-0.45, 1.10, -0.35],
      "forearm_twist_deg": 0.0
    },
    "LeftFoot": {
      "pos": [0.14, 0.088, 0.10],
      "pole": [0.18, 0.50, 0.70],
      "keep_flat": true,
      "yaw_deg": 10.0,
      "pitch_deg": 0.0
    },
    "RightFoot": {
      "pos": [-0.14, 0.088, -0.10],
      "pole": [-0.18, 0.50, 0.50],
      "keep_flat": true,
      "yaw_deg": -10.0,
      "pitch_deg": 0.0
    }
  },
  "fk_overrides": {
    "LeftHandIndex1": [0, 0, -30]
  },
  "ground_feet": true
}
```

### Field Reference
- **`hips.offset`** (`[dx, dy, dz]`, meters): Translates `mixamorig:Hips` before solving limbs. For crouching/sitting, drop `dy` (e.g., `-0.25` to `-0.45`).
- **`hips.rotation`** (`[rx, ry, rz]`, deg): Rotates pelvis (`+X` tilts pelvis forward, `+Y` turns pelvis left, `+Z` tilts right).
- **`spine_lean`**: Optional explicit torso lean/twist toward a 3D `target` with `weight ∈ [0, 1]` (default `0.45`).
- **`auto_spine_reach`** (bool, default `true`): If any hand target exceeds arm length (`> 0.52 m` from shoulder), automatically leans/twists `Spine/Spine1/Spine2` within safe ROM to extend reach naturally.
- **`auto_clavicle`** (bool, default `true`): Automatically elevates/protracts `LeftShoulder`/`RightShoulder` for overhead or forward reaches.
- **`look_at`** (`[x, y, z]`): World-space 3D point for the character to look at (split 35% `Neck`, 65% `Head`).
- **`targets`**: Any subset of `LeftHand`, `RightHand`, `LeftFoot`, `RightFoot`. Unspecified limbs stay in rest pose unless overridden in `fk_overrides`.
  - **`pos`**: Desired 3D world position `[x, y, z]` in meters.
  - **`pole`** (optional): 3D world point that the elbow or knee joint points toward. Sensible anatomical defaults are used if omitted:
    - Elbows default to down-back-outward from the shoulder (`[side*0.45, shoulder_y - 0.50, shoulder_z - 0.60]`).
    - Knees default to forward-slightly-outward from the hip (`[side*0.18, hip_y - 0.30, hip_z + 0.70]`).
  - **`forearm_twist_deg`** (arms only, optional): Axial pronation/supination on `ForeArm.rx` (`-85°..+85°`).
  - **`keep_flat`** (feet only, default `true`): Levels the foot sole parallel to the floor (`Y = 0`) using the exact inverse of the solved shin rotation.
  - **`yaw_deg` / `pitch_deg`** (feet only, optional): Extra foot toe-out yaw or plantar/dorsiflexion tilt when `keep_flat` is true.
- **`fk_overrides`**: Optional post-IK Euler rotations `[rx, ry, rz]` applied to any bone (ideal for finger curls, wrist angles, or untargeted limbs).
- **`ground_feet`** (bool, default `false`): Shifts final `Hips.y` so the lowest mesh vertex touches `Y = 0.000 m`.

---

## 3. Pole Vector Tips

- **To flare elbows out** (e.g., push-up, boxing guard, lifting overhead): push the arm `pole` outward (`±X`) and slightly up (`+Y`).
- **To tuck elbows close to ribs** (e.g., running, carrying a tray): place `pole` behind (`-Z`) and downward (`-Y`) near `[±0.25, 1.0, -0.5]`.
- **For wide-stance squats or martial arts kicks**: steer the leg `pole` outward in the direction the toes/knee should point (e.g., side kick pole at `[+0.6, 1.4, 0.2]`).
