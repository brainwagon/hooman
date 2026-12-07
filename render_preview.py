#!/usr/bin/env python3
"""
GLB Loader, LBS Skeletal Poser, and Software Renderer for Visual Inspection.

Reads human_male_6ft.glb directly (validating binary parsing, accessors,
inverseBindMatrices, and Mixamo bone hierarchy) and renders shaded previews
of T-pose, anatomical close-ups, skeleton overlay, and dynamic poses.
"""

import json
import math
import struct
import numpy as np
from PIL import Image, ImageDraw


# =============================================================================
# 1. GLB 2.0 PARSER & LBS SKELETAL EVALUATOR
# =============================================================================

COMP_DTYPES = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}
TYPE_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, version, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67 and version == 2 and length == len(data)

    pos = 12
    json_len, json_type = struct.unpack_from("<II", data, pos)
    assert json_type == 0x4E4F534A
    gltf = json.loads(data[pos + 8 : pos + 8 + json_len].decode("utf-8"))
    pos += 8 + json_len

    bin_len, bin_type = struct.unpack_from("<II", data, pos)
    assert bin_type == 0x004E4942
    bin_data = data[pos + 8 : pos + 8 + bin_len]

    def read_accessor(idx):
        acc = gltf["accessors"][idx]
        bv = gltf["bufferViews"][acc["bufferView"]]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        dtype = COMP_DTYPES[acc["componentType"]]
        cnt = acc["count"]
        comps = TYPE_COUNTS[acc["type"]]
        arr = np.frombuffer(bin_data, dtype=dtype, count=cnt * comps, offset=offset)
        if comps > 1:
            arr = arr.reshape((cnt, comps))
        return arr.copy()

    prim = gltf["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    V = read_accessor(attrs["POSITION"]).astype(np.float64)
    N = read_accessor(attrs["NORMAL"]).astype(np.float64)
    J = read_accessor(attrs["JOINTS_0"]).astype(np.int32)
    W = read_accessor(attrs["WEIGHTS_0"]).astype(np.float64)
    F = read_accessor(prim["indices"]).astype(np.int32).reshape(-1, 3)

    skin = gltf["skins"][0]
    ibms_col = read_accessor(skin["inverseBindMatrices"]).astype(np.float64)
    # Convert column-major (16,) -> row-major (4,4)
    ibms = np.array([m.reshape(4, 4).T for m in ibms_col], dtype=np.float64)

    joint_nodes = skin["joints"]
    node_to_joint = {nid: ji for ji, nid in enumerate(joint_nodes)}
    nodes = gltf["nodes"]

    # Build parent index among joints
    parents = [-1] * len(joint_nodes)
    names = [nodes[nid]["name"] for nid in joint_nodes]
    translations = [np.array(nodes[nid].get("translation", [0, 0, 0]), dtype=np.float64) for nid in joint_nodes]
    for ji, nid in enumerate(joint_nodes):
        for ch in nodes[nid].get("children", []):
            if ch in node_to_joint:
                parents[node_to_joint[ch]] = ji

    return {
        "gltf": gltf,
        "V": V, "N": N, "J": J, "W": W, "F": F,
        "ibms": ibms, "names": names, "parents": parents,
        "translations": translations,
    }


def euler_xyz_mat(rx_deg, ry_deg, rz_deg):
    rx, ry, rz = map(math.radians, (rx_deg, ry_deg, rz_deg))
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def evaluate_pose(model, rot_map=None, root_offset=(0.0, 0.0, 0.0)):
    """
    Evaluate Linear Blend Skinning (LBS) using the GLB's own skeleton, IBMs,
    JOINTS_0, and WEIGHTS_0.
    rot_map: dict of bone_name -> (rx_deg, ry_deg, rz_deg)
    Returns posed (V_posed, N_posed, joint_world_positions).
    """
    rot_map = rot_map or {}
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
        if p < 0:
            world_M[ji] = M_local
        else:
            world_M[ji] = world_M[p] @ M_local

    skin_M = np.array([world_M[ji] @ model["ibms"][ji] for ji in range(n_j)], dtype=np.float64)
    joint_pos = np.array([world_M[ji][:3, 3] for ji in range(n_j)], dtype=np.float64)

    V = model["V"]
    J = model["J"]
    W = model["W"]
    n_v = len(V)
    Vh = np.concatenate([V, np.ones((n_v, 1))], axis=1)

    V_out = np.zeros((n_v, 3), dtype=np.float64)
    for k in range(4):
        wk = W[:, k : k + 1]
        jk = J[:, k]
        # Batched matrix-vector multiply: skin_M[jk] @ Vh
        trans = np.einsum("nij,nj->ni", skin_M[jk, :3, :], Vh)
        V_out += wk * trans

    # Recompute smooth vertex normals on posed mesh
    F = model["F"]
    fn = np.cross(V_out[F[:, 1]] - V_out[F[:, 0]], V_out[F[:, 2]] - V_out[F[:, 0]])
    N_out = np.zeros_like(V_out)
    np.add.at(N_out, F[:, 0], fn)
    np.add.at(N_out, F[:, 1], fn)
    np.add.at(N_out, F[:, 2], fn)
    N_out /= np.maximum(np.linalg.norm(N_out, axis=1, keepdims=True), 1e-12)

    return V_out, N_out, joint_pos


# =============================================================================
# 2. VECTORIZED SOFTWARE Z-BUFFER RENDERER (PHONG + SKELETON OVERLAY)
# =============================================================================

def render_view(V, N, F, cam_pos, target, width=420, height=560, fov_deg=35.0,
                bg=(242, 244, 248), base_color=(196, 168, 144),
                skeleton=None, label=None):
    """Render a smooth Phong-shaded image with optional skeleton overlay."""
    cam_pos = np.array(cam_pos, dtype=np.float64)
    target = np.array(target, dtype=np.float64)
    fwd = target - cam_pos
    fwd /= np.linalg.norm(fwd)
    up_w = np.array([0.0, 1.0, 0.0])
    if abs(np.dot(fwd, up_w)) > 0.99:
        up_w = np.array([0.0, 0.0, 1.0])
    right = np.cross(fwd, up_w)
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)

    # View space transform
    rel = V - cam_pos
    vx = rel @ right
    vy = rel @ up
    vz = rel @ fwd  # positive in front of camera

    f_scale = 0.5 * height / math.tan(math.radians(fov_deg * 0.5))
    sx = width * 0.5 + f_scale * (vx / np.maximum(vz, 1e-4))
    sy = height * 0.5 - f_scale * (vy / np.maximum(vz, 1e-4))

    # Vertex lighting (3-point studio lighting: key + fill + rim)
    l_key = np.array([0.55, 0.65, 0.52]); l_key /= np.linalg.norm(l_key)
    l_fill = np.array([-0.65, 0.25, 0.45]); l_fill /= np.linalg.norm(l_fill)
    l_rim = np.array([0.0, 0.45, -0.88]); l_rim /= np.linalg.norm(l_rim)

    view_dir = -rel / np.maximum(np.linalg.norm(rel, axis=1, keepdims=True), 1e-8)
    h_key = l_key + view_dir
    h_key /= np.maximum(np.linalg.norm(h_key, axis=1, keepdims=True), 1e-8)

    diff_key = np.maximum(0.0, N @ l_key)
    diff_fill = np.maximum(0.0, N @ l_fill)
    diff_rim = np.maximum(0.0, N @ l_rim)
    spec = np.maximum(0.0, np.sum(N * h_key, axis=1)) ** 24

    col_base = np.array(base_color, dtype=np.float64) / 255.0
    v_col = (
        col_base * (0.20 + 0.68 * diff_key[:, None] + 0.24 * diff_fill[:, None] + 0.16 * diff_rim[:, None])
        + np.array([0.16, 0.15, 0.14]) * spec[:, None]
    )
    v_col = np.clip(v_col * 255.0, 0, 255)

    img = np.full((height, width, 3), bg, dtype=np.uint8)
    zbuf = np.full((height, width), 1e9, dtype=np.float64)

    # Back-face culling & projection per triangle
    i0, i1, i2 = F[:, 0], F[:, 1], F[:, 2]
    x0, y0, z0 = sx[i0], sy[i0], vz[i0]
    x1, y1, z1 = sx[i1], sy[i1], vz[i1]
    x2, y2, z2 = sx[i2], sy[i2], vz[i2]

    # Screen-space signed area (note y is flipped down, so front-facing has area < 0)
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    vis = np.where((area < -1e-4) & (z0 > 0.05) & (z1 > 0.05) & (z2 > 0.05))[0]

    for ti in vis:
        a, b, c = i0[ti], i1[ti], i2[ti]
        ax, ay, az = x0[ti], y0[ti], z0[ti]
        bx, by, bz = x1[ti], y1[ti], z1[ti]
        cx, cy, cz = x2[ti], y2[ti], z2[ti]

        min_x = max(0, int(math.floor(min(ax, bx, cx))))
        max_x = min(width - 1, int(math.ceil(max(ax, bx, cx))))
        min_y = max(0, int(math.floor(min(ay, by, cy))))
        max_y = min(height - 1, int(math.ceil(max(ay, by, cy))))
        if min_x > max_x or min_y > max_y:
            continue

        px = np.arange(min_x, max_x + 1, dtype=np.float64)[None, :] + 0.5
        py = np.arange(min_y, max_y + 1, dtype=np.float64)[:, None] + 0.5

        inv_area = 1.0 / area[ti]
        w0 = ((bx - px) * (cy - py) - (cx - px) * (by - py)) * inv_area
        w1 = ((cx - px) * (ay - py) - (ax - px) * (cy - py)) * inv_area
        w2 = 1.0 - w0 - w1

        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(inside):
            continue

        z_interp = w0 * az + w1 * bz + w2 * cz
        sub_z = zbuf[min_y : max_y + 1, min_x : max_x + 1]
        mask = inside & (z_interp < sub_z)
        if not np.any(mask):
            continue

        sub_z[mask] = z_interp[mask]
        c_interp = (
            w0[mask, None] * v_col[a]
            + w1[mask, None] * v_col[b]
            + w2[mask, None] * v_col[c]
        ).astype(np.uint8)
        sub_img = img[min_y : max_y + 1, min_x : max_x + 1]
        sub_img[mask] = c_interp

    pil_img = Image.fromarray(img)
    draw = ImageDraw.Draw(pil_img)

    # Optional skeleton overlay
    if skeleton is not None:
        jpos, parents = skeleton
        jrel = jpos - cam_pos
        jvx = jrel @ right
        jvy = jrel @ up
        jvz = jrel @ fwd
        jsx = width * 0.5 + f_scale * (jvx / np.maximum(jvz, 1e-4))
        jsy = height * 0.5 - f_scale * (jvy / np.maximum(jvz, 1e-4))
        for ji, p in enumerate(parents):
            if p >= 0:
                draw.line([(jsx[p], jsy[p]), (jsx[ji], jsy[ji])], fill=(30, 110, 230), width=2)
        for ji in range(len(jpos)):
            r = 3 if ji < 20 else 2
            draw.ellipse([jsx[ji] - r, jsy[ji] - r, jsx[ji] + r, jsy[ji] + r],
                         fill=(235, 55, 45), outline=(255, 255, 255))

    if label:
        draw.rectangle([8, 8, 8 + len(label) * 7 + 12, 28], fill=(30, 34, 42))
        draw.text((14, 12), label, fill=(255, 255, 255))

    return pil_img


def make_grid(images, cols):
    w, h = images[0].size
    rows = math.ceil(len(images) / cols)
    canvas = Image.new("RGB", (w * cols, h * rows), (230, 233, 238))
    for i, im in enumerate(images):
        r, c = divmod(i, cols)
        canvas.paste(im, (c * w, r * h))
    return canvas


def main():
    model = load_glb("/Users/markv/hooman/human_male_6ft.glb")
    V0, N0, J0 = evaluate_pose(model)
    F = model["F"]

    # 1. T-Pose 4-view sheet
    print("Rendering T-pose views...")
    t_imgs = [
        render_view(V0, N0, F, [0.0, 0.95, 3.4], [0.0, 0.92, 0.0], 420, 520, label="T-Pose Front (+Z)"),
        render_view(V0, N0, F, [3.2, 0.95, 0.0], [0.0, 0.92, 0.0], 420, 520, label="T-Pose Left Side (+X)"),
        render_view(V0, N0, F, [0.0, 0.95, -3.4], [0.0, 0.92, 0.0], 420, 520, label="T-Pose Back (-Z)"),
        render_view(V0, N0, F, [2.2, 1.15, 2.5], [0.0, 0.92, 0.0], 420, 520,
                    skeleton=(J0, model["parents"]), label="T-Pose 3/4 + Mixamo Rig (65 bones)"),
    ]
    make_grid(t_imgs, 2).save("/Users/markv/hooman/preview_tpose.png")

    # 2. Anatomical Detail Close-Ups
    print("Rendering detail close-ups...")
    d_imgs = [
        render_view(V0, N0, F, [0.0, 1.69, 0.58], [0.0, 1.69, 0.0], 400, 400, label="Head Front"),
        render_view(V0, N0, F, [0.42, 1.70, 0.42], [0.0, 1.69, 0.0], 400, 400, label="Head 3/4"),
        render_view(V0, N0, F, [0.58, 1.69, 0.0], [0.0, 1.69, 0.0], 400, 400, label="Head Profile"),
        render_view(V0, N0, F, [0.83, 1.88, 0.02], [0.83, 1.48, 0.00], 400, 400, label="Left Hand Dorsal (Top)"),
        render_view(V0, N0, F, [0.32, 1.44, 0.72], [0.16, 1.38, 0.0], 400, 400, label="Torso / Shoulder / Chest"),
        render_view(V0, N0, F, [0.35, 0.28, 0.55], [0.06, 0.14, 0.05], 400, 400, label="Ankles & Feet 3/4"),
    ]
    make_grid(d_imgs, 3).save("/Users/markv/hooman/preview_details.png")

    # 3. Dynamic Pose Tests (verifying skeletal skinning & biomechanical elbow/knee bends!)
    print("Rendering dynamic pose tests...")
    poses = [
        (
            "Pose 1: Relaxed A-Pose",
            {
                "mixamorig:LeftShoulder": (0, 0, -5),
                "mixamorig:RightShoulder": (0, 0, 5),
                "mixamorig:LeftArm": (0, 0, -58),
                "mixamorig:RightArm": (0, 0, 58),
                # Anatomical elbow flexion: LeftForeArm -Y bends forward, RightForeArm +Y bends forward!
                "mixamorig:LeftForeArm": (0, -16, 0),
                "mixamorig:RightForeArm": (0, 16, 0),
                "mixamorig:LeftHandIndex1": (0, 0, -25),
                "mixamorig:LeftHandIndex2": (0, 0, -35),
                "mixamorig:LeftHandMiddle1": (0, 0, -28),
                "mixamorig:LeftHandMiddle2": (0, 0, -38),
                "mixamorig:LeftHandRing1": (0, 0, -32),
                "mixamorig:LeftHandRing2": (0, 0, -40),
                "mixamorig:LeftHandPinky1": (0, 0, -35),
                "mixamorig:LeftHandPinky2": (0, 0, -40),
            },
            (0.0, 0.0, 0.0),
            [1.2, 1.05, 2.9], [0.0, 0.92, 0.0],
        ),
        (
            "Pose 2: Waving Hello",
            {
                "mixamorig:Spine": (0, 0, 5),
                "mixamorig:Spine1": (0, 0, 4),
                "mixamorig:Head": (-5, -8, -6),
                "mixamorig:LeftShoulder": (0, 0, 14),
                # Externally rotate shoulder (-85° X -> palm faces +Z forward) then flex elbow (-82° Y)!
                "mixamorig:LeftArm": (-85, 0, 26),
                "mixamorig:LeftForeArm": (0, -82, 0),
                "mixamorig:RightArm": (0, 0, 66),
                "mixamorig:RightForeArm": (0, 18, 0),
                "mixamorig:LeftUpLeg": (0, 0, 4),
                "mixamorig:RightUpLeg": (0, 0, -4),
            },
            (0.0, 0.0, 0.0),
            [0.8, 1.10, 3.1], [0.0, 0.98, 0.0],
        ),
        (
            "Pose 3: Running Stride",
            {
                "mixamorig:Hips": (12, 0, 0),
                "mixamorig:Spine": (6, 8, 0),
                "mixamorig:Spine1": (4, 8, 0),
                "mixamorig:Head": (-14, -10, 0),
                # Left arm swings BACK (+Y), elbow bends FORWARD (-Y)!
                "mixamorig:LeftArm": (0, 32, -66),
                "mixamorig:LeftForeArm": (0, -82, 0),
                # Right arm swings FORWARD (+Y on -X), elbow bends FORWARD (+Y)!
                "mixamorig:RightArm": (0, 38, 66),
                "mixamorig:RightForeArm": (0, 82, 0),
                "mixamorig:LeftUpLeg": (-48, 0, 0),
                "mixamorig:LeftLeg": (62, 0, 0),
                "mixamorig:LeftFoot": (-15, 0, 0),
                "mixamorig:RightUpLeg": (32, 0, 0),
                "mixamorig:RightLeg": (48, 0, 0),
                "mixamorig:RightFoot": (18, 0, 0),
            },
            (0.0, -0.05, 0.0),
            [2.4, 1.05, 1.9], [0.0, 0.92, 0.0],
        ),
        (
            "Pose 4: Athletic Squat",
            {
                "mixamorig:Spine": (18, 0, 0),
                "mixamorig:Spine1": (12, 0, 0),
                "mixamorig:Head": (-20, 0, 0),
                "mixamorig:LeftArm": (0, -68, -16),
                "mixamorig:LeftForeArm": (0, -24, 0),
                "mixamorig:RightArm": (0, 68, 16),
                "mixamorig:RightForeArm": (0, 24, 0),
                "mixamorig:LeftUpLeg": (-75, 0, 8),
                "mixamorig:LeftLeg": (98, 0, 0),
                "mixamorig:LeftFoot": (-23, 0, 0),
                "mixamorig:RightUpLeg": (-75, 0, -8),
                "mixamorig:RightLeg": (98, 0, 0),
                "mixamorig:RightFoot": (-23, 0, 0),
            },
            (0.0, -0.24, 0.0),
            [2.3, 0.95, 2.0], [0.0, 0.72, 0.0],
        ),
    ]

    p_imgs = []
    for title, rmap, roff, cpos, ctgt in poses:
        Vp, Np, _ = evaluate_pose(model, rmap, roff)
        p_imgs.append(render_view(Vp, Np, F, cpos, ctgt, 420, 500, label=title))
    make_grid(p_imgs, 2).save("/Users/markv/hooman/preview_poses.png")
    print("Saved preview_tpose.png, preview_details.png, preview_poses.png!")


if __name__ == "__main__":
    main()
