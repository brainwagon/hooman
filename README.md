# Hooman — Procedural 6'0" Male Human Model (GLB 2.0 + Mixamo Rig)

A fully procedural, zero-external-asset 3D male human model (`human_male_6ft.glb`) built from scratch in Python (NumPy + SciPy), featuring a single continuous, watertight, manifold anatomical mesh, a 65-bone Mixamo-compatible internal skeleton, smooth Laplacian-diffused blend weights, and a 100% self-contained interactive WebGL viewer.

![T-Pose Overview & Mixamo Skeleton](preview_tpose.png)

## Highlights

- **Exact 6'0" (`1.8288 m`) Adult Male Proportions**: Grounded in anthropometric averages (soles resting at `Y = 0.0000 m`, arm span `1.8311 m`, bilateral X symmetry, athletic ~`85.5 L` body volume).
- **Single Continuous Anatomical Mesh**: Constructed as an all-quad branching topology (pelvis bifurcation to legs/feet, torso armholes to arms/palms/10 fingers, high-resolution sculpted head/face/ears/neck) refined with Catmull-Clark subdivision — **12,074 vertices / 24,144 triangles**, watertight, 100% manifold, zero poles/holes/overlaps (`χ = 2`).
- **Mixamo-Compatible 65-Bone Skeleton**: Standard **T-pose** (Y-up, +Z forward, palms down, thumbs forward) using canonical `mixamorig:*` bone names and hierarchy including all 10 articulated fingers.
- **Smooth Region-Aware Blend Weights**: Region-masked capsule seeding followed by mesh-graph Laplacian heat diffusion (`scipy.sparse.linalg.spsolve`) eliminates inner-thigh and inter-finger cross-bleeding while keeping shoulders, hips, knees, elbows, and knuckles smooth under extreme poses.
- **Zero External Assets or CDN Dependencies**: Both the generator and the interactive WebGL viewer work completely offline.

---

## Interactive 3D Viewer (`viewer.html`)

Open `viewer.html` directly in any modern browser (double-click or `open viewer.html`) — no local server or internet connection is required because `human_male_6ft.glb` is embedded inside it (and when served over HTTP, it automatically fetches the live `human_male_6ft.glb` on disk).

```bash
# macOS — open directly from disk:
open viewer.html

# Or serve locally over HTTP:
python3 -m http.server 8000
# then visit http://localhost:8000/viewer.html
```

### Viewer Controls & Features
- **Camera**: Drag to orbit, Right-drag or `Shift`+drag to pan, scroll to zoom, plus one-click views (`Front`, `3/4`, `Side`, `Back`, `Head`, `Left Hand`) and turntable auto-rotate.
- **Live Procedural Animations**: `Breathing`, `Walk`, `Run`, `Wave`, and `Squat` with Play/Pause and speed control.
- **Preset Poses**: Smoothly transitions between `T-Pose`, `A-Pose`, `Wave`, `Stride`, `Squat`, and `Victory`.
- **Interactive 3D IK**: Enable IK to move wrist, ankle, pelvis, and gaze targets; drag cyan elbow/knee pole handles to steer bends. `Alt`-drag moves a handle on the floor plane. Axis sliders, auto-spine/clavicle, flat-foot and grounding options, and IK-to-FK baking are included.
- **65-Bone Interactive Poser**: Pick any `mixamorig:*` bone from the grouped dropdown — or click a joint directly in the 3D skeleton overlay — and rotate X/Y/Z interactively, with optional **Mirror Left ↔ Right** posing.
- **Pose/IK JSON I/O**: Import/export `pose-hooman` FK pose JSON and `ik-hooman` IK target JSON, alongside `.glb` loading.
- **Inspection Overlays**:
  - **Skeleton & Joints Overlay** (3D X-ray bones + clickable joint nodes)
  - **Skin-Weight Heatmap** (visualizes the selected bone's `WEIGHTS_0` influence directly on the mesh)
  - **Wireframe Overlay**, **Floor Grid & 6'0" Scale Bar**, and **4 Material Finishes**
  - **Drag & Drop** `.glb`, FK pose JSON, or IK spec JSON onto the viewer.

---

## Previews

### Anatomical Details
![Anatomical Details](preview_details.png)

### Skeletal Posing & Deformation Tests
![Dynamic Poses](preview_poses.png)

---

## Technical Specifications

| Property | Value |
| --- | --- |
| Format | glTF 2.0 Binary (`.glb`), `768.6 KB` |
| Coordinate System | Right-handed, **Y-up**, **+Z forward**, meters |
| Height | `1.8288 m` (`6'0.00"`), soles at `Y = 0.0000 m` |
| Arm Span | `1.8310 m` (`X ∈ [-0.9155, +0.9155] m`) |
| Geometry | `12,074` vertices, `24,144` triangles (from `12,072` Catmull-Clark quads) |
| Topology Integrity | Single connected component, `0` boundary edges, `0` non-manifold edges, `0` winding errors, Euler `χ = 2` |
| Vertex Attributes | `POSITION` (`VEC3`), `NORMAL` (`VEC3`), `TEXCOORD_0` (`VEC2`), `JOINTS_0` (`VEC4 u8`), `WEIGHTS_0` (`VEC4 f32`) |
| Skeleton | `65` joints (`mixamorig:Hips` root, full spine/neck/head, shoulders/arms/hands + 5 fingers × 4 joints/hand, legs/feet/toes) |
| Bind-Pose Accuracy | Max vertex reconstruction error `< 2e-7 m` |

### Using with Mixamo & 3D Engines
- **Three.js / Babylon.js / Godot / Unity / Blender**: Load `human_male_6ft.glb` directly and retarget Mixamo animations onto the `mixamorig:*` bone hierarchy.
- **Mixamo.com Web Uploader**: Convert `human_male_6ft.glb` to `.fbx` (e.g., via Blender) if uploading directly to Mixamo's web UI — the T-pose silhouette, clean limb/finger separation, and `mixamorig:` bone names are set up for seamless compatibility.

---

## Regenerating & Customizing

Requires Python 3 with `numpy`, `scipy`, and `Pillow` (for offline PNG previews):

```bash
# 1. Regenerate human_male_6ft.glb (edit proportions/sculpting in generate_human.py)
python3 generate_human.py

# 2. Rebuild the self-contained viewer.html with the updated GLB embedded
python3 build_viewer.py

# 3. Render offline verification sheets (preview_tpose.png, preview_details.png, preview_poses.png)
python3 render_preview.py
```

---

## Agent Skills (`pose-hooman` & `ik-hooman`)

This repository includes two Antigravity workspace skills under `.agents/skills/`:

1. **`pose-hooman`** (`.agents/skills/pose-hooman/`) — Forward-kinematics (FK) posing, biomechanics auditing, 4-view rendering, and posed `.glb` export:
   ```bash
   # List all 65 Mixamo bones
   python3 .agents/skills/pose-hooman/scripts/pose_character.py --list-bones

   # Validate biomechanics, render a 4-view preview, and export a posed GLB
   python3 .agents/skills/pose-hooman/scripts/pose_character.py \
     --pose .agents/skills/pose-hooman/examples/pose_salute.json \
     --render salute_preview.png --skeleton --out-glb salute_posed.glb --strict
   ```

2. **`ik-hooman`** (`.agents/skills/ik-hooman/`) — Hybrid Inverse Kinematics (IK) poser driven by 3D world targets for hands, feet, hips, gaze (`look_at`), and automatic spine/clavicle reach, with exact 1-DOF elbow/knee hinges and pole-vector control:
   ```bash
   # Solve IK from 3D effector targets, draw target/pole markers, and export GLB + FK JSON
   python3 .agents/skills/ik-hooman/scripts/ik_pose.py \
     --ik .agents/skills/ik-hooman/examples/ik_high_kick.json \
     --render kick_preview.png --skeleton --show-targets \
     --out-glb kick_posed.glb --out-pose-json kick_fk.json --strict
   ```

---

## Repository Contents

- `human_male_6ft.glb` — Rigged 6'0" male human model (glTF 2.0 binary)
- `viewer.html` — Standalone, zero-dependency interactive WebGL viewer & bone poser
- `generate_human.py` — Procedural all-quad mesh, Catmull-Clark subdivision, Mixamo rig, Laplacian skinning, and GLB 2.0 exporter
- `build_viewer.py` — Generates `viewer.html` with `human_male_6ft.glb` embedded
- `render_preview.py` — Pure-Python GLB loader, LBS poser, and software rasterizer for visual verification
- `.agents/skills/pose-hooman/` — FK posing skill (`SKILL.md`, `references/rig_biomechanics.md`, `scripts/pose_character.py`, example poses)
- `.agents/skills/ik-hooman/` — IK posing skill (`SKILL.md`, `references/ik_spec.md`, `scripts/ik_pose.py`, example IK targets)
- `preview_tpose.png`, `preview_details.png`, `preview_poses.png` — Rendered verification sheets
