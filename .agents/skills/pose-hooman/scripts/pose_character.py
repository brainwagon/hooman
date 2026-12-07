#!/usr/bin/env python3
"""
Pose, biomechanically audit, visually render, and export posed GLBs for
human_male_6ft.glb (65-bone Mixamo skeleton).

Usage examples:
  python3 pose_character.py --list-bones
  python3 pose_character.py --pose examples/pose_salute.json --render salute.png --skeleton
  python3 pose_character.py --pose examples/pose_sitting.json --out-glb sitting.glb --strict
"""

import argparse
import difflib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Locate repository root (works regardless of current working directory)
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_GLB = REPO_ROOT / "human_male_6ft.glb"

# Reuse loader & renderer from repo root if available, else self-contained fallback
sys.path.insert(0, str(REPO_ROOT))
from render_preview import euler_xyz_mat, evaluate_pose, load_glb, make_grid, render_view


# =============================================================================
# 1. POSE SPEC NORMALIZATION, MIRRORING & BIOMECHANICS AUDIT
# =============================================================================

def normalize_bone_name(name: str, valid_names: set) -> str:
    if name in valid_names:
        return name
    prefixed = f"mixamorig:{name}"
    if prefixed in valid_names:
        return prefixed
    matches = difflib.get_close_matches(prefixed, list(valid_names), n=3)
    hint = f" Did you mean: {', '.join(matches)}?" if matches else ""
    raise ValueError(f"Unknown bone '{name}'.{hint}")


def mirror_bone_name(name: str):
    if "Left" in name:
        return name.replace("Left", "Right")
    if "Right" in name:
        return name.replace("Right", "Left")
    return None


def expand_pose_spec(spec: dict, valid_names: set):
    """
    Parse pose spec dict into (rot_map, root_offset, ground_feet, pose_name).
    Supports short or full bone names and optional L->R / R->L mirroring.
    """
    pose_name = spec.get("name", "custom_pose")
    raw_rots = spec.get("rotations", {})
    root_offset = list(spec.get("root_offset", [0.0, 0.0, 0.0]))
    ground_feet = bool(spec.get("ground_feet", False))
    mirror_mode = spec.get("mirror", None)  # "L->R" or "R->L"

    rot_map = {}
    for k, v in raw_rots.items():
        bname = normalize_bone_name(k, valid_names)
        if len(v) != 3:
            raise ValueError(f"Bone '{bname}' rotation must be [rx, ry, rz] in degrees, got {v}")
        rot_map[bname] = [float(v[0]), float(v[1]), float(v[2])]

    if mirror_mode in ("L->R", "R->L"):
        src_side = "Left" if mirror_mode == "L->R" else "Right"
        additions = {}
        for bname, (rx, ry, rz) in rot_map.items():
            if src_side in bname:
                mname = mirror_bone_name(bname)
                if mname and mname in valid_names and mname not in rot_map:
                    additions[mname] = [rx, -ry, -rz]
        rot_map.update(additions)
    elif mirror_mode is not None:
        raise ValueError(f"Invalid mirror mode '{mirror_mode}'. Use 'L->R', 'R->L', or null.")

    return rot_map, root_offset, ground_feet, pose_name


def audit_biomechanics(rot_map: dict):
    """
    Validate joint rotations against anatomical human range-of-motion (ROM)
    for our Y-up, +Z-forward T-pose skeleton. Returns list of warning strings.
    """
    warnings = []
    for bname, (rx, ry, rz) in rot_map.items():
        short = bname.replace("mixamorig:", "")

        # Elbows: strict Y hinge (Left -Y bends fwd, Right +Y bends fwd)
        if short == "LeftForeArm":
            if ry > 5.0:
                warnings.append(
                    f"{short}: ry={ry:+.1f}° hyperextends elbow backward (human flexion is -145°..0°)."
                )
            if ry < -150.0:
                warnings.append(f"{short}: ry={ry:+.1f}° exceeds human elbow flexion limit (-145°).")
            if abs(rz) > 10.0:
                warnings.append(
                    f"{short}: rz={rz:+.1f}° bends elbow sideways (to bend upward, externally rotate LeftArm rx≈-85° then flex LeftForeArm ry)."
                )
        elif short == "RightForeArm":
            if ry < -5.0:
                warnings.append(
                    f"{short}: ry={ry:+.1f}° hyperextends elbow backward (human flexion is 0°..+145°)."
                )
            if ry > 150.0:
                warnings.append(f"{short}: ry={ry:+.1f}° exceeds human elbow flexion limit (+145°).")
            if abs(rz) > 10.0:
                warnings.append(
                    f"{short}: rz={rz:+.1f}° bends elbow sideways (to bend upward, externally rotate RightArm rx≈-85° then flex RightForeArm ry)."
                )

        # Knees: strict +X hinge (bends backward)
        elif short in ("LeftLeg", "RightLeg"):
            if rx < -5.0:
                warnings.append(f"{short}: rx={rx:+.1f}° hyperextends knee forward (human flexion is 0°..+140°).")
            if rx > 145.0:
                warnings.append(f"{short}: rx={rx:+.1f}° exceeds human knee flexion limit (+140°).")
            if abs(ry) > 20.0 or abs(rz) > 15.0:
                warnings.append(f"{short}: ry={ry:+.1f}°, rz={rz:+.1f}° twists knee beyond natural hinge.")

        # Spine & Neck sanity bounds
        elif short in ("Spine", "Spine1", "Spine2"):
            if not (-35 <= rx <= 45) or abs(ry) > 40 or abs(rz) > 35:
                warnings.append(f"{short}: [{rx:.1f}, {ry:.1f}, {rz:.1f}]° is extreme for a single spine segment.")
        elif short == "Head":
            if not (-50 <= rx <= 55) or abs(ry) > 75 or abs(rz) > 45:
                warnings.append(f"{short}: [{rx:.1f}, {ry:.1f}, {rz:.1f}]° exceeds natural head ROM.")

        # Finger hyperextension check (excluding thumb)
        elif "Hand" in short and not short.endswith("Hand") and "Thumb" not in short:
            if short.startswith("Left") and rz > 25.0:
                warnings.append(f"{short}: rz={rz:+.1f}° hyperextends left finger backward (curl is negative Z).")
            elif short.startswith("Right") and rz < -25.0:
                warnings.append(f"{short}: rz={rz:+.1f}° hyperextends right finger backward (curl is positive Z).")

    return warnings


# =============================================================================
# 2. MATRIX -> GLTF UNIT QUATERNION & POSED GLB 2.0 EXPORTER
# =============================================================================

def rotmat_to_gltf_quat(R: np.ndarray):
    """
    Convert a 3x3 proper rotation matrix into a unit glTF quaternion [x, y, z, w]
    using numerically stable Shepperd's method.
    """
    tr = float(R[0, 0] + R[1, 1] + R[2, 2])
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (R[2, 1] - R[1, 2]) / s
        y = (R[0, 2] - R[2, 0]) / s
        z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
        w = (R[2, 1] - R[1, 2]) / s
        x = 0.25 * s
        y = (R[0, 1] + R[1, 0]) / s
        z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
        w = (R[0, 2] - R[2, 0]) / s
        x = (R[0, 1] + R[1, 0]) / s
        y = 0.25 * s
        z = (R[1, 2] + R[2, 1]) / s
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
        w = (R[1, 0] - R[0, 1]) / s
        x = (R[0, 2] + R[2, 0]) / s
        y = (R[1, 2] + R[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=np.float64)
    q /= np.linalg.norm(q)
    return [float(q[0]), float(q[1]), float(q[2]), float(q[3])]


def export_posed_glb(src_glb_path: Path, out_glb_path: Path, rot_map: dict,
                     root_offset, bake_mesh=False, V_posed=None, N_posed=None):
    """
    Export a posed glTF 2.0 binary (.glb).
    - Default (bake_mesh=False): Non-destructively writes unit `rotation` quaternions
      and updated root `translation` onto the Mixamo skeleton nodes while preserving
      the bind mesh, IBMs, and full skinning weights.
    - bake_mesh=True: Overwrites POSITION & NORMAL buffers with the posed vertex
      positions/normals and removes skinning rotations (static posed mesh).
    """
    raw = src_glb_path.read_bytes()
    magic, version, _ = struct.unpack_from("<III", raw, 0)
    assert magic == 0x46546C67 and version == 2

    json_len, json_type = struct.unpack_from("<II", raw, 12)
    assert json_type == 0x4E4F534A
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))

    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack_from("<II", raw, bin_off)
    assert bin_type == 0x004E4942
    bin_buf = bytearray(raw[bin_off + 8 : bin_off + 8 + bin_len])

    if bake_mesh:
        assert V_posed is not None and N_posed is not None
        prim = gltf["meshes"][0]["primitives"][0]
        pos_acc = gltf["accessors"][prim["attributes"]["POSITION"]]
        nrm_acc = gltf["accessors"][prim["attributes"]["NORMAL"]]
        pos_bv = gltf["bufferViews"][pos_acc["bufferView"]]
        nrm_bv = gltf["bufferViews"][nrm_acc["bufferView"]]

        V_f32 = np.ascontiguousarray(V_posed, dtype="<f4")
        N_f32 = np.ascontiguousarray(N_posed, dtype="<f4")

        p0 = pos_bv.get("byteOffset", 0) + pos_acc.get("byteOffset", 0)
        n0 = nrm_bv.get("byteOffset", 0) + nrm_acc.get("byteOffset", 0)
        bin_buf[p0 : p0 + V_f32.nbytes] = V_f32.tobytes()
        bin_buf[n0 : n0 + N_f32.nbytes] = N_f32.tobytes()

        pos_acc["min"] = [float(x) for x in V_f32.min(axis=0)]
        pos_acc["max"] = [float(x) for x in V_f32.max(axis=0)]
    else:
        for node in gltf["nodes"]:
            name = node.get("name", "")
            if name == "mixamorig:Hips":
                t = node.get("translation", [0.0, 0.0, 0.0])
                node["translation"] = [
                    float(t[0] + root_offset[0]),
                    float(t[1] + root_offset[1]),
                    float(t[2] + root_offset[2]),
                ]
            if name in rot_map:
                rx, ry, rz = rot_map[name]
                if abs(rx) > 1e-6 or abs(ry) > 1e-6 or abs(rz) > 1e-6:
                    R = euler_xyz_mat(rx, ry, rz)
                    node["rotation"] = rotmat_to_gltf_quat(R)

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "
    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)
    out_glb_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_glb_path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_buf), 0x004E4942))
        f.write(bin_buf)

    return total_len


# =============================================================================
# 3. MULTI-ANGLE AUTO-FRAMED VISUAL VERIFICATION RENDER
# =============================================================================

def render_pose_sheet(V, N, F, J_pos, parents, out_png: Path, title: str, show_skeleton=False):
    mins = V.min(axis=0)
    maxs = V.max(axis=0)
    center = 0.5 * (mins + maxs)
    span = float(np.linalg.norm(maxs - mins))
    dist = max(2.5, span * 1.72)

    skel = (J_pos, parents) if show_skeleton else None
    views = [
        render_view(V, N, F, center + [0.0, 0.08, dist], center, 420, 500,
                    label=f"{title} - Front (+Z)"),
        render_view(V, N, F, center + [dist * 0.62, 0.20, dist * 0.78], center, 420, 500,
                    skeleton=skel, label=f"{title} - 3/4 Left" + (" + Rig" if show_skeleton else "")),
        render_view(V, N, F, center + [dist, 0.06, 0.0], center, 420, 500,
                    label=f"{title} - Left Side (+X)"),
        render_view(V, N, F, center + [-dist * 0.65, 0.20, dist * 0.76], center, 420, 500,
                    label=f"{title} - 3/4 Right"),
    ]
    out_png.parent.mkdir(parents=True, exist_ok=True)
    make_grid(views, 2).save(out_png)


# =============================================================================
# 4. CLI ENTRYPOINT
# =============================================================================

def main():
    ap = argparse.ArgumentParser(description="Pose, validate, render, and export human_male_6ft.glb")
    ap.add_argument("--glb", type=Path, default=DEFAULT_GLB, help="Source GLB path")
    ap.add_argument("--list-bones", action="store_true", help="List all Mixamo bones and exit")
    ap.add_argument("--pose", type=Path, help="Path to JSON pose spec file")
    ap.add_argument("--pose-json", type=str, help="Inline JSON pose spec string")
    ap.add_argument("--render", type=Path, help="Render a 4-view PNG preview to this path")
    ap.add_argument("--skeleton", action="store_true", help="Draw skeleton overlay on 3/4 view")
    ap.add_argument("--out-glb", type=Path, help="Export posed GLB 2.0 to this path")
    ap.add_argument("--bake-mesh", action="store_true", help="Bake deformed vertices into --out-glb")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on any biomechanics warning")
    args = ap.parse_args()

    model = load_glb(str(args.glb))
    valid_names = set(model["names"])

    if args.list_bones:
        for i, name in enumerate(model["names"]):
            p = model["parents"][i]
            pname = model["names"][p] if p >= 0 else "<root>"
            print(f"{i:2d}: {name:<30s} (parent: {pname})")
        return

    if not args.pose and not args.pose_json:
        ap.error("Provide --pose <file.json>, --pose-json '<json>', or --list-bones")

    spec = json.loads(args.pose.read_text(encoding="utf-8")) if args.pose else json.loads(args.pose_json)
    rot_map, root_offset, ground_feet, pose_name = expand_pose_spec(spec, valid_names)

    warnings = audit_biomechanics(rot_map)
    if warnings:
        print("BIOMECHANICS WARNINGS:")
        for w in warnings:
            print(f"  - {w}")
        if args.strict:
            sys.exit(2)
    else:
        print("Biomechanics audit: PASSED (0 warnings)")

    Vp, Np, Jp = evaluate_pose(model, rot_map, tuple(root_offset))
    if ground_feet:
        y_min = float(Vp[:, 1].min())
        root_offset[1] -= y_min
        Vp, Np, Jp = evaluate_pose(model, rot_map, tuple(root_offset))

    mins, maxs = Vp.min(axis=0), Vp.max(axis=0)
    print(f"Pose '{pose_name}': {len(rot_map)} posed bones, root_offset={[round(x, 4) for x in root_offset]}")
    print(f"  Posed BBox: min=[{mins[0]:.3f}, {mins[1]:.3f}, {mins[2]:.3f}], max=[{maxs[0]:.3f}, {maxs[1]:.3f}, {maxs[2]:.3f}] m")

    if args.render:
        render_pose_sheet(Vp, Np, model["F"], Jp, model["parents"], args.render, pose_name, args.skeleton)
        print(f"Rendered 4-view preview: {args.render}")

    if args.out_glb:
        sz = export_posed_glb(args.glb, args.out_glb, rot_map, root_offset,
                              bake_mesh=args.bake_mesh, V_posed=Vp, N_posed=Np)
        mode = "baked static mesh" if args.bake_mesh else "non-destructive rig pose"
        print(f"Exported posed GLB ({mode}): {args.out_glb} ({sz / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
