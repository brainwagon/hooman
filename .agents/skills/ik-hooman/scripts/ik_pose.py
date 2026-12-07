#!/usr/bin/env python3
"""
Hybrid Analytic + Constrained Full-Body Inverse Kinematics (IK) Solver
for human_male_6ft.glb (6'0" / 1.8288 m Male, 65-Bone Mixamo Skeleton).

Features:
  - Exact closed-form 2-bone analytic IK with pole vectors (zero pre-bend error!)
  - Strict 1-DOF anatomical hinges (elbows around Y, knees around +X)
  - Automatic clavicle elevation/protraction for overhead & forward arm reaches
  - Bounded least-squares spine lean/reach when hand targets extend past arm reach
  - Natural 35/65 Neck/Head look-at gaze targeting
  - Automatic foot sole leveling (keep_flat + optional yaw/pitch)
  - Optional FK overrides (fingers, wrists) & automatic floor grounding
  - Multi-view studio visual preview with 3D IK target & pole overlays
  - Exports both pose-hooman compatible JSON and posed glTF 2.0 (.glb) files
"""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import ImageDraw
from scipy.optimize import least_squares

# Locate repo root and reuse existing loader, renderer, biomechanics auditor, and GLB exporter
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_GLB = REPO_ROOT / "human_male_6ft.glb"
POSE_SCRIPTS = REPO_ROOT / ".agents" / "skills" / "pose-hooman" / "scripts"

sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(POSE_SCRIPTS))

from render_preview import euler_xyz_mat, evaluate_pose, load_glb, make_grid, render_view
from pose_character import audit_biomechanics, export_posed_glb, normalize_bone_name


# =============================================================================
# 1. ROTATION UTILITIES (R = Rz * Ry * Rx)
# =============================================================================

def rotmat_to_euler_xyz_deg(R: np.ndarray):
    """Extract [rx, ry, rz] degrees such that euler_xyz_mat(rx, ry, rz) == R."""
    sy = float(np.clip(-R[2, 0], -1.0, 1.0))
    ry = math.asin(sy)
    cy = math.cos(ry)
    if abs(cy) > 1e-6:
        rx = math.atan2(R[2, 1], R[2, 2])
        rz = math.atan2(R[1, 0], R[0, 0])
    else:
        rx = 0.0
        rz = math.atan2(-R[0, 1], R[1, 1])
    return [math.degrees(rx), math.degrees(ry), math.degrees(rz)]


def fk_world_transforms(model, rot_map: dict, root_offset=(0.0, 0.0, 0.0)):
    """Compute world 4x4 transform matrix for every bone in the skeleton."""
    n_j = len(model["names"])
    world_M = [None] * n_j
    for ji in range(n_j):
        name = model["names"][ji]
        M_local = np.eye(4, dtype=np.float64)
        t = model["translations"][ji].copy()
        if ji == 0:
            t = t + np.array(root_offset, dtype=np.float64)
        M_local[:3, 3] = t
        if name in rot_map:
            M_local[:3, :3] = euler_xyz_mat(*rot_map[name])
        p = model["parents"][ji]
        world_M[ji] = M_local if p < 0 else (world_M[p] @ M_local)
    return world_M


def bone_index_map(model):
    return {name: i for i, name in enumerate(model["names"])}


# =============================================================================
# 2. EXACT CLOSED-FORM 2-BONE ANALYTIC IK WITH ANATOMICAL HINGE & POLE VECTOR
# =============================================================================

def solve_two_bone_ik(model, rot_map: dict, root_offset, limb: str, target_pos,
                      pole_pos=None, forearm_twist_deg=0.0, keep_flat=True,
                      foot_yaw_deg=0.0, foot_pitch_deg=0.0):
    """
    Solve exact 2-bone IK for:
      limb in {'LeftHand', 'RightHand', 'LeftFoot', 'RightFoot'}

    Guarantees:
      - Exact target position whenever within reachable ROM (accounts for exact rest pre-bend!)
      - Strict 1-DOF anatomical hinge at Elbow (Y) or Knee (+X)
      - Smooth pole-vector plane alignment
    """
    bmap = bone_index_map(model)

    if limb == "LeftHand":
        bA, bB, bC = "mixamorig:LeftArm", "mixamorig:LeftForeArm", "mixamorig:LeftHand"
        hinge_axis, phi_min, phi_max = "Y", math.radians(-142.0), 0.0
        fallback_pole_local = np.array([0.0, 0.0, -1.0])
        side = +1.0
        is_arm = True
    elif limb == "RightHand":
        bA, bB, bC = "mixamorig:RightArm", "mixamorig:RightForeArm", "mixamorig:RightHand"
        hinge_axis, phi_min, phi_max = "Y", 0.0, math.radians(142.0)
        fallback_pole_local = np.array([0.0, 0.0, -1.0])
        side = -1.0
        is_arm = True
    elif limb == "LeftFoot":
        bA, bB, bC = "mixamorig:LeftUpLeg", "mixamorig:LeftLeg", "mixamorig:LeftFoot"
        hinge_axis, phi_min, phi_max = "X", 0.0, math.radians(138.0)
        fallback_pole_local = np.array([0.0, 0.0, 1.0])
        side = +1.0
        is_arm = False
    elif limb == "RightFoot":
        bA, bB, bC = "mixamorig:RightUpLeg", "mixamorig:RightLeg", "mixamorig:RightFoot"
        hinge_axis, phi_min, phi_max = "X", 0.0, math.radians(138.0)
        fallback_pole_local = np.array([0.0, 0.0, 1.0])
        side = -1.0
        is_arm = False
    else:
        raise ValueError(f"Unsupported IK effector '{limb}'")

    iA, iB, iC = bmap[bA], bmap[bB], bmap[bC]
    iP = model["parents"][iA]

    # Current world frame of parent P and root joint A
    world_M = fk_world_transforms(model, rot_map, root_offset)
    R_parent = world_M[iP][:3, :3] if iP >= 0 else np.eye(3)
    P_A = world_M[iA][:3, 3]

    # Exact rest bone offset vectors (captures subtle pre-bend hints!)
    v1 = model["translations"][iB].copy()
    v2 = model["translations"][iC].copy()
    L1 = float(np.linalg.norm(v1))
    L2 = float(np.linalg.norm(v2))

    T = np.array(target_pos, dtype=np.float64)
    D = T - P_A
    d_req = float(np.linalg.norm(D))

    # Smart default anatomical pole vector if omitted
    if pole_pos is None:
        if is_arm:
            # Default elbow pole: down, slightly back and outward from shoulder
            P_pole = P_A + np.array([side * 0.35, -0.45, -0.55])
        else:
            # Default knee pole: forward and slightly outward from hip
            P_pole = P_A + np.array([side * 0.14, -0.30, 0.70])
    else:
        P_pole = np.array(pole_pos, dtype=np.float64)

    # 1. Exact closed-form hinge angle phi solving ||v1 + R_hinge(phi) @ v2||^2 = d^2
    #    Optionally account for forearm axial twist applied before hinge (R = Ry(phi) @ Rx(twist))
    v2_eff = euler_xyz_mat(forearm_twist_deg, 0.0, 0.0) @ v2 if (is_arm and abs(forearm_twist_deg) > 1e-6) else v2

    if hinge_axis == "Y":
        # ||v1 + Ry(phi) @ v2||^2 = C0 + A*cos(phi) + B*sin(phi)
        C0 = float(np.dot(v1, v1) + np.dot(v2_eff, v2_eff) + 2.0 * v1[1] * v2_eff[1])
        A = float(2.0 * (v1[0] * v2_eff[0] + v1[2] * v2_eff[2]))
        B = float(2.0 * (v1[0] * v2_eff[2] - v1[2] * v2_eff[0]))
    else:
        # ||v1 + Rx(phi) @ v2||^2 = C0 + A*cos(phi) + B*sin(phi)
        C0 = float(np.dot(v1, v1) + np.dot(v2_eff, v2_eff) + 2.0 * v1[0] * v2_eff[0])
        A = float(2.0 * (v1[1] * v2_eff[1] + v1[2] * v2_eff[2]))
        B = float(2.0 * (v1[2] * v2_eff[1] - v1[1] * v2_eff[2]))

    R_amp = math.hypot(A, B)
    phi0 = math.atan2(B, A)

    # Evaluate exact distance bounds over allowed anatomical range [phi_min, phi_max]
    d2_target = d_req * d_req
    rhs = np.clip((d2_target - C0) / max(R_amp, 1e-12), -1.0, 1.0)
    delta = math.acos(float(rhs))

    # Candidate roots wrapped to [-pi, pi]
    def wrap_pi(a):
        return (a + math.pi) % (2.0 * math.pi) - math.pi

    cands = [wrap_pi(phi0 - delta), wrap_pi(phi0 + delta), phi_min, phi_max]
    # Pick candidate inside [phi_min, phi_max] (clamped) that minimizes |dist - d_req|
    best_phi = 0.0
    best_err = 1e9
    for ph in cands:
        ph_c = float(np.clip(ph, phi_min, phi_max))
        d2_c = C0 + A * math.cos(ph_c) + B * math.sin(ph_c)
        err = abs(math.sqrt(max(0.0, d2_c)) - d_req)
        if err < best_err - 1e-9:
            best_err = err
            best_phi = ph_c

    # 2. Local effector vector & local pole direction in A's local frame
    if hinge_axis == "Y":
        R_B_local = euler_xyz_mat(forearm_twist_deg, math.degrees(best_phi), 0.0)
        rot_B_deg = [float(forearm_twist_deg), math.degrees(best_phi), 0.0]
    else:
        R_B_local = euler_xyz_mat(math.degrees(best_phi), 0.0, 0.0)
        rot_B_deg = [math.degrees(best_phi), 0.0, 0.0]

    v_AC_local = v1 + R_B_local @ v2
    d_actual = float(np.linalg.norm(v_AC_local))
    e1_l = v_AC_local / max(d_actual, 1e-12)

    p_local = v1 - float(np.dot(v1, e1_l)) * e1_l
    if float(np.linalg.norm(p_local)) < 1e-5:
        p_local = fallback_pole_local - float(np.dot(fallback_pole_local, e1_l)) * e1_l
    e2_l = p_local / max(float(np.linalg.norm(p_local)), 1e-12)
    e3_l = np.cross(e1_l, e2_l)
    F_local = np.column_stack([e1_l, e2_l, e3_l])

    # 3. World target basis F_world aligning e1 -> target direction, e2 -> pole plane
    e1_w = D / max(d_req, 1e-12)
    p_world = (P_pole - P_A) - float(np.dot(P_pole - P_A, e1_w)) * e1_w
    if float(np.linalg.norm(p_world)) < 1e-5:
        # Degenerate pole collinear with target: pick safe orthogonal fallback
        fb = np.array([0.0, 0.0, -1.0]) if is_arm else np.array([0.0, 0.0, 1.0])
        p_world = fb - float(np.dot(fb, e1_w)) * e1_w
        if float(np.linalg.norm(p_world)) < 1e-5:
            p_world = np.cross(e1_w, np.array([1.0, 0.0, 0.0]))
    e2_w = p_world / max(float(np.linalg.norm(p_world)), 1e-12)
    e3_w = np.cross(e1_w, e2_w)
    F_world = np.column_stack([e1_w, e2_w, e3_w])

    # Exact world & local rotation for upper bone A
    R_A_world = F_world @ F_local.T
    R_A_local = R_parent.T @ R_A_world

    rot_map[bA] = rotmat_to_euler_xyz_deg(R_A_local)
    rot_map[bB] = rot_B_deg

    # 4. Optional foot leveling (keeps sole flat on ground Y=0 with optional yaw/pitch)
    if not is_arm and keep_flat:
        R_shin_world = R_A_world @ R_B_local
        # Desired world foot orientation: level on ground, rotated by yaw around Y and pitch around X
        R_foot_world = euler_xyz_mat(foot_pitch_deg, foot_yaw_deg, 0.0)
        R_foot_local = R_shin_world.T @ R_foot_world
        fx, fy, fz = rotmat_to_euler_xyz_deg(R_foot_local)
        # Clamp gently within realistic ankle ROM
        rot_map[bC] = [
            float(np.clip(fx, -45.0, 60.0)),
            float(np.clip(fy, -30.0, 30.0)),
            float(np.clip(fz, -30.0, 30.0)),
        ]

    # Verify solved effector position
    world_after = fk_world_transforms(model, rot_map, root_offset)
    P_C_solved = world_after[iC][:3, 3]
    err_m = float(np.linalg.norm(P_C_solved - T))
    return {
        "limb": limb,
        "target": T.tolist(),
        "pole": P_pole.tolist(),
        "solved": P_C_solved.tolist(),
        "error_mm": err_m * 1000.0,
        "hinge_deg": math.degrees(best_phi),
        "max_reach_m": L1 + L2,
        "requested_dist_m": d_req,
    }


# =============================================================================
# 3. CLAVICLE AUTO-LIFT, SPINE REACH OPTIMIZER & LOOK-AT GAZE
# =============================================================================

def apply_clavicle_auto_lift(model, rot_map: dict, root_offset, targets: dict):
    """
    Naturally elevate and protract LeftShoulder / RightShoulder when hand targets
    reach high overhead or far forward/across the body.
    """
    bmap = bone_index_map(model)
    world_M = fk_world_transforms(model, rot_map, root_offset)

    for limb, b_clav, b_arm, side in [
        ("LeftHand", "mixamorig:LeftShoulder", "mixamorig:LeftArm", +1.0),
        ("RightHand", "mixamorig:RightShoulder", "mixamorig:RightArm", -1.0),
    ]:
        if limb not in targets:
            continue
        T = np.array(targets[limb]["pos"], dtype=np.float64)
        P_sh = world_M[bmap[b_arm]][:3, 3]
        R_sp2 = world_M[bmap["mixamorig:Spine2"]][:3, :3]
        rel = R_sp2.T @ (T - P_sh)  # target relative to shoulder in torso frame

        # Elevation shrug when reaching above shoulder (rel.y > 0.05)
        elev = float(np.clip((rel[1] - 0.05) / 0.45, -0.25, 1.0)) * 16.0
        # Slight drop when arm reaches well below waist
        if rel[1] < -0.35:
            elev = max(-6.0, (rel[1] + 0.35) * 18.0)

        # Forward protraction when reaching forward (+Z) or across midline
        protract = float(np.clip((rel[2] - 0.15) / 0.45, -0.3, 1.0)) * 12.0

        # LeftShoulder: +Z shrugs up, -Y protracts fwd; RightShoulder mirrors both!
        rot_map[b_clav] = [0.0, -side * protract, side * elev]


def solve_spine_reach(model, rot_map: dict, root_offset, targets: dict,
                      spine_lean=None, auto_spine_reach=True):
    """
    Optimize Spine, Spine1, Spine2 Euler angles within strict human ROM bounds
    so the upper torso leans and twists smoothly toward an explicit spine_lean
    target or automatically extends reach when a hand target exceeds arm length.
    """
    bmap = bone_index_map(model)
    spine_bones = ["mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2"]

    # Determine if we have reach deficits or an explicit spine_lean goal
    world0 = fk_world_transforms(model, rot_map, root_offset)
    hand_goals = []
    need_opt = False

    for limb, b_arm, b_fa, b_hand in [
        ("LeftHand", "mixamorig:LeftArm", "mixamorig:LeftForeArm", "mixamorig:LeftHand"),
        ("RightHand", "mixamorig:RightArm", "mixamorig:RightForeArm", "mixamorig:RightHand"),
    ]:
        if limb not in targets:
            continue
        T = np.array(targets[limb]["pos"], dtype=np.float64)
        L_arm = float(np.linalg.norm(model["translations"][bmap[b_fa]]) +
                      np.linalg.norm(model["translations"][bmap[b_hand]]))
        P_sh = world0[bmap[b_arm]][:3, 3]
        d = float(np.linalg.norm(T - P_sh))
        # Aim for comfortable 94% max reach so elbow keeps a natural slight bend
        hand_goals.append((bmap[b_arm], T, L_arm * 0.95))
        if auto_spine_reach and d > L_arm * 0.94:
            need_opt = True

    if spine_lean is not None:
        need_opt = True

    if not need_opt:
        return

    # Parameter vector x (9 values): [rx, ry, rz] for Spine, Spine1, Spine2
    x0 = np.zeros(9, dtype=np.float64)
    for k, bn in enumerate(spine_bones):
        if bn in rot_map:
            x0[3 * k : 3 * k + 3] = rot_map[bn]

    lb = np.array([-18, -22, -16] * 3, dtype=np.float64)
    ub = np.array([ 28,  22,  16] * 3, dtype=np.float64)
    x0 = np.clip(x0, lb + 1e-3, ub - 1e-3)

    i_sp2 = bmap["mixamorig:Spine2"]
    P_sp2_0 = world0[i_sp2][:3, 3]

    def residuals(x):
        rm = dict(rot_map)
        for k, bn in enumerate(spine_bones):
            rm[bn] = [x[3 * k], x[3 * k + 1], x[3 * k + 2]]
        wm = fk_world_transforms(model, rm, root_offset)

        res = []
        # 1. Pull shoulders within comfortable reach of hand targets
        for i_arm, T, r_comfort in hand_goals:
            P_sh = wm[i_arm][:3, 3]
            d = float(np.linalg.norm(T - P_sh))
            excess = max(0.0, d - r_comfort)
            res.append(excess * 14.0)

        # 2. Explicit spine_lean target (aim upper chest forward vector + lean slightly toward target)
        if spine_lean is not None:
            lt = np.array(spine_lean["target"], dtype=np.float64)
            w = float(spine_lean.get("weight", 0.45))
            P_sp2 = wm[i_sp2][:3, 3]
            R_sp2 = wm[i_sp2][:3, :3]
            to_t = lt - P_sp2
            to_t_n = to_t / max(float(np.linalg.norm(to_t)), 1e-6)
            fwd_sp2 = R_sp2[:, 2]  # +Z chest forward
            res.extend((w * 1.8 * (fwd_sp2 - to_t_n)).tolist())
            # Also slightly shift chest position toward target
            shift_des = (lt - P_sp2_0) * (0.25 * w)
            res.extend((1.2 * ((P_sp2 - P_sp2_0) - shift_des)).tolist())

        # 3. Smoothness & minimal-effort regularization across all 3 spine segments
        res.extend((x * 0.015).tolist())
        # Encourage even bend distribution between Spine, Spine1, Spine2
        res.extend(((x[0:3] - x[3:6]) * 0.025).tolist())
        res.extend(((x[3:6] - x[6:9]) * 0.025).tolist())
        return np.array(res, dtype=np.float64)

    sol = least_squares(residuals, x0, bounds=(lb, ub), max_nfev=80, ftol=1e-5)
    for k, bn in enumerate(spine_bones):
        rot_map[bn] = [float(sol.x[3 * k]), float(sol.x[3 * k + 1]), float(sol.x[3 * k + 2])]


def solve_look_at(model, rot_map: dict, root_offset, look_target):
    """
    Aim the head & eyes toward a 3D world point, distributing 35% to Neck and
    65% to Head within natural human cervical ROM.
    """
    bmap = bone_index_map(model)
    world_M = fk_world_transforms(model, rot_map, root_offset)
    i_sp2 = bmap["mixamorig:Spine2"]
    i_head = bmap["mixamorig:Head"]

    R_sp2 = world_M[i_sp2][:3, :3]
    # Eye center sits ~11 cm above Head pivot
    P_eyes = world_M[i_head][:3, 3] + world_M[i_head][:3, :3] @ np.array([0.0, 0.11, 0.09])
    v_world = np.array(look_target, dtype=np.float64) - P_eyes
    if float(np.linalg.norm(v_world)) < 1e-4:
        return

    # Express gaze direction in Spine2 local frame (+Z forward, +Y up, +X left)
    v_loc = R_sp2.T @ (v_world / np.linalg.norm(v_world))

    # Yaw around +Y: +Y turns +Z toward +X (left!) -> yaw = atan2(vx, vz)
    yaw_deg = math.degrees(math.atan2(v_loc[0], max(v_loc[2], 1e-4) if v_loc[2] > -0.2 else v_loc[2]))
    # Pitch around +X: +X pitches +Z downward (-Y) -> pitch = -asin(vy)
    pitch_deg = -math.degrees(math.asin(float(np.clip(v_loc[1], -0.95, 0.95))))

    yaw_deg = float(np.clip(yaw_deg, -65.0, 65.0))
    pitch_deg = float(np.clip(pitch_deg, -42.0, 48.0))

    rot_map["mixamorig:Neck"] = [pitch_deg * 0.35, yaw_deg * 0.35, 0.0]
    rot_map["mixamorig:Head"] = [pitch_deg * 0.65, yaw_deg * 0.65, 0.0]


# =============================================================================
# 4. FULL IK PIPELINE & TARGET-OVERLAY RENDERING
# =============================================================================

def solve_full_ik(model, spec: dict):
    """Run the complete layered humanoid IK solver on an IK spec dictionary."""
    valid_names = set(model["names"])
    pose_name = spec.get("name", "IK Pose")
    hips_cfg = spec.get("hips", {})
    root_offset = list(hips_cfg.get("offset", [0.0, 0.0, 0.0]))
    rot_map = {}

    if "rotation" in hips_cfg:
        r = hips_cfg["rotation"]
        rot_map["mixamorig:Hips"] = [float(r[0]), float(r[1]), float(r[2])]

    targets = spec.get("targets", {})
    auto_spine = bool(spec.get("auto_spine_reach", True))
    auto_clav = bool(spec.get("auto_clavicle", True))
    spine_lean = spec.get("spine_lean", None)

    # 1. Spine reach / torso lean
    solve_spine_reach(model, rot_map, root_offset, targets,
                      spine_lean=spine_lean, auto_spine_reach=auto_spine)

    # 2. Clavicle auto-lift/protraction
    if auto_clav:
        apply_clavicle_auto_lift(model, rot_map, root_offset, targets)

    # 3. Analytic 2-bone limb IK for every specified effector
    reports = []
    for limb in ("LeftHand", "RightHand", "LeftFoot", "RightFoot"):
        if limb not in targets:
            continue
        tcfg = targets[limb]
        if isinstance(tcfg, (list, tuple)):
            tcfg = {"pos": tcfg}
        rep = solve_two_bone_ik(
            model, rot_map, root_offset, limb,
            target_pos=tcfg["pos"],
            pole_pos=tcfg.get("pole", None),
            forearm_twist_deg=float(tcfg.get("forearm_twist_deg", 0.0)),
            keep_flat=bool(tcfg.get("keep_flat", True)),
            foot_yaw_deg=float(tcfg.get("yaw_deg", 0.0)),
            foot_pitch_deg=float(tcfg.get("pitch_deg", 0.0)),
        )
        reports.append(rep)

    # 4. Gaze look-at
    look_at = spec.get("look_at", None)
    if look_at is not None:
        solve_look_at(model, rot_map, root_offset, look_at)

    # 5. Optional FK overrides (fingers, wrist tilts, untargeted limbs)
    for k, v in spec.get("fk_overrides", {}).items():
        bname = normalize_bone_name(k, valid_names)
        rot_map[bname] = [float(v[0]), float(v[1]), float(v[2])]

    # 6. Evaluate posed mesh & optional floor grounding
    Vp, Np, Jp = evaluate_pose(model, rot_map, tuple(root_offset))
    ground_shift = 0.0
    if bool(spec.get("ground_feet", False)):
        ground_shift = -float(Vp[:, 1].min())
        root_offset[1] += ground_shift
        Vp, Np, Jp = evaluate_pose(model, rot_map, tuple(root_offset))
        # Shift reported target/pole y by ground_shift so overlay markers match grounded pose!
        for rep in reports:
            rep["target"][1] += ground_shift
            rep["pole"][1] += ground_shift
            rep["solved"][1] += ground_shift

    return {
        "name": pose_name,
        "rot_map": rot_map,
        "root_offset": root_offset,
        "ground_shift": ground_shift,
        "reports": reports,
        "look_at": ([look_at[0], look_at[1] + ground_shift, look_at[2]] if look_at is not None else None),
        "V": Vp, "N": Np, "J": Jp,
    }


def draw_3d_markers(pil_img, cam_pos, target, reports, look_at=None, fov_deg=35.0):
    """Draw 3D IK target crosshairs (green), pole diamonds (cyan), and look-at star (gold)."""
    width, height = pil_img.size
    cam_pos = np.array(cam_pos, dtype=np.float64)
    target = np.array(target, dtype=np.float64)
    fwd = target - cam_pos
    fwd /= np.linalg.norm(fwd)
    up_w = np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, up_w); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f_scale = 0.5 * height / math.tan(math.radians(fov_deg * 0.5))

    def proj(pt):
        rel = np.array(pt, dtype=np.float64) - cam_pos
        vz = float(np.dot(rel, fwd))
        if vz <= 0.05:
            return None
        sx = width * 0.5 + f_scale * (float(np.dot(rel, right)) / vz)
        sy = height * 0.5 - f_scale * (float(np.dot(rel, up)) / vz)
        return (sx, sy)

    draw = ImageDraw.Draw(pil_img)
    for rep in reports:
        tp = proj(rep["target"])
        if tp:
            x, y = tp
            r = 7
            draw.ellipse([x - r, y - r, x + r, y + r], outline=(20, 195, 75), width=2)
            draw.line([(x - r - 3, y), (x + r + 3, y)], fill=(20, 195, 75), width=2)
            draw.line([(x, y - r - 3), (x, y + r + 3)], fill=(20, 195, 75), width=2)
        pp = proj(rep["pole"])
        if pp:
            x, y = pp
            r = 5
            draw.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)],
                         outline=(0, 170, 220), fill=(180, 240, 255))
    if look_at is not None:
        lp = proj(look_at)
        if lp:
            x, y = lp
            r = 6
            draw.ellipse([x - r, y - r, x + r, y + r], outline=(235, 165, 20), width=2)
            draw.line([(x - 5, y - 5), (x + 5, y + 5)], fill=(235, 165, 20), width=2)
            draw.line([(x - 5, y + 5), (x + 5, y - 5)], fill=(235, 165, 20), width=2)


def render_ik_sheet(result, model, out_png: Path, show_skeleton=False, show_targets=False):
    V, N, Jp = result["V"], result["N"], result["J"]
    F = model["F"]
    title = result["name"]
    mins, maxs = V.min(axis=0), V.max(axis=0)
    center = 0.5 * (mins + maxs)
    span = float(np.linalg.norm(maxs - mins))
    dist = max(2.5, span * 1.72)

    skel = (Jp, model["parents"]) if show_skeleton else None
    cams = [
        (center + [0.0, 0.08, dist], f"{title} - Front (+Z)", None),
        (center + [dist * 0.62, 0.20, dist * 0.78], f"{title} - 3/4 Left" + (" + Rig" if show_skeleton else ""), skel),
        (center + [dist, 0.06, 0.0], f"{title} - Left Side (+X)", None),
        (center + [-dist * 0.65, 0.20, dist * 0.76], f"{title} - 3/4 Right", None),
    ]
    views = []
    for cpos, lbl, sk in cams:
        im = render_view(V, N, F, cpos, center, 420, 500, skeleton=sk, label=lbl)
        if show_targets:
            draw_3d_markers(im, cpos, center, result["reports"], result["look_at"])
        views.append(im)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    make_grid(views, 2).save(out_png)


# =============================================================================
# 5. CLI ENTRYPOINT
# =============================================================================

def main():
    ap = argparse.ArgumentParser(description="Inverse Kinematics (IK) poser for human_male_6ft.glb")
    ap.add_argument("--glb", type=Path, default=DEFAULT_GLB, help="Source GLB path")
    ap.add_argument("--ik", type=Path, help="Path to IK target JSON spec file")
    ap.add_argument("--ik-json", type=str, help="Inline IK JSON spec string")
    ap.add_argument("--render", type=Path, help="Render a 4-view PNG preview")
    ap.add_argument("--skeleton", action="store_true", help="Overlay skeleton on 3/4 view")
    ap.add_argument("--show-targets", action="store_true", help="Draw 3D IK target & pole markers")
    ap.add_argument("--out-glb", type=Path, help="Export posed GLB 2.0")
    ap.add_argument("--bake-mesh", action="store_true", help="Bake deformed mesh vertices into --out-glb")
    ap.add_argument("--out-pose-json", type=Path, help="Export solved FK pose JSON (compatible with pose-hooman)")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on any biomechanics warning")
    args = ap.parse_args()

    if not args.ik and not args.ik_json:
        ap.error("Provide --ik <spec.json> or --ik-json '<json>'")

    model = load_glb(str(args.glb))
    spec = json.loads(args.ik.read_text(encoding="utf-8")) if args.ik else json.loads(args.ik_json)

    result = solve_full_ik(model, spec)
    rot_map = result["rot_map"]
    root_offset = result["root_offset"]

    warnings = audit_biomechanics(rot_map)
    if warnings:
        print("BIOMECHANICS WARNINGS:")
        for w in warnings:
            print(f"  - {w}")
        if args.strict:
            sys.exit(2)
    else:
        print("Biomechanics audit: PASSED (0 warnings)")

    print(f"IK Pose '{result['name']}': {len(rot_map)} solved bones, root_offset={[round(x, 4) for x in root_offset]}")
    for rep in result["reports"]:
        status = "REACHED" if rep["error_mm"] < 2.0 else f"CLAMPED (req {rep['requested_dist_m']:.3f}m > reach {rep['max_reach_m']:.3f}m)"
        print(f"  {rep['limb']:<10s}: err={rep['error_mm']:5.2f} mm | hinge={rep['hinge_deg']:+6.1f} deg | {status}")

    mins, maxs = result["V"].min(axis=0), result["V"].max(axis=0)
    print(f"  Posed BBox: min=[{mins[0]:.3f}, {mins[1]:.3f}, {mins[2]:.3f}], max=[{maxs[0]:.3f}, {maxs[1]:.3f}, {maxs[2]:.3f}] m")

    if args.render:
        render_ik_sheet(result, model, args.render, args.skeleton, args.show_targets)
        print(f"Rendered 4-view IK preview: {args.render}")

    if args.out_pose_json:
        fk_spec = {
            "name": result["name"],
            "root_offset": [round(x, 5) for x in root_offset],
            "ground_feet": False,
            "rotations": {k: [round(a, 2) for a in v] for k, v in rot_map.items()},
        }
        args.out_pose_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_pose_json.write_text(json.dumps(fk_spec, indent=2) + "\n", encoding="utf-8")
        print(f"Exported solved FK pose JSON: {args.out_pose_json}")

    if args.out_glb:
        sz = export_posed_glb(args.glb, args.out_glb, rot_map, root_offset,
                              bake_mesh=args.bake_mesh, V_posed=result["V"], N_posed=result["N"])
        mode = "baked static mesh" if args.bake_mesh else "non-destructive rig pose"
        print(f"Exported posed GLB ({mode}): {args.out_glb} ({sz / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
