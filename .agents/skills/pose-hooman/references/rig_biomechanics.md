# Hooman Rig & Biomechanics Reference

Complete reference for posing `human_male_6ft.glb` (6'0" / `1.8288 m` male, 65-bone Mixamo skeleton).

## 1. Coordinate & Rotation Conventions

- **Coordinate System**: Right-handed glTF 2.0 — `+X` is character's **Left**, `+Y` is **Up**, `+Z` is **Forward** (face & toes point `+Z`).
- **Bind Pose (T-Pose)**:
  - Standing straight on `Y = 0.0000 m`, crown at `Y = 1.8288 m`.
  - Arms horizontal along `±X` (`Y ≈ 1.481 m`), palms facing down (`-Y`), thumbs forward (`+Z`).
  - Every bone has **identity bind rotation** (`[0, 0, 0, 1]`), so all local bone axes align with world XYZ in rest pose.
- **Euler Convention**: `[rx, ry, rz]` in degrees, applied as **`R = Rz * Ry * Rx`** (X first, then Y, then Z).
- **Mirroring Across Sagittal Plane (YZ)**:
  - Swap `Left` ↔ `Right` in the bone name and map **`[rx, ry, rz] -> [rx, -ry, -rz]`**.
  - Works identically for shoulders, elbows, wrists, fingers, hips, knees, ankles, and toes.

---

## 2. Joint Axis Guide & Anatomical Range-of-Motion (ROM)

| Joint / Group | Primary Motion (Axis & Sign) | Typical Safe ROM (deg) | Notes |
| --- | --- | --- | --- |
| `Hips` | `+X` tilt fwd, `+Y` turn left, `+Z` tilt right | X `[-45, 60]`, Y `[-180, 180]`, Z `[-35, 35]` | Root bone; `root_offset` moves whole body |
| `Spine`, `Spine1`, `Spine2` | `+X` flex fwd, `-X` arch back, `+Y` twist left, `+Z` bend right | Each: X `[-20, 30]`, Y `[-25, 25]`, Z `[-20, 20]` | Distribute torso bend evenly across all 3 spine bones |
| `Neck`, `Head` | `+X` nod down, `-X` look up, `+Y` turn left, `+Z` tilt right | Neck: `±25`, Head: X `[-35, 40]`, Y `[-55, 55]`, Z `[-30, 30]` | Split large head turns ~35% Neck, 65% Head |
| `LeftShoulder` | `+Z` shrug up, `-Z` drop, `-Y` protract fwd, `+Y` retract back | Y `[-20, 20]`, Z `[-12, 25]` | Always add slight `+Z` shrug when raising arm overhead |
| `RightShoulder` | `-Z` shrug up, `+Z` drop, `+Y` protract fwd, `-Y` retract back | Y `[-20, 20]`, Z `[-25, 12]` | Mirror of `LeftShoulder` |
| `LeftArm` | `-Z` lower to side, `+Z` raise overhead; `-Y` swing fwd, `+Y` swing back; `-X` turn palm fwd (`+Z`), `+X` turn palm back | X `[-110, 90]`, Y `[-120, 60]`, Z `[-82, 75]` | At rest side: `rz ≈ -68°` to `-76°` |
| `RightArm` | `+Z` lower to side, `-Z` raise overhead; `+Y` swing fwd, `-Y` swing back; `-X` turn palm fwd (`+Z`), `+X` turn palm back | X `[-110, 90]`, Y `[-60, 120]`, Z `[-75, 82]` | At rest side: `rz ≈ +68°` to `+76°` |
| `LeftForeArm` | **`-Y` bends elbow forward**; `X` forearm pronation/supination (`-X` supinates palm up) | X `[-85, 85]`, **Y `[-145, 0]`**, **Z `0`** | **Hinge joint!** Never positive Y, never Z |
| `RightForeArm` | **`+Y` bends elbow forward**; `X` forearm pronation/supination | X `[-85, 85]`, **Y `[0, 145]`**, **Z `0`** | **Hinge joint!** Never negative Y, never Z |
| `LeftHand` | `-Z` flex palm down, `+Z` extend wrist up; `Y` radial/ulnar deviation | X `[-20, 20]`, Y `[-25, 35]`, Z `[-70, 70]` | Subtle wrist angles add realism |
| `RightHand` | `+Z` flex palm down, `-Z` extend wrist up; `Y` radial/ulnar deviation | X `[-20, 20]`, Y `[-35, 25]`, Z `[-70, 70]` | Mirror of `LeftHand` |
| `LeftHand{Index,Middle,Ring,Pinky}{1..3}` | **`-Z` curls inward toward palm** | Joint 1: Z `[-85, 15]`; Joint 2: `[-100, 0]`; Joint 3: `[-80, 0]` | Fist: `1:-75, 2:-90, 3:-65` |
| `RightHand{Index,Middle,Ring,Pinky}{1..3}` | **`+Z` curls inward toward palm** | Joint 1: Z `[-15, 85]`; Joint 2: `[0, 100]`; Joint 3: `[0, 80]` | Fist: `1:+75, 2:+90, 3:+65` |
| `LeftHandThumb{1..3}` | `+Y` opposes thumb across palm, `-Z` curls tip inward | Y `[-20, 55]`, Z `[-60, 20]` | Right thumb mirrors Y & Z signs |
| `LeftUpLeg` | **`-X` lifts thigh forward**, `+X` extends back; `+Z` abducts outward; `+Y` turns knee outward | X `[-120, 35]`, Y `[-40, 45]`, Z `[-25, 60]` | Sitting: `rx ≈ -88°` |
| `RightUpLeg` | **`-X` lifts thigh forward**, `+X` extends back; `-Z` abducts outward; `-Y` turns knee outward | X `[-120, 35]`, Y `[-45, 40]`, Z `[-60, 25]` | Mirror of `LeftUpLeg` |
| `LeftLeg` / `RightLeg` | **`+X` bends knee backward** | **X `[0, 140]`**, Y `0`, Z `0` | **Hinge joint!** Never negative X |
| `LeftFoot` / `RightFoot` | `+X` plantarflex (point toes down), `-X` dorsiflex (pull toes up) | X `[-30, 50]`, Y `[-20, 20]`, Z `[-25, 25]` | Counter-rotate foot by `-(UpLeg.x + Leg.x)` to keep sole flat on ground! |
| `LeftToeBase` / `RightToeBase` | `-X` bends toes upward (push-off), `+X` curls toes down | X `[-55, 25]`, Y `0`, Z `0` | Use `-35°` on trailing foot during sprint/push-off |

---

## 3. Complete 65-Bone Hierarchy (`mixamorig:*`)

```text
mixamorig:Hips
├── mixamorig:Spine
│   └── mixamorig:Spine1
│       └── mixamorig:Spine2
│           ├── mixamorig:Neck
│           │   └── mixamorig:Head
│           │       └── mixamorig:HeadTop_End
│           ├── mixamorig:LeftShoulder
│           │   └── mixamorig:LeftArm
│           │       └── mixamorig:LeftForeArm
│           │           └── mixamorig:LeftHand
│           │               ├── mixamorig:LeftHandThumb1 -> 2 -> 3 -> 4
│           │               ├── mixamorig:LeftHandIndex1 -> 2 -> 3 -> 4
│           │               ├── mixamorig:LeftHandMiddle1 -> 2 -> 3 -> 4
│           │               ├── mixamorig:LeftHandRing1 -> 2 -> 3 -> 4
│           │               └── mixamorig:LeftHandPinky1 -> 2 -> 3 -> 4
│           └── mixamorig:RightShoulder
│               └── mixamorig:RightArm
│                   └── mixamorig:RightForeArm
│                       └── mixamorig:RightHand
│                           ├── mixamorig:RightHandThumb1 -> 2 -> 3 -> 4
│                           ├── mixamorig:RightHandIndex1 -> 2 -> 3 -> 4
│                           ├── mixamorig:RightHandMiddle1 -> 2 -> 3 -> 4
│                           ├── mixamorig:RightHandRing1 -> 2 -> 3 -> 4
│                           └── mixamorig:RightHandPinky1 -> 2 -> 3 -> 4
├── mixamorig:LeftUpLeg
│   └── mixamorig:LeftLeg
│       └── mixamorig:LeftFoot
│           └── mixamorig:LeftToeBase
│               └── mixamorig:LeftToe_End
└── mixamorig:RightUpLeg
    └── mixamorig:RightLeg
        └── mixamorig:RightFoot
            └── mixamorig:RightToeBase
                └── mixamorig:RightToe_End
```

---

## 4. Pose Construction Recipes

### Keeping Feet Flat on the Ground
When flexing hips (`UpLeg.x`) and knees (`Leg.x`) while standing (e.g., squat or lunge):
- Set `Foot.x = -(Hips.x + UpLeg.x + Leg.x)` so the sole remains horizontal!
- Set `"ground_feet": true` in the pose JSON so `pose_character.py` shifts `Hips` vertically to touch `Y = 0.0`.

### Natural Arms-Up / Waving / Saluting
Because the elbow hinges around `Y` in rest pose (palm down `-Y`), bringing the hand up toward the head or sky requires:
1. Shoulder shrug: `LeftShoulder: [0, 0, +12]` (or `RightShoulder: [0, 0, -12]`).
2. External humerus rotation: `LeftArm` or `RightArm` `rx ≈ -75° .. -90°` (turns palm forward `+Z` and aligns the elbow hinge with the frontal plane).
3. Elbow flexion: `LeftForeArm: [0, -85, 0]` (or `RightForeArm: [0, +85, 0]`).

### Natural Fist (Left Hand)
```json
{
  "LeftHandThumb1": [0, 28, -20], "LeftHandThumb2": [0, 18, -32], "LeftHandThumb3": [0, 0, -35],
  "LeftHandIndex1": [0, 0, -78], "LeftHandIndex2": [0, 0, -90], "LeftHandIndex3": [0, 0, -60],
  "LeftHandMiddle1": [0, 0, -82], "LeftHandMiddle2": [0, 0, -92], "LeftHandMiddle3": [0, 0, -62],
  "LeftHandRing1": [0, 0, -84], "LeftHandRing2": [0, 0, -92], "LeftHandRing3": [0, 0, -64],
  "LeftHandPinky1": [0, 0, -86], "LeftHandPinky2": [0, 0, -90], "LeftHandPinky3": [0, 0, -64]
}
```
(Apply `"mirror": "L->R"` to mirror onto the Right hand automatically.)

### Contrapposto / Natural Standing Weight Shift
Avoid robotic symmetry: tilt `Hips` slightly (`z = +5°`), counter-tilt `Spine` (`z = -4°`) and `Spine1` (`z = -3°`), slightly bend the unweighted knee (`rx = +12°`, `UpLeg.x = -8°`), and vary arm/head angles by 5–10°.
