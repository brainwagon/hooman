#!/usr/bin/env python3
"""
Procedural 6'0" (1.8288 m) Male Human 3D Model Generator (GLB 2.0 + Mixamo Rig).

Generates a single continuous, watertight, manifold, all-quad anatomical human
mesh (subdivided via Catmull-Clark with high-resolution facial, ear, and neck
anatomical sculpting), rigged with a 65-bone Mixamo-compatible internal skeleton
and smooth region-aware Laplacian-diffused blend weights, exported as a
spec-compliant glTF 2.0 binary (.glb) file.

Zero external assets required — pure Python + NumPy + SciPy.
"""

import json
import math
import struct
from collections import defaultdict
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve


# =============================================================================
# 1. QUAD MESH BUILDER & CATMULL-CLARK SUBDIVISION
# =============================================================================

class QuadMesh:
    """Manages an all-quad mesh with per-vertex anatomical region metadata."""

    def __init__(self):
        self.verts = []     # list of [x, y, z]
        self.regions = []   # list of region string per vertex (for skinning)
        self.quads = []     # list of [v0, v1, v2, v3]

    def add_vert(self, pos, region="torso"):
        idx = len(self.verts)
        self.verts.append([float(pos[0]), float(pos[1]), float(pos[2])])
        self.regions.append(region)
        return idx

    def add_quad(self, a, b, c, d):
        self.quads.append([int(a), int(b), int(c), int(d)])

    def add_ring(self, pts, region="torso"):
        return [self.add_vert(p, region) for p in pts]

    def stitch_rings(self, r0, r1, skip_ranges=None):
        """
        Stitch two equal-length closed rings r0 -> r1 with quads
        (r0[i], r0[i+1], r1[i+1], r1[i]).
        skip_ranges: optional set of segment indices i to omit (for branch openings).
        """
        n = len(r0)
        assert len(r1) == n, f"Ring length mismatch: {len(r0)} vs {len(r1)}"
        skip = skip_ranges or set()
        for i in range(n):
            if i in skip:
                continue
            j = (i + 1) % n
            self.add_quad(r0[i], r0[j], r1[j], r1[i])

    def compact(self):
        """Remove unreferenced vertices (e.g., interior verts of omitted branch patches)."""
        used = sorted({v for q in self.quads for v in q})
        remap = {old: new for new, old in enumerate(used)}
        self.verts = [self.verts[i] for i in used]
        self.regions = [self.regions[i] for i in used]
        self.quads = [[remap[v] for v in q] for q in self.quads]

    def verify_manifold(self, label="mesh"):
        """Check watertightness, manifoldness, winding consistency, and volume."""
        edge_count = defaultdict(int)
        directed_edges = defaultdict(int)
        for q in self.quads:
            for k in range(4):
                u, v = q[k], q[(k + 1) % 4]
                assert u != v, f"{label}: degenerate edge ({u},{v}) in quad {q}"
                key = (min(u, v), max(u, v))
                edge_count[key] += 1
                directed_edges[(u, v)] += 1

        boundary_edges = [e for e, c in edge_count.items() if c == 1]
        non_manifold = [e for e, c in edge_count.items() if c > 2]
        winding_errors = []
        for (u, v), c in directed_edges.items():
            if c != 1 or directed_edges.get((v, u), 0) != 1:
                winding_errors.append((u, v, c, directed_edges.get((v, u), 0)))

        V = np.array(self.verts, dtype=np.float64)
        vol = 0.0
        for a, b, c, d in self.quads:
            vol += np.dot(V[a], np.cross(V[b], V[c])) / 6.0
            vol += np.dot(V[a], np.cross(V[c], V[d])) / 6.0

        adj = defaultdict(set)
        for q in self.quads:
            for k in range(4):
                u, v = q[k], q[(k + 1) % 4]
                adj[u].add(v)
                adj[v].add(u)
        used_verts = set(adj.keys())
        visited = set()
        comps = 0
        for v in used_verts:
            if v not in visited:
                comps += 1
                stack = [v]
                visited.add(v)
                while stack:
                    cur = stack.pop()
                    for nxt in adj[cur]:
                        if nxt not in visited:
                            visited.add(nxt)
                            stack.append(nxt)

        euler = len(used_verts) - len(edge_count) + len(self.quads)
        info = {
            "verts": len(self.verts),
            "used_verts": len(used_verts),
            "quads": len(self.quads),
            "edges": len(edge_count),
            "boundary_edges": len(boundary_edges),
            "non_manifold_edges": len(non_manifold),
            "winding_errors": len(winding_errors),
            "components": comps,
            "euler": euler,
            "volume_m3": vol,
        }
        if boundary_edges or non_manifold or winding_errors or comps != 1 or vol <= 0:
            raise RuntimeError(
                f"Mesh integrity failed for {label}: {info}\n"
                f"  sample boundary: {boundary_edges[:5]}\n"
                f"  sample non_manifold: {non_manifold[:5]}\n"
                f"  sample winding: {winding_errors[:5]}"
            )
        return info


def catmull_clark_subdivide(mesh: QuadMesh) -> QuadMesh:
    """
    Perform one level of Catmull-Clark subdivision on a closed manifold QuadMesh.
    Propagates anatomical region tags cleanly to new vertices.
    """
    V = np.array(mesh.verts, dtype=np.float64)
    n_v = len(V)
    n_f = len(mesh.quads)

    face_pts = np.zeros((n_f, 3), dtype=np.float64)
    face_regions = []
    for fi, q in enumerate(mesh.quads):
        face_pts[fi] = V[q].mean(axis=0)
        regs = [mesh.regions[v] for v in q]
        face_regions.append(max(set(regs), key=regs.count))

    edge_faces = defaultdict(list)
    vert_faces = [[] for _ in range(n_v)]
    vert_edges = [set() for _ in range(n_v)]

    for fi, q in enumerate(mesh.quads):
        for k in range(4):
            u, v = q[k], q[(k + 1) % 4]
            e = (min(u, v), max(u, v))
            edge_faces[e].append(fi)
            vert_faces[u].append(fi)
            vert_edges[u].add(e)

    edge_list = list(edge_faces.keys())
    edge_to_idx = {e: i for i, e in enumerate(edge_list)}
    n_e = len(edge_list)
    edge_pts = np.zeros((n_e, 3), dtype=np.float64)
    edge_mids = np.zeros((n_e, 3), dtype=np.float64)
    edge_regions = []

    for ei, (u, v) in enumerate(edge_list):
        mid = 0.5 * (V[u] + V[v])
        edge_mids[ei] = mid
        adj_f = edge_faces[(u, v)]
        if len(adj_f) == 2:
            edge_pts[ei] = 0.25 * (V[u] + V[v] + face_pts[adj_f[0]] + face_pts[adj_f[1]])
        else:
            edge_pts[ei] = mid
        ru, rv = mesh.regions[u], mesh.regions[v]
        if ru == rv:
            edge_regions.append(ru)
        elif ru == "torso":
            edge_regions.append(rv)
        else:
            edge_regions.append(ru)

    new_V = np.zeros((n_v, 3), dtype=np.float64)
    for vi in range(n_v):
        fs = vert_faces[vi]
        es = list(vert_edges[vi])
        n = len(fs)
        if n == 0:
            new_V[vi] = V[vi]
            continue
        F_avg = face_pts[fs].mean(axis=0)
        R_avg = np.mean([edge_mids[edge_to_idx[e]] for e in es], axis=0)
        new_V[vi] = (F_avg + 2.0 * R_avg + (n - 3.0) * V[vi]) / n

    out = QuadMesh()
    for vi in range(n_v):
        out.add_vert(new_V[vi], mesh.regions[vi])
    face_offset = n_v
    for fi in range(n_f):
        out.add_vert(face_pts[fi], face_regions[fi])
    edge_offset = n_v + n_f
    for ei in range(n_e):
        out.add_vert(edge_pts[ei], edge_regions[ei])

    for fi, q in enumerate(mesh.quads):
        f_idx = face_offset + fi
        e_idx = [
            edge_offset + edge_to_idx[(min(q[k], q[(k + 1) % 4]), max(q[k], q[(k + 1) % 4]))]
            for k in range(4)
        ]
        for k in range(4):
            out.add_quad(q[k], e_idx[k], f_idx, e_idx[(k - 1) % 4])

    return out


# =============================================================================
# 2. ANATOMICAL PROPORTIONS & CROSS-SECTION SHAPING (6'0" = 1.8288 m MALE)
# =============================================================================

HEIGHT = 1.8288  # Exactly 6 feet 0 inches in meters
N_TORSO = 32     # 32 radial segments around torso/neck/head (-> 64 after subdiv!)
N_LEG = 20       # 20 radial segments around each leg/foot (-> 40 after subdiv!)


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-12), 0.0, 1.0)
    return float(t * t * (3.0 - 2.0 * t))


def gauss(x, mu, sigma):
    return math.exp(-0.5 * ((x - mu) / sigma) ** 2)


def angle_diff(a, b):
    """Shortest signed angular difference in [-pi, pi]."""
    return (a - b + math.pi) % (2.0 * math.pi) - math.pi


def eval_torso_slice(y, n=N_TORSO):
    """
    Generate a 32-vertex horizontal anatomical cross-section of the male
    pelvis, torso, shoulders, neck, or head at height y.
    Angle theta = 0 is +Z (front), pi/2 is +X (left), pi is -Z (back).
    On the head, theta is smoothly clustered toward the front face (+Z) so
    eyes, nose, lips, and brow receive ~1.5x denser horizontal resolution!
    """
    profile = [
        # (y,     rx,     rz_front, rz_back, z_off)  -- ASCENDING Y!
        (0.865, 0.175, 0.104, 0.128, -0.008),  # lower pelvis / gluteal fold
        (0.915, 0.180, 0.110, 0.138, -0.010),  # widest glutes / hip trochanter
        (0.975, 0.173, 0.114, 0.124, -0.004),  # upper glutes / hip
        (1.035, 0.160, 0.113, 0.108,  0.004),  # iliac crest
        (1.105, 0.148, 0.109, 0.100,  0.009),  # waist / navel
        (1.185, 0.162, 0.117, 0.108,  0.006),  # lower ribs / obliques
        (1.265, 0.180, 0.128, 0.120,  0.000),  # lower chest / lats
        (1.345, 0.194, 0.138, 0.128, -0.004),  # full chest / pectorals
        (1.405, 0.204, 0.130, 0.126, -0.008),  # axilla / upper chest
        (1.455, 0.208, 0.114, 0.118, -0.012),  # shoulder mid / clavicle
        (1.500, 0.198, 0.094, 0.098, -0.014),  # upper shoulder / deltoid top
        (1.535, 0.140, 0.072, 0.076, -0.011),  # trapezius slope
        (1.560, 0.068, 0.061, 0.066, -0.007),  # base of neck
        (1.584, 0.059, 0.058, 0.062, -0.003),  # mid neck
        (1.605, 0.058, 0.058, 0.062,  0.000),  # upper neck (under jaw shelf)
        # Crisp jaw / chin emergence -> face -> cranium
        (1.616, 0.063, 0.091, 0.064,  0.006),  # chin / lower mandible
        (1.636, 0.070, 0.096, 0.071,  0.006),  # lower jaw / mentolabial
        (1.656, 0.074, 0.099, 0.080,  0.004),  # mouth / lips
        (1.676, 0.076, 0.100, 0.090,  0.002),  # philtrum / subnasale / jaw angle
        (1.696, 0.078, 0.101, 0.098,  0.000),  # nose tip / cheekbones
        (1.720, 0.080, 0.099, 0.104, -0.001),  # eyes / temples / occiput
        (1.746, 0.081, 0.100, 0.105, -0.002),  # brow ridge / parietal
        (1.774, 0.079, 0.097, 0.102, -0.003),  # vertical forehead
        (1.798, 0.071, 0.087, 0.093, -0.004),  # upper forehead
        (1.815, 0.054, 0.066, 0.071, -0.005),  # upper cranium
        (1.825, 0.032, 0.038, 0.042, -0.005),  # near crown
    ]
    ys = [p[0] for p in profile]
    rx = float(np.interp(y, ys, [p[1] for p in profile]))
    rzf = float(np.interp(y, ys, [p[2] for p in profile]))
    rzb = float(np.interp(y, ys, [p[3] for p in profile]))
    z_off = float(np.interp(y, ys, [p[4] for p in profile]))

    # Smoothly warp theta toward front face (+Z) above neck (y > 1.56) for extra facial resolution
    face_warp = 0.28 * smoothstep(1.565, 1.625, y) * (1.0 - smoothstep(1.795, 1.825, y))

    pts = []
    for i in range(n):
        th_u = 2.0 * math.pi * i / n
        th = th_u - face_warp * math.sin(th_u)
        st = math.sin(th)
        ct = math.cos(th)
        rz = rzf if ct >= 0.0 else rzb

        sq = 0.0
        if 1.18 <= y <= 1.48:
            sq = 0.16 * gauss(y, 1.35, 0.12)
        elif 0.86 <= y <= 1.06:
            sq = 0.09 * gauss(y, 0.94, 0.08)

        x = rx * st * (1.0 + sq * (ct * ct))
        z = z_off + rz * ct * (1.0 + sq * (st * st))
        y_local = y

        # --- Anatomical Torso Sculpting ---
        if y < 1.555:
            pec_y = gauss(y, 1.355, 0.048)
            pec_side = gauss(abs(angle_diff(th, 0.0)), 0.46, 0.28)
            z += 0.018 * pec_y * pec_side

            stern_y = gauss(y, 1.355, 0.065)
            stern_th = gauss(angle_diff(th, 0.0), 0.0, 0.15)
            z -= 0.010 * stern_y * stern_th

            clav_y = gauss(y, 1.475, 0.016)
            clav_th = gauss(abs(angle_diff(th, 0.0)), 0.55, 0.35)
            z += 0.007 * clav_y * clav_th

            abs_y = gauss(y, 1.16, 0.075)
            abs_side = gauss(abs(angle_diff(th, 0.0)), 0.32, 0.22)
            abs_mid = gauss(angle_diff(th, 0.0), 0.0, 0.10)
            z += 0.007 * abs_y * abs_side - 0.005 * abs_y * abs_mid

            spine_y = smoothstep(0.87, 0.95, y) * (1.0 - smoothstep(1.46, 1.54, y))
            spine_th = gauss(angle_diff(th, math.pi), 0.0, 0.16)
            z += 0.016 * spine_y * spine_th

            scap_y = gauss(y, 1.375, 0.065)
            scap_th = gauss(abs(angle_diff(th, math.pi)), 0.58, 0.30)
            z -= 0.013 * scap_y * scap_th

            glut_y = gauss(y, 0.920, 0.050)
            glut_cheek = gauss(abs(angle_diff(th, math.pi)), 0.46, 0.28)
            glut_cleft = gauss(angle_diff(th, math.pi), 0.0, 0.14)
            z -= 0.022 * glut_y * glut_cheek
            z += 0.022 * glut_y * glut_cleft

            trap_y = gauss(y, 1.522, 0.042)
            y_local += 0.008 * trap_y * (0.3 - 0.5 * ct)

            # Gentle anatomical groin/pubic arch at bottom pelvis ring
            if y < 0.890:
                pelv_t = 1.0 - smoothstep(0.865, 0.890, y)
                a_f = abs(angle_diff(th, 0.0))
                a_b = abs(angle_diff(th, math.pi))
                pubic_dip = gauss(a_f, 0.0, 0.28) * 0.020 + gauss(a_b, 0.0, 0.28) * 0.014
                y_local -= pelv_t * pubic_dip
                if i in (1, 15, 17, 31):
                    x *= (1.0 - 0.22 * pelv_t)

        # --- Macro Head & Face Sculpting (base cage; fine detail added post-subdiv!) ---
        if y >= 1.608:
            a_front = abs(angle_diff(th, 0.0))

            # Macro chin & mandible taper
            chin_y = gauss(y, 1.622, 0.014)
            chin_th = gauss(a_front, 0.0, 0.26)
            z += 0.010 * chin_y * chin_th
            y_local -= 0.008 * chin_y * chin_th

            jaw_y = gauss(y, 1.635, 0.028)
            jaw_front = smoothstep(1.25, 0.22, a_front)
            x *= (1.0 - 0.15 * jaw_y * jaw_front)

            # Macro nose projection (base support for high-res nostrils/bridge)
            nose_tip = gauss(y, 1.692, 0.012) * gauss(a_front, 0.0, 0.14)
            nose_bridge = gauss(y, 1.716, 0.016) * gauss(a_front, 0.0, 0.10)
            z += 0.016 * nose_tip + 0.008 * nose_bridge

            # Macro eye socket concavity
            orbit_y = gauss(y, 1.724, 0.012)
            orbit_th = gauss(a_front, 0.36, 0.16)
            z -= 0.009 * orbit_y * orbit_th

            # Macro brow ridge
            brow_y = gauss(y, 1.746, 0.012)
            brow_th = gauss(a_front, 0.24, 0.36)
            z += 0.007 * brow_y * brow_th

            # Macro cheekbones
            cheek_y = gauss(y, 1.702, 0.018)
            cheek_th = gauss(a_front, 0.68, 0.22)
            x += math.copysign(0.005 * cheek_y * cheek_th, st) if abs(st) > 1e-4 else 0.0
            z += 0.005 * cheek_y * cheek_th

            # Back-of-head nuchal hollow under occiput
            nuch_y = gauss(y, 1.632, 0.024)
            nuch_th = gauss(abs(angle_diff(th, math.pi)), 0.0, 0.55)
            z += 0.015 * nuch_y * nuch_th

        pts.append([x, y_local, z])

    return pts


def sculpt_head_highres_details(mesh: QuadMesh):
    """
    Post-subdivision high-resolution anatomical sculpting pass on the head,
    ears, and neck (~2,500+ subdivided vertices at ~4.5-5.5 mm spacing across
    the face). Adds crisp, realistic sculptural features without Catmull-Clark
    blurring:
      - Recessed eye sockets, spherical eyeball domes, upper/lower eyelids & crease
      - Masculine arched brow ridge & glabella
      - Defined nasal bridge, tip, flared alae (wings), and subtle nostril hollows
      - Philtrum, upper lip Cupid's bow, lip parting line, lower lip, mentolabial fold
      - Squared masculine chin, defined mandibular jaw angle & cheekbones
      - Concave ear concha bowl & outer helix rim
      - Neck sternocleidomastoid V-muscles, Adam's apple & jugular notch
    """
    V = np.array(mesh.verts, dtype=np.float64)

    for vi in range(len(V)):
        reg = mesh.regions[vi]
        if reg not in ("head", "neck", "torso"):
            continue
        x, y, z = V[vi]
        if y < 1.475:
            continue
        ax = abs(x)
        sx = 1.0 if x >= 0.0 else -1.0

        dx, dy, dz = 0.0, 0.0, 0.0

        # ---------------------------------------------------------------------
        # A. NECK & COLLARBONE DETAIL (y in 1.48 .. 1.62)
        # ---------------------------------------------------------------------
        if 1.480 <= y <= 1.625 and z > -0.025:
            # Sternocleidomastoid (SCM) diagonal V-muscles from mastoid to sternum
            t_neck = np.clip((y - 1.495) / (1.615 - 1.495), 0.0, 1.0)
            scm_x = 0.015 + 0.044 * t_neck
            scm_z = 0.062 - 0.072 * t_neck
            d_scm = math.hypot(ax - scm_x, (z - scm_z) * 0.7)
            scm_env = math.sin(math.pi * t_neck)
            scm_bump = 0.0042 * scm_env * gauss(d_scm, 0.0, 0.011)
            dx += sx * scm_bump * 0.55
            dz += scm_bump * 0.85

            # Subtle laryngeal prominence (Adam's apple)
            if z > 0.035:
                adam = gauss(ax, 0.0, 0.011) * gauss(y, 1.568, 0.010)
                dz += 0.0038 * adam

                # Suprasternal (jugular) notch hollow between clavicles
                notch = gauss(ax, 0.0, 0.016) * gauss(y, 1.496, 0.012)
                dz -= 0.0050 * notch

        # ---------------------------------------------------------------------
        # B. HIGH-RES FACE SCULPTING (front hemisphere, y in 1.605 .. 1.790)
        # ---------------------------------------------------------------------
        if y >= 1.605 and z > 0.015:
            front_mask = smoothstep(0.015, 0.048, z)

            # 1. Supraorbital brow ridge (arched masculine brow + glabella dip)
            brow_arch_y = 1.744 + 0.005 * math.sin(min(ax / 0.048, 1.0) * math.pi)
            brow_env = gauss(y, brow_arch_y, 0.0085) * smoothstep(0.068, 0.042, ax)
            glab_dip = 1.0 - 0.35 * gauss(ax, 0.0, 0.008)
            dz += 0.0045 * brow_env * glab_dip * front_mask

            # 2. Eye sockets, eyeballs, upper & lower eyelids (IPD = 64 mm -> x = +-0.032)
            ex = ax - 0.032
            ey = y - 1.724
            # Recessed orbital cavity
            r_orb = math.hypot(ex / 0.021, ey / 0.0135)
            orb_recess = math.exp(-0.5 * r_orb * r_orb)
            dz -= 0.0055 * orb_recess * front_mask

            # Convex eyeball mound inside socket
            r_ball = math.hypot(ex / 0.0125, (ey + 0.0005) / 0.0095)
            ball_dome = math.exp(-0.5 * r_ball * r_ball)
            dz += 0.0058 * ball_dome * front_mask

            # Upper eyelid fold (arched curve above eye slit) & lid crease
            eye_u = ex / 0.0155
            if abs(eye_u) < 1.35:
                lid_curve = 0.0030 * math.cos(min(abs(eye_u), 1.0) * math.pi * 0.5)
                y_slit = 1.7230 + lid_curve * 0.35
                y_up_lid = 1.7268 + lid_curve
                y_up_crease = 1.7322 + lid_curve
                y_lo_lid = 1.7182 - lid_curve * 0.35
                h_env = gauss(eye_u, 0.0, 0.68)
                dz -= 0.0026 * h_env * gauss(y, y_slit, 0.0022) * front_mask
                dz += 0.0034 * h_env * gauss(y, y_up_lid, 0.0028) * front_mask
                dz -= 0.0020 * h_env * gauss(y, y_up_crease, 0.0024) * front_mask
                dz += 0.0018 * h_env * gauss(y, y_lo_lid, 0.0028) * front_mask

            # 3. Detailed Nose (nasion, bridge, rounded lobule tip, flared wings, nostril hollows)
            dz -= 0.0028 * gauss(ax, 0.0, 0.010) * gauss(y, 1.728, 0.007) * front_mask

            bridge_y = smoothstep(1.686, 1.696, y) * (1.0 - smoothstep(1.720, 1.732, y))
            bridge_t = np.clip((1.728 - y) / (1.728 - 1.690), 0.0, 1.0)
            dz += (0.0040 + 0.0062 * bridge_t) * bridge_y * gauss(ax, 0.0, 0.0085) * front_mask

            # Rounded masculine nasal tip lobule
            tip = gauss(ax, 0.0, 0.0105) * gauss(y, 1.690, 0.0082)
            dz += 0.0052 * tip * front_mask
            dy -= 0.0014 * tip * front_mask

            # Flared alae (nostril wings) & alar crease
            ala = gauss(ax, 0.0145, 0.0055) * gauss(y, 1.6845, 0.0055)
            dz += 0.0050 * ala * front_mask
            dx += sx * 0.0028 * ala * front_mask

            alar_crease = gauss(ax, 0.0195, 0.0038) * gauss(y, 1.687, 0.0065)
            dz -= 0.0020 * alar_crease * front_mask

            # Subtle nostril hollows under the wings
            nostril = gauss(ax, 0.0085, 0.0038) * gauss(y, 1.6785, 0.0035)
            dz -= 0.0045 * nostril * front_mask
            dy += 0.0018 * nostril * front_mask

            # Subnasale step right beneath nose
            subn = gauss(ax, 0.0, 0.014) * gauss(y, 1.6765, 0.0042)
            dz -= 0.0035 * subn * front_mask

            # 4. Philtrum, Sculpted Lips (Cupid's bow), Mouth Corners & Mentolabial Fold
            # Philtrum dimple + philtral ridges
            phil_y = gauss(y, 1.6695, 0.0050)
            dz -= 0.0022 * phil_y * gauss(ax, 0.0, 0.0045) * front_mask
            dz += 0.0011 * phil_y * gauss(ax, 0.0068, 0.0035) * front_mask

            # Mouth width ~52 mm (ax <= 0.026)
            mouth_env = smoothstep(0.032, 0.018, ax)
            # Cupid's bow: slight central dip at x=0, twin peaks at ax=0.0065
            cupid = 0.0016 * gauss(ax, 0.0065, 0.0055) - 0.0010 * gauss(ax, 0.0, 0.0040)
            y_lip_hi = 1.6625 + cupid
            y_lip_seam = 1.6575 - 0.0010 * (ax / 0.026) ** 2
            y_lip_lo = 1.6515 + 0.0012 * (ax / 0.026) ** 2

            dz += 0.0055 * mouth_env * gauss(y, y_lip_hi, 0.0035) * front_mask
            dz -= 0.0040 * mouth_env * gauss(y, y_lip_seam, 0.0022) * front_mask
            dz += 0.0060 * smoothstep(0.028, 0.014, ax) * gauss(y, y_lip_lo, 0.0040) * front_mask

            # Mouth corners (subtle modiolus recess)
            corner = gauss(ax, 0.0265, 0.0050) * gauss(y, 1.6565, 0.0050)
            dz -= 0.0028 * corner * front_mask

            # Mentolabial furrow (trough between lower lip and chin)
            mento = gauss(ax, 0.0, 0.020) * gauss(y, 1.6405, 0.0055)
            dz -= 0.0042 * mento * front_mask

            # 5. Masculine Chin, Cheekbones & Buccal Plane
            # Slightly squared masculine chin
            chin = smoothstep(0.028, 0.014, ax) * gauss(y, 1.6225, 0.0095)
            dz += 0.0055 * chin * front_mask

            # Cheekbone (zygomatic arch) & subtle sub-malar hollow
            zygo = gauss(ax, 0.056, 0.014) * gauss(y, 1.706, 0.012)
            dx += sx * 0.0032 * zygo
            dz += 0.0030 * zygo * front_mask

            cheek_hollow = gauss(ax, 0.048, 0.013) * gauss(y, 1.666, 0.016)
            dx -= sx * 0.0028 * cheek_hollow
            dz -= 0.0020 * cheek_hollow * front_mask

        # ---------------------------------------------------------------------
        # C. JAWLINE CORNER (GONIAL ANGLE) & EAR CONCHA / HELIX SCULPTING
        # ---------------------------------------------------------------------
        if 1.625 <= y <= 1.675 and ax > 0.045:
            # Defined mandibular corner below ear
            gon = gauss(y, 1.646, 0.012) * gauss(z, 0.004, 0.018)
            dx += sx * 0.0035 * gon

        # Ear concha bowl & helix rim sculpting (on extruded ear vertices!)
        if reg == "head" and ax > 0.080 and 1.668 <= y <= 1.742 and -0.048 <= z <= 0.012:
            # Center of ear bowl is slightly anterior & mid-height of pinna
            concha = gauss(y, 1.703, 0.012) * gauss(z, -0.014, 0.010)
            dx -= sx * 0.0042 * concha

        V[vi, 0] += dx
        V[vi, 1] += dy
        V[vi, 2] += dz

    mesh.verts = V.tolist()


def eval_leg_slice(y, side, n=N_LEG):
    """
    Generate a 20-vertex horizontal anatomical cross-section for Left (side=+1)
    or Right (side=-1) leg from ankle (y=0.095) up to upper thigh (y=0.840).
    """
    profile = [
        # (y,     cx_abs, z_off,  rx,     rz_front, rz_back)  -- ASCENDING Y!
        (0.095, 0.100, -0.010, 0.036, 0.043, 0.042),  # ankle (malleoli)
        (0.165, 0.100, -0.009, 0.040, 0.043, 0.046),  # lower shin / Achilles
        (0.255, 0.099, -0.006, 0.050, 0.049, 0.058),  # lower calf
        (0.355, 0.098, -0.002, 0.060, 0.055, 0.072),  # mid-upper calf (gastrocnemius)
        (0.445, 0.097,  0.005, 0.055, 0.056, 0.058),  # below knee
        (0.508, 0.096,  0.010, 0.059, 0.062, 0.056),  # knee / patella
        (0.575, 0.095,  0.007, 0.066, 0.069, 0.066),  # above knee (distal quad)
        (0.665, 0.094,  0.003, 0.078, 0.083, 0.081),  # mid thigh
        (0.760, 0.092, -0.002, 0.086, 0.092, 0.094),  # upper-mid thigh
        (0.840, 0.091, -0.006, 0.088, 0.096, 0.104),  # upper thigh (below crotch)
    ]
    ys = [p[0] for p in profile]
    cx = side * float(np.interp(y, ys, [p[1] for p in profile]))
    z_off = float(np.interp(y, ys, [p[2] for p in profile]))
    rx = float(np.interp(y, ys, [p[3] for p in profile]))
    rzf = float(np.interp(y, ys, [p[4] for p in profile]))
    rzb = float(np.interp(y, ys, [p[5] for p in profile]))

    # Exact angular phase matching 20-vert pelvis bifurcation (i=7 -> +X, i=17 -> -X)
    phase = (-0.2 * math.pi) if side == 1 else (0.8 * math.pi)

    pts = []
    for i in range(n):
        th = 2.0 * math.pi * i / n + phase
        st = math.sin(th)
        ct = math.cos(th)
        rz = rzf if ct >= 0.0 else rzb

        x = cx + rx * st
        z = z_off + rz * ct

        quad_y = gauss(y, 0.680, 0.090)
        quad_th = gauss(angle_diff(th, 0.0), 0.0, 0.48)
        z += 0.008 * quad_y * quad_th

        pat_y = gauss(y, 0.510, 0.026)
        pat_th = gauss(angle_diff(th, 0.0), 0.0, 0.35)
        z += 0.009 * pat_y * pat_th

        pop_th = gauss(angle_diff(th, math.pi), 0.0, 0.35)
        z += 0.007 * pat_y * pop_th

        calf_y = gauss(y, 0.355, 0.055)
        calf_th = gauss(angle_diff(th, math.pi), 0.0, 0.52)
        z -= 0.010 * calf_y * calf_th

        shin_y = smoothstep(0.14, 0.22, y) * (1.0 - smoothstep(0.40, 0.48, y))
        shin_th = gauss(angle_diff(th, 0.0), 0.0, 0.28)
        z += 0.005 * shin_y * shin_th

        mal_y = gauss(y, 0.098, 0.016)
        mal_lat = gauss(abs(angle_diff(th, math.pi / 2.0)), 0.0, 0.28) + gauss(abs(angle_diff(th, -math.pi / 2.0)), 0.0, 0.28)
        x += math.copysign(0.003 * mal_y * mal_lat, st) if abs(st) > 1e-4 else 0.0

        if side == 1:
            x = max(x, 0.008)
        else:
            x = min(x, -0.008)

        pts.append([x, y, z])

    return pts


def eval_foot_rings(side, n=N_LEG):
    """Generate 20-vertex rings transitioning from ankle around heel into foot."""
    cx = side * 0.100
    phase = (-0.2 * math.pi) if side == 1 else (0.8 * math.pi)

    specs = [
        (0.078, -0.009, 12.0, 0.036, 0.044, 0.044, None,  0.000),
        (0.058, -0.004, 34.0, 0.037, 0.046, 0.046, 0.000, 0.000),
        (0.041,  0.008, 58.0, 0.039, 0.047, 0.044, 0.000, 0.002),
        (0.035,  0.038, 82.0, 0.042, 0.042, 0.035, 0.000, 0.006),
        (0.030,  0.080, 90.0, 0.045, 0.032, 0.030, 0.000, 0.007),
        (0.023,  0.128, 90.0, 0.050, 0.023, 0.023, 0.000, 0.000),
        (0.017,  0.170, 90.0, 0.047, 0.017, 0.017, 0.000, 0.000),
        (0.014,  0.195, 90.0, 0.038, 0.013, 0.014, 0.000, 0.000),
    ]

    rings = []
    for cy, cz, tilt_deg, rx, rp, rn, flat_y, arch_lift in specs:
        ang = math.radians(tilt_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for i in range(n):
            th = 2.0 * math.pi * i / n + phase
            st = math.sin(th)
            ct = math.cos(th)
            r_v = rp if ct >= 0.0 else rn
            sq = 0.18 if tilt_deg >= 75.0 else 0.05
            u = rx * st * (1.0 + sq * ct * ct)
            v = r_v * ct * (1.0 + sq * st * st)

            x = cx + u
            y = cy + v * sa
            z = cz + v * ca

            medial = -side * st
            if cz > 0.11:
                toe_factor = smoothstep(0.11, 0.195, cz)
                z += 0.014 * toe_factor * medial
                x -= side * 0.003 * toe_factor * (0.5 + 0.5 * medial)

            if flat_y is not None and ct < -0.15:
                lift = arch_lift * max(0.0, medial)
                y = max(y, flat_y + lift)
                if ct < -0.35 and lift < 0.002:
                    y = flat_y

            if tilt_deg < 60.0 and ct < -0.2:
                z -= 0.018 * (-ct) * (1.0 - tilt_deg / 65.0)
                y = max(y, 0.000)

            pts.append([x, max(0.0, y), z])
        rings.append(pts)

    return rings


def cap_4k_ring_quads(mesh: QuadMesh, ring, cap_center, region, inward_flip=False,
                      dome_pow=0.85, clamp_y_zero=False):
    """
    Close any 4*k-vertex ring cleanly with a k x k all-quad Coons patch grid
    (zero pole triangles!). Works for n = 16, 20, 24, 32, etc.
    """
    n = len(ring)
    assert n % 4 == 0, f"Ring length must be multiple of 4, got {n}"
    k = n // 4

    V = np.array([mesh.verts[i] for i in ring], dtype=np.float64)
    center = np.array(cap_center, dtype=np.float64)
    ring_mean = V.mean(axis=0)

    G = [[None] * (k + 1) for _ in range(k + 1)]
    for c in range(k + 1):
        G[0][c] = ring[c]
    for r in range(1, k + 1):
        G[r][k] = ring[k + r]
    for c in range(k - 1, -1, -1):
        G[k][c] = ring[2 * k + (k - c)]
    for r in range(k - 1, 0, -1):
        G[r][0] = ring[3 * k + (k - r)]

    b_pos = {}
    for r in range(k + 1):
        for c in range(k + 1):
            if G[r][c] is not None:
                b_pos[(r, c)] = np.array(mesh.verts[G[r][c]], dtype=np.float64)

    for r in range(1, k):
        v = r / float(k)
        for c in range(1, k):
            u = c / float(k)
            p_lr = (1.0 - u) * b_pos[(r, 0)] + u * b_pos[(r, k)]
            p_bt = (1.0 - v) * b_pos[(0, c)] + v * b_pos[(k, c)]
            p_corner = (
                (1 - u) * (1 - v) * b_pos[(0, 0)]
                + u * (1 - v) * b_pos[(0, k)]
                + (1 - u) * v * b_pos[(k, 0)]
                + u * v * b_pos[(k, k)]
            )
            p = p_lr + p_bt - p_corner
            dome = math.sin(math.pi * u) * math.sin(math.pi * v)
            p = p + (dome ** dome_pow) * (center - ring_mean)
            if clamp_y_zero:
                p[1] = max(0.0, p[1])
            G[r][c] = mesh.add_vert(p, region)

    for r in range(k):
        for c in range(k):
            q = [G[r][c], G[r][c + 1], G[r + 1][c + 1], G[r + 1][c]]
            if inward_flip:
                q = q[::-1]
            mesh.add_quad(*q)


def eval_arm_ring_18(x_abs, side, arm_y=1.482):
    """Generate an 18-vertex anatomical cross-section along the arm/wrist."""
    profile = [
        (0.225, 0.078, 0.068, 0.074, 0.074,  0.002, -0.012),
        (0.270, 0.068, 0.062, 0.064, 0.066, -0.001, -0.014),
        (0.335, 0.058, 0.058, 0.056, 0.058, -0.002, -0.016),
        (0.405, 0.054, 0.054, 0.053, 0.054, -0.002, -0.018),
        (0.478, 0.048, 0.048, 0.048, 0.050, -0.001, -0.022),
        (0.545, 0.051, 0.050, 0.052, 0.051,  0.000, -0.018),
        (0.620, 0.043, 0.042, 0.045, 0.045,  0.000, -0.014),
        (0.688, 0.032, 0.032, 0.037, 0.037,  0.000, -0.011),
        (0.738, 0.025, 0.025, 0.034, 0.034,  0.000, -0.010),
    ]
    xs = [p[0] for p in profile]
    ry_u = float(np.interp(x_abs, xs, [p[1] for p in profile]))
    ry_d = float(np.interp(x_abs, xs, [p[2] for p in profile]))
    rz_f = float(np.interp(x_abs, xs, [p[3] for p in profile]))
    rz_b = float(np.interp(x_abs, xs, [p[4] for p in profile]))
    yc = arm_y + float(np.interp(x_abs, xs, [p[5] for p in profile]))
    zc = float(np.interp(x_abs, xs, [p[6] for p in profile]))

    perim = []
    for k in range(5):
        perim.append((1.0 - 2.0 * (k / 4.0), -1.0))
    for k in range(1, 6):
        perim.append((-1.0, -1.0 + 2.0 * (k / 5.0)))
    for k in range(1, 5):
        perim.append((-1.0 + 2.0 * (k / 4.0), 1.0))
    for k in range(1, 5):
        perim.append((1.0, 1.0 - 2.0 * (k / 5.0)))

    pts = []
    for pz, py in perim:
        z_dir = pz * side
        y_dir = py
        ang = math.atan2(y_dir, z_dir)
        cz = math.cos(ang)
        sy = math.sin(ang)

        rz = rz_f if cz >= 0.0 else rz_b
        ry = ry_u if sy >= 0.0 else ry_d

        bicep = gauss(x_abs, 0.345, 0.065) * max(0.0, cz) * max(0.0, 0.4 + 0.6 * sy)
        tricep = gauss(x_abs, 0.335, 0.060) * max(0.0, -cz) * max(0.0, 0.3 - 0.7 * sy)
        delt = gauss(x_abs, 0.235, 0.042) * max(0.0, sy)

        z = zc + (rz + 0.006 * bicep + 0.005 * tricep) * cz
        y = yc + (ry + 0.010 * delt + 0.005 * bicep) * sy
        pts.append([side * x_abs, y, z])

    return pts


def build_palm_and_fingers(mesh: QuadMesh, wrist_ring, side, arm_y=1.482):
    """Continue from the 18-vertex wrist ring into an anatomical palm and 5 fingers."""
    prefix = "L_" if side == 1 else "R_"

    def palm_ring_coords(x_abs, half_w_z, half_h_y, z_center, y_center, blend_to_knuckle):
        knuckle_uv = []
        for k in range(8):
            knuckle_uv.append((1.0 - 2.0 * (k / 7.0), -1.0))
        knuckle_uv.append((-1.0, 0.0))
        for k in range(8):
            knuckle_uv.append((-1.0 + 2.0 * (k / 7.0), 1.0))
        knuckle_uv.append((1.0, 0.0))

        wrist_uv = []
        for k in range(5):
            wrist_uv.append((1.0 - 2.0 * (k / 4.0), -1.0))
        for k in range(1, 6):
            wrist_uv.append((-1.0, -1.0 + 2.0 * (k / 5.0)))
        for k in range(1, 5):
            wrist_uv.append((-1.0 + 2.0 * (k / 4.0), 1.0))
        for k in range(1, 5):
            wrist_uv.append((1.0, 1.0 - 2.0 * (k / 5.0)))

        pts = []
        for idx in range(18):
            u0, v0 = wrist_uv[idx]
            u1, v1 = knuckle_uv[idx]
            u = (1.0 - blend_to_knuckle) * u0 + blend_to_knuckle * u1
            v = (1.0 - blend_to_knuckle) * v0 + blend_to_knuckle * v1

            ang = math.atan2(v, u)
            cu, sv = math.cos(ang), math.sin(ang)
            u_shape = u if blend_to_knuckle > 0.5 else cu
            v_shape = v if blend_to_knuckle > 0.5 else sv
            dome = math.sqrt(max(0.15, 1.0 - 0.55 * u_shape * u_shape))
            z_local = side * u_shape * half_w_z
            y_local = v_shape * half_h_y * (0.75 + 0.25 * dome)

            thenar = gauss(x_abs, 0.772, 0.020) * max(0.0, z_local / (half_w_z + 1e-6)) * max(0.0, -v_shape)
            y_local -= 0.007 * thenar

            x_cur = x_abs
            if blend_to_knuckle > 0.7:
                arch_x = 0.006 * math.cos(1.3 * (z_local / (half_w_z + 1e-6) - 0.15)) - 0.004
                x_cur += arch_x * (blend_to_knuckle - 0.7) / 0.3

            pts.append([side * x_cur, y_center + y_local, z_center + z_local])
        return pts

    palm_specs = [
        (0.754, 0.037, 0.020, -0.008, arm_y - 0.001, 0.35),
        (0.778, 0.043, 0.017, -0.004, arm_y - 0.002, 0.75),
        (0.804, 0.045, 0.015, -0.002, arm_y - 0.003, 0.95),
        (0.826, 0.045, 0.013, -0.002, arm_y - 0.004, 1.00),
    ]
    palm_rings = [wrist_ring]
    for x_abs, hw, hh, zc, yc, bl in palm_specs:
        pts = palm_ring_coords(x_abs, hw, hh, zc, yc, bl)
        palm_rings.append(mesh.add_ring(pts, f"{prefix}hand"))

    thumb_skip = {16, 17} if side == 1 else {7, 8}
    mesh.stitch_rings(palm_rings[0], palm_rings[1])
    mesh.stitch_rings(palm_rings[1], palm_rings[2], skip_ranges=thumb_skip)
    mesh.stitch_rings(palm_rings[2], palm_rings[3])
    mesh.stitch_rings(palm_rings[3], palm_rings[4])

    pA, pB = palm_rings[1], palm_rings[2]
    if side == 1:
        thumb_base = [pA[16], pA[17], pA[0], pB[0], pB[17], pB[16]]
    else:
        thumb_base = [pA[7], pA[8], pA[9], pB[9], pB[8], pB[7]]
    _extrude_thumb(mesh, thumb_base, side, prefix)

    K = palm_rings[4]
    b = [K[i] for i in range(8)]
    t = [K[16 - i] for i in range(8)]
    m_end = K[8]
    m_start = K[17]

    web_mids = []
    for k_a, k_b in [(1, 2), (3, 4), (5, 6)]:
        pa = 0.5 * (np.array(mesh.verts[b[k_a]]) + np.array(mesh.verts[t[k_a]]))
        pb = 0.5 * (np.array(mesh.verts[b[k_b]]) + np.array(mesh.verts[t[k_b]]))
        pa[0] -= side * 0.003
        pb[0] -= side * 0.003
        wa = mesh.add_vert(pa, f"{prefix}hand")
        wb = mesh.add_vert(pb, f"{prefix}hand")
        web_mids.append((wa, wb))
        mesh.add_quad(b[k_a], b[k_b], wb, wa)
        mesh.add_quad(wa, wb, t[k_b], t[k_a])

    (w1a, w1b), (w2a, w2b), (w3a, w3b) = web_mids
    finger_bases = [
        [b[0], b[1], w1a, t[1], t[0], m_start],
        [b[2], b[3], w2a, t[3], t[2], w1b],
        [b[4], b[5], w3a, t[5], t[4], w2b],
        [b[6], b[7], m_end, t[7], t[6], w3b],
    ]

    if side == 1:
        finger_specs = [
            ("index",  0.080, 0.0094, 0.0068,  0.055),
            ("middle", 0.090, 0.0098, 0.0070,  0.010),
            ("ring",   0.082, 0.0092, 0.0066, -0.035),
            ("pinky",  0.064, 0.0080, 0.0056, -0.085),
        ]
    else:
        finger_specs = [
            ("pinky",  0.064, 0.0080, 0.0056, -0.085),
            ("ring",   0.082, 0.0092, 0.0066, -0.035),
            ("middle", 0.090, 0.0098, 0.0070,  0.010),
            ("index",  0.080, 0.0094, 0.0068,  0.055),
        ]

    for f_base, (fname, flen, r0, r1, splay) in zip(finger_bases, finger_specs):
        _extrude_finger(mesh, f_base, side, flen, r0, r1, splay, f"{prefix}{fname}")


def _extrude_finger(mesh: QuadMesh, base_ring, side, length, r_base, r_tip, splay_z, region):
    pts0 = np.array([mesh.verts[i] for i in base_ring], dtype=np.float64)
    origin = pts0.mean(axis=0)

    d_vec = np.array([side * math.cos(splay_z), -0.04, math.sin(splay_z)], dtype=np.float64)
    d_vec /= np.linalg.norm(d_vec)

    up_hint = np.array([0.0, 1.0, 0.0])
    u_lat = np.cross(up_hint, d_vec)
    u_lat /= np.linalg.norm(u_lat)
    u_up = np.cross(d_vec, u_lat)

    rel0 = pts0 - origin
    angs = [math.atan2(np.dot(p, u_up), np.dot(p, u_lat)) for p in rel0]

    t_vals = [0.14, 0.34, 0.50, 0.66, 0.80, 0.92, 0.985]
    r_scales = [0.98, 0.93, 0.95, 0.86, 0.84, 0.72, 0.45]

    prev = base_ring
    for t, rs in zip(t_vals, r_scales):
        c = origin + d_vec * (length * t)
        c[1] -= 0.004 * (t * t)
        rad = (r_base * (1.0 - t) + r_tip * t) * (rs / max(0.45, 1.0 - 0.25 * t))
        r_y = rad * 0.92
        r_z = rad * 1.04
        ring_pts = [c + u_lat * (r_z * math.cos(a)) + u_up * (r_y * math.sin(a)) for a in angs]
        nxt = mesh.add_ring(ring_pts, region)
        mesh.stitch_rings(prev, nxt)
        prev = nxt

    mesh.add_quad(prev[0], prev[1], prev[2], prev[5])
    mesh.add_quad(prev[2], prev[3], prev[4], prev[5])


def _extrude_thumb(mesh: QuadMesh, base_ring, side, prefix):
    region = f"{prefix}thumb"
    pts0 = np.array([mesh.verts[i] for i in base_ring], dtype=np.float64)
    origin = pts0.mean(axis=0)

    d_vec = np.array([side * 0.68, -0.22, 0.70], dtype=np.float64)
    d_vec /= np.linalg.norm(d_vec)

    up_hint = np.array([0.0, 1.0, 0.0])
    u_lat = np.cross(up_hint, d_vec)
    u_lat /= np.linalg.norm(u_lat)
    u_up = np.cross(d_vec, u_lat)

    rel0 = pts0 - origin
    angs = [math.atan2(np.dot(p, u_up), np.dot(p, u_lat)) for p in rel0]

    length = 0.072
    t_vals = [0.18, 0.42, 0.62, 0.80, 0.92, 0.985]
    radii = [0.0135, 0.0118, 0.0112, 0.0102, 0.0085, 0.0052]

    prev = base_ring
    for t, rad in zip(t_vals, radii):
        c = origin + d_vec * (length * t)
        c[0] += side * 0.006 * (t * t)
        ring_pts = [c + u_lat * (rad * 1.06 * math.cos(a)) + u_up * (rad * 0.92 * math.sin(a)) for a in angs]
        nxt = mesh.add_ring(ring_pts, region)
        mesh.stitch_rings(prev, nxt)
        prev = nxt

    mesh.add_quad(prev[0], prev[1], prev[2], prev[5])
    mesh.add_quad(prev[2], prev[3], prev[4], prev[5])


def _extrude_ear(mesh: QuadMesh, base_ring, side):
    """Extrude a sleek, sculpted anatomical ear along the side of the head."""
    pts0 = np.array([mesh.verts[i] for i in base_ring], dtype=np.float64)
    origin = pts0.mean(axis=0)

    d_vec = np.array([side * 0.56, 0.04, -0.82], dtype=np.float64)
    d_vec /= np.linalg.norm(d_vec)

    up_hint = np.array([0.0, 1.0, 0.0])
    u_lat = np.cross(up_hint, d_vec)
    u_lat /= np.linalg.norm(u_lat)
    u_up = np.cross(d_vec, u_lat)

    rel0 = pts0 - origin
    angs = [math.atan2(np.dot(p, u_up), np.dot(p, u_lat)) for p in rel0]

    specs = [
        (0.006, 0.0062, 0.023, 0.0005),
        (0.013, 0.0062, 0.026, 0.0010),
        (0.018, 0.0040, 0.018, 0.0005),
    ]
    prev = base_ring
    for dist, r_thick, r_y, y_lift in specs:
        c = origin + d_vec * dist + np.array([0.0, y_lift, 0.0])
        ring_pts = []
        for a in angs:
            sy = math.sin(a)
            # Smooth rounded helix top and slightly narrower earlobe bottom
            lobe_taper = 1.0 + 0.14 * sy
            p = c + u_lat * (r_thick * lobe_taper * math.cos(a)) + u_up * (r_y * sy)
            ring_pts.append(p)
        nxt = mesh.add_ring(ring_pts, "head")
        mesh.stitch_rings(prev, nxt)
        prev = nxt

    mesh.add_quad(prev[0], prev[1], prev[2], prev[5])
    mesh.add_quad(prev[2], prev[3], prev[4], prev[5])


# =============================================================================
# 3. COMPLETE CONTINUOUS HUMAN MESH ASSEMBLY
# =============================================================================

def build_human_base_mesh() -> QuadMesh:
    """
    Construct the complete continuous, watertight, all-quad base human mesh
    (male, 6'0" = 1.8288 m tall, T-pose, facing +Z, Y-up, soles at Y=0).
    """
    mesh = QuadMesh()

    # -------------------------------------------------------------------------
    # A. TORSO, NECK & HEAD (32-vertex rings from pelvis y=0.865 to crown y=1.825)
    # -------------------------------------------------------------------------
    torso_ys = [
        # Pelvis & abdomen (0..8)
        0.865, 0.905, 0.955, 1.015, 1.075, 1.140, 1.210, 1.280, 1.345,
        # Armhole zone: 5 bands = 6 rings (9..14)
        1.400, 1.430, 1.460, 1.490, 1.520, 1.545,
        # Neck (15..17)
        1.565, 1.586, 1.605,
        # High-density Head & Face rings (every ~9-11 mm through chin/lips/nose/eyes/brow!)
        1.616, 1.628, 1.640, 1.651, 1.660, 1.670, 1.681, 1.692,
        1.704, 1.716, 1.726, 1.737, 1.749, 1.766, 1.786, 1.805, 1.818, 1.825,
    ]
    arm_ring_start = 9    # y = 1.400
    arm_ring_end = 14     # y = 1.545 (5 bands)
    ear_ring_idx = 24     # y = 1.681 -> 1.704 -> 1.726 (4 bands? 2 bands = 1.681..1.704, or 3 bands = 1.681..1.716!)
    # Wait: let's span 3 bands (24->25->26->27 -> y=1.681..1.716, 3.5cm base -> expands to 5.8cm pinna!)
    # Actually 2 bands on 1.681->1.692->1.704 is 2.3cm; 3 bands 1.681->1.716 has 8-vert loop,
    # OR 2 bands on 1.692..1.716 -> 6-vert loop (matches _extrude_ear cleanly!). Let's check 1.681..1.716:
    # Let's use 2 bands: ring 25 (1.692) -> 26 (1.704) -> 27 (1.716) — wait, let's check ear base height!
    # With 2 bands spanning 1.681 -> 1.726 if we skip 2 bands: 24 (1.681), 25 (1.692), 26 (1.704) is 2.3 cm,
    # and _extrude_ear flares to r_y=0.029 (5.8 cm total height!) — looks super natural and smooth!

    torso_rings = []
    for y in torso_ys:
        if y < 1.555:
            reg = "torso"
        elif y < 1.608:
            reg = "neck"
        else:
            reg = "head"
        pts = eval_torso_slice(y, n=N_TORSO)
        torso_rings.append(mesh.add_ring(pts, reg))

    # Left armhole: segs {6, 7, 8, 9} (verts 6..10); Right armhole: segs {22, 23, 24, 25} (verts 22..26)
    # Left ear: seg 10 (verts 10->11); Right ear: mirror seg 21 (verts 21->22)
    for r_idx in range(len(torso_rings) - 1):
        skip = set()
        if arm_ring_start <= r_idx < arm_ring_end:
            skip.update({6, 7, 8, 9, 22, 23, 24, 25})
        if ear_ring_idx <= r_idx < ear_ring_idx + 2:
            skip.update({10, 21})
        mesh.stitch_rings(torso_rings[r_idx], torso_rings[r_idx + 1], skip_ranges=skip)

    # Cap crown of head cleanly with 8x8 quad grid
    cap_4k_ring_quads(mesh, torso_rings[-1], [0.0, HEIGHT, -0.005], "head", inward_flip=False, dome_pow=0.75)

    # -------------------------------------------------------------------------
    # B. EXTRUDE EARS (symmetric 2-tall x 1-wide -> 6-vert loops)
    # -------------------------------------------------------------------------
    e0, e1, e2 = torso_rings[ear_ring_idx], torso_rings[ear_ring_idx + 1], torso_rings[ear_ring_idx + 2]
    ear_L = [e0[10], e0[11], e1[11], e2[11], e2[10], e1[10]]
    _extrude_ear(mesh, ear_L, side=+1)
    ear_R = [e0[21], e0[22], e1[22], e2[22], e2[21], e1[21]]
    _extrude_ear(mesh, ear_R, side=-1)

    # -------------------------------------------------------------------------
    # C. PELVIS BIFURCATION -> LEFT & RIGHT LEGS + FEET (20-vert tubes)
    # -------------------------------------------------------------------------
    pelvis_ring = torso_rings[0]  # 32 verts at y = 0.865
    p_front_M = np.array(mesh.verts[pelvis_ring[0]])
    p_back_M = np.array(mesh.verts[pelvis_ring[16]])

    floor_rows = [[pelvis_ring[31], pelvis_ring[0], pelvis_ring[1]]]
    for k in range(1, 6):
        t = k / 6.0
        dip = 0.016 * math.sin(math.pi * t)
        pm = (1.0 - t) * p_front_M + t * p_back_M
        pm[1] -= dip
        x_w = 0.011 + 0.014 * ((2.0 * t - 1.0) ** 2)
        pl = np.array([+x_w, pm[1] + 0.002, pm[2]])
        pr = np.array([-x_w, pm[1] + 0.002, pm[2]])
        vr = mesh.add_vert(pr, "R_leg")
        vm = mesh.add_vert(pm, "torso")
        vl = mesh.add_vert(pl, "L_leg")
        floor_rows.append([vr, vm, vl])
    floor_rows.append([pelvis_ring[17], pelvis_ring[16], pelvis_ring[15]])

    for j in range(6):
        r0, m0, l0 = floor_rows[j]
        r1, m1, l1 = floor_rows[j + 1]
        mesh.add_quad(r0, r1, m1, m0)
        mesh.add_quad(m0, m1, l1, l0)

    leg_top_L = (
        [pelvis_ring[i] for i in range(1, 16)]              # outer: 1..15 (15 verts)
        + [floor_rows[k][2] for k in range(5, 0, -1)]       # inner: l5..l1 (5 verts)
    )
    leg_top_R = (
        [pelvis_ring[i] for i in range(17, 32)]             # outer: 17..31 (15 verts)
        + [floor_rows[k][0] for k in range(1, 6)]           # inner: r1..r5 (5 verts)
    )
    assert len(leg_top_L) == N_LEG and len(leg_top_R) == N_LEG

    leg_ys = [
        0.825, 0.770, 0.705, 0.635, 0.570, 0.508, 0.450,
        0.385, 0.315, 0.240, 0.165, 0.098,
    ]
    for side, top_ring, reg_leg, reg_foot in [
        (+1, leg_top_L, "L_leg", "L_foot"),
        (-1, leg_top_R, "R_leg", "R_foot"),
    ]:
        prev = top_ring
        for y in leg_ys:
            pts = eval_leg_slice(y, side, n=N_LEG)
            nxt = mesh.add_ring(pts, reg_leg)
            mesh.stitch_rings(nxt, prev)
            prev = nxt

        foot_ring_pts = eval_foot_rings(side, n=N_LEG)
        for fpts in foot_ring_pts:
            nxt = mesh.add_ring(fpts, reg_foot)
            mesh.stitch_rings(nxt, prev)
            prev = nxt

        toe_tip_center = [side * 0.097, 0.013, 0.205]
        cap_4k_ring_quads(mesh, prev, toe_tip_center, reg_foot, inward_flip=True,
                          dome_pow=1.0, clamp_y_zero=True)

    # -------------------------------------------------------------------------
    # D. SHOULDERS -> LEFT & RIGHT ARMS + HANDS + 5 FINGERS (18-vert tubes)
    # -------------------------------------------------------------------------
    def get_armhole_loop(idx_start):
        r0 = torso_rings[arm_ring_start]
        r1 = torso_rings[arm_ring_end]
        loop = []
        for c in range(5):
            loop.append(r0[idx_start + c])
        for r in range(arm_ring_start + 1, arm_ring_end + 1):
            loop.append(torso_rings[r][idx_start + 4])
        for c in range(3, -1, -1):
            loop.append(r1[idx_start + c])
        for r in range(arm_ring_end - 1, arm_ring_start, -1):
            loop.append(torso_rings[r][idx_start])
        assert len(loop) == 18
        return loop

    armhole_L = get_armhole_loop(6)
    armhole_R = get_armhole_loop(22)

    # Gently widen & round the armhole oval on the 32-gon torso so deltoid flows smoothly
    for side, ah in [(+1, armhole_L), (-1, armhole_R)]:
        pts = np.array([mesh.verts[i] for i in ah], dtype=np.float64)
        c = pts.mean(axis=0)
        for i_local, vi in enumerate(ah):
            p = np.array(mesh.verts[vi], dtype=np.float64)
            # Slightly widen front/back Z span of armhole for fuller shoulder socket
            p[2] = c[2] + (p[2] - c[2]) * 1.18
            if i_local in (0, 4, 9, 13):
                p = 0.85 * p + 0.15 * c
            p[0] = side * max(abs(p[0]), 0.185)
            mesh.verts[vi] = p.tolist()

    arm_xs = [
        0.228, 0.268, 0.315, 0.370, 0.425, 0.478,
        0.535, 0.595, 0.655, 0.705, 0.738,
    ]
    for side, ah, reg_arm in [(+1, armhole_L, "L_arm"), (-1, armhole_R, "R_arm")]:
        prev = ah
        for x_abs in arm_xs:
            pts = eval_arm_ring_18(x_abs, side)
            nxt = mesh.add_ring(pts, reg_arm)
            mesh.stitch_rings(prev, nxt)
            prev = nxt

        build_palm_and_fingers(mesh, prev, side)

    mesh.compact()
    return mesh


def refine_and_normalize_mesh(base_mesh: QuadMesh, subdiv_levels=1):
    """
    Subdivide the base mesh via Catmull-Clark, apply high-resolution anatomical
    facial/ear/neck sculpting, and normalize exact height to 1.8288 m (6'0")
    with soles resting at y = 0.0.
    """
    base_info = base_mesh.verify_manifold("base_mesh")
    mesh = base_mesh
    for lvl in range(subdiv_levels):
        mesh = catmull_clark_subdivide(mesh)
        mesh.verify_manifold(f"subdiv_L{lvl + 1}")

    # Apply crisp post-subdivision anatomical sculpting to head, face, ears & neck!
    sculpt_head_highres_details(mesh)

    V = np.array(mesh.verts, dtype=np.float64)
    y_min = V[:, 1].min()
    V[:, 1] -= y_min
    raw_height = V[:, 1].max()
    scale = HEIGHT / raw_height
    V *= scale

    mesh.verts = V.tolist()
    final_info = mesh.verify_manifold("final_subdiv_mesh")
    return mesh, scale, y_min, base_info, final_info


# =============================================================================
# 4. MIXAMO 65-BONE SKELETON DEFINITION
# =============================================================================

def build_mixamo_skeleton(scale=1.0, y_shift=0.0):
    """Build the exact 65-bone standard Mixamo skeleton hierarchy."""
    def p(x, y, z):
        return [x * scale, (y - y_shift) * scale, z * scale]

    bones = []
    name_to_idx = {}

    def add(name, parent_name, world_pos, tag):
        idx = len(bones)
        p_idx = -1 if parent_name is None else name_to_idx[parent_name]
        bones.append({
            "name": name,
            "parent": p_idx,
            "pos": np.array(world_pos, dtype=np.float64),
            "tag": tag,
        })
        name_to_idx[name] = idx
        return idx

    add("mixamorig:Hips",         None,                 p(0.0,   0.985,  0.000), "torso")
    add("mixamorig:Spine",        "mixamorig:Hips",     p(0.0,   1.090,  0.004), "torso")
    add("mixamorig:Spine1",       "mixamorig:Spine",    p(0.0,   1.225,  0.002), "torso")
    add("mixamorig:Spine2",       "mixamorig:Spine1",   p(0.0,   1.365, -0.004), "torso")
    add("mixamorig:Neck",         "mixamorig:Spine2",   p(0.0,   1.525, -0.008), "neck")
    add("mixamorig:Head",         "mixamorig:Neck",     p(0.0,   1.610,  0.002), "head")
    add("mixamorig:HeadTop_End",  "mixamorig:Head",     [0.0,    HEIGHT, -0.005 * scale], "head")

    for side, s_name, tag_p in [(+1, "Left", "L_"), (-1, "Right", "R_")]:
        add(f"mixamorig:{s_name}Shoulder", "mixamorig:Spine2",
            p(side * 0.058, 1.474, -0.005), "torso")
        add(f"mixamorig:{s_name}Arm",      f"mixamorig:{s_name}Shoulder",
            p(side * 0.202, 1.480, -0.012), f"{tag_p}arm")
        add(f"mixamorig:{s_name}ForeArm",  f"mixamorig:{s_name}Arm",
            p(side * 0.478, 1.481, -0.022), f"{tag_p}arm")
        add(f"mixamorig:{s_name}Hand",     f"mixamorig:{s_name}ForeArm",
            p(side * 0.738, 1.481, -0.010), f"{tag_p}hand")

        t0 = np.array([side * 0.766, 1.475, 0.030])
        td = np.array([side * 0.68, -0.22, 0.70])
        td /= np.linalg.norm(td)
        t_lens = [0.000, 0.024, 0.048, 0.072]
        prev_b = f"mixamorig:{s_name}Hand"
        for k, tl in enumerate(t_lens, start=1):
            tp = t0 + td * tl
            tp[0] += side * 0.006 * ((tl / 0.072) ** 2)
            bname = f"mixamorig:{s_name}HandThumb{k}"
            add(bname, prev_b, p(tp[0], tp[1], tp[2]), f"{tag_p}thumb")
            prev_b = bname

        finger_defs = [
            ("Index",  "index",   0.032, 0.080,  0.055),
            ("Middle", "middle",  0.009, 0.090,  0.010),
            ("Ring",   "ring",   -0.014, 0.082, -0.035),
            ("Pinky",  "pinky",  -0.035, 0.064, -0.085),
        ]
        for fname, ftag, fz, flen, splay in finger_defs:
            f0 = np.array([side * 0.826, 1.478, fz])
            fd = np.array([side * math.cos(splay), -0.04, math.sin(splay)])
            fd /= np.linalg.norm(fd)
            fracs = [0.00, 0.46, 0.76, 1.00]
            prev_b = f"mixamorig:{s_name}Hand"
            for k, fr in enumerate(fracs, start=1):
                fp = f0 + fd * (flen * fr)
                fp[1] -= 0.004 * (fr * fr)
                bname = f"mixamorig:{s_name}Hand{fname}{k}"
                add(bname, prev_b, p(fp[0], fp[1], fp[2]), f"{tag_p}{ftag}")
                prev_b = bname

    for side, s_name, tag_p in [(+1, "Left", "L_"), (-1, "Right", "R_")]:
        add(f"mixamorig:{s_name}UpLeg",   "mixamorig:Hips",
            p(side * 0.096, 0.925, -0.004), f"{tag_p}leg")
        add(f"mixamorig:{s_name}Leg",     f"mixamorig:{s_name}UpLeg",
            p(side * 0.098, 0.508,  0.008), f"{tag_p}leg")
        add(f"mixamorig:{s_name}Foot",    f"mixamorig:{s_name}Leg",
            p(side * 0.100, 0.088, -0.010), f"{tag_p}foot")
        add(f"mixamorig:{s_name}ToeBase", f"mixamorig:{s_name}Foot",
            p(side * 0.100, 0.020,  0.128), f"{tag_p}foot")
        add(f"mixamorig:{s_name}Toe_End", f"mixamorig:{s_name}ToeBase",
            p(side * 0.097, 0.013,  0.205), f"{tag_p}foot")

    assert len(bones) == 65, f"Expected 65 Mixamo bones, got {len(bones)}"
    return bones


# =============================================================================
# 5. REGION-AWARE SMOOTH LAPLACIAN SKINNING WEIGHTS
# =============================================================================

def point_to_segment_dist(pts, a, b):
    ab = b - a
    ab_len2 = float(np.dot(ab, ab))
    if ab_len2 < 1e-12:
        return np.linalg.norm(pts - a, axis=1), np.zeros(len(pts))
    t = np.clip(np.dot(pts - a, ab) / ab_len2, 0.0, 1.0)
    proj = a + np.outer(t, ab)
    return np.linalg.norm(pts - proj, axis=1), t


def compute_skin_weights(mesh: QuadMesh, bones):
    V = np.array(mesh.verts, dtype=np.float64)
    n_v = len(V)
    n_b = len(bones)
    b_idx = {b["name"]: i for i, b in enumerate(bones)}

    children = defaultdict(list)
    for i, b in enumerate(bones):
        if b["parent"] >= 0:
            children[b["parent"]].append(i)

    def allowed_for(bname):
        if bname == "mixamorig:Hips":
            return {"torso", "L_leg", "R_leg"}
        if bname in ("mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2"):
            return {"torso"}
        if bname == "mixamorig:Neck":
            return {"neck", "torso", "head"}
        if bname == "mixamorig:Head":
            return {"head", "neck"}
        for side_name, pfx in [("Left", "L_"), ("Right", "R_")]:
            if bname == f"mixamorig:{side_name}Shoulder":
                return {"torso", f"{pfx}arm"}
            if bname in (f"mixamorig:{side_name}Arm", f"mixamorig:{side_name}ForeArm"):
                return {f"{pfx}arm", f"{pfx}hand"}
            if bname == f"mixamorig:{side_name}Hand":
                return {f"{pfx}hand", f"{pfx}arm"}
            for fname, ftag in [
                ("Thumb", "thumb"), ("Index", "index"), ("Middle", "middle"),
                ("Ring", "ring"), ("Pinky", "pinky"),
            ]:
                if bname.startswith(f"mixamorig:{side_name}Hand{fname}"):
                    return {f"{pfx}{ftag}"}
            if bname in (f"mixamorig:{side_name}UpLeg", f"mixamorig:{side_name}Leg"):
                return {f"{pfx}leg", "torso", f"{pfx}foot"}
            if bname in (f"mixamorig:{side_name}Foot", f"mixamorig:{side_name}ToeBase"):
                return {f"{pfx}foot", f"{pfx}leg"}
        return set()

    segments = []
    for i, b in enumerate(bones):
        bname = b["name"]
        ch = children[i]
        if not ch:
            continue

        a = b["pos"]
        if bname == "mixamorig:Hips":
            a_seg = np.array([0.0, 0.875, 0.0])
            b_seg = bones[b_idx["mixamorig:Spine"]]["pos"]
            sigma = 0.055
        elif bname == "mixamorig:Spine2":
            a_seg = a
            b_seg = bones[b_idx["mixamorig:Neck"]]["pos"]
            sigma = 0.060
        elif bname.endswith("Hand"):
            side = 1.0 if "Left" in bname else -1.0
            a_seg = a
            b_seg = a + np.array([side * 0.082, -0.003, 0.004])
            sigma = 0.022
        elif "Hand" in bname:
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.009
        elif bname.endswith("Shoulder"):
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.052
        elif bname.endswith("ToeBase"):
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.022
        elif bname.endswith("Foot"):
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.032
        elif bname == "mixamorig:Head":
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.045
        elif bname == "mixamorig:Neck":
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.032
        else:
            a_seg = a
            b_seg = bones[ch[0]]["pos"]
            sigma = 0.048

        segments.append((i, a_seg, b_seg, sigma, allowed_for(bname)))

    W0 = np.zeros((n_v, n_b), dtype=np.float64)
    reg_to_verts = defaultdict(list)
    for vi, r in enumerate(mesh.regions):
        reg_to_verts[r].append(vi)
    reg_to_verts = {r: np.array(idxs, dtype=np.int64) for r, idxs in reg_to_verts.items()}

    dist_mat = np.full((n_v, n_b), 1e6, dtype=np.float64)
    sigma_vec = np.full(n_b, 0.04, dtype=np.float64)

    for bi, a_seg, b_seg, sigma, allowed in segments:
        sigma_vec[bi] = sigma
        bname = bones[bi]["name"]
        for r in allowed:
            if r not in reg_to_verts:
                continue
            v_ids = reg_to_verts[r]
            d, _ = point_to_segment_dist(V[v_ids], a_seg, b_seg)

            if "LeftShoulder" in bname:
                d = np.where(V[v_ids, 0] > 0.02, d, d + 0.5)
            elif "RightShoulder" in bname:
                d = np.where(V[v_ids, 0] < -0.02, d, d + 0.5)
            elif "LeftUpLeg" in bname and r == "torso":
                d = np.where((V[v_ids, 0] > 0.02) & (V[v_ids, 1] < 0.99), d + 0.015, d + 0.5)
            elif "RightUpLeg" in bname and r == "torso":
                d = np.where((V[v_ids, 0] < -0.02) & (V[v_ids, 1] < 0.99), d + 0.015, d + 0.5)
            elif bname == "mixamorig:Hips" and r in ("L_leg", "R_leg"):
                d = np.where(V[v_ids, 1] > 0.83, d + 0.012, d + 0.5)

            dist_mat[v_ids, bi] = np.minimum(dist_mat[v_ids, bi], d)

    for vi in range(n_v):
        ds = dist_mat[vi]
        d_min = ds.min()
        best_b = int(np.argmin(ds))
        sig = sigma_vec[best_b] * 0.65
        logits = -((ds - d_min) / sig) ** 2
        mask = ds < 10.0
        vals = np.zeros(n_b, dtype=np.float64)
        vals[mask] = np.exp(np.clip(logits[mask], -40.0, 0.0))
        s = vals.sum()
        if s > 0:
            W0[vi] = vals / s
        else:
            W0[vi, best_b] = 1.0

    rows, cols, data = [], [], []
    adj_sets = [set() for _ in range(n_v)]
    for q in mesh.quads:
        for k in range(4):
            u, v = q[k], q[(k + 1) % 4]
            adj_sets[u].add(v)
            adj_sets[v].add(u)

    alpha_per_vert = np.zeros(n_v, dtype=np.float64)
    for vi, r in enumerate(mesh.regions):
        if any(k in r for k in ("thumb", "index", "middle", "ring", "pinky")):
            alpha_per_vert[vi] = 1.2
        elif "hand" in r or "foot" in r:
            alpha_per_vert[vi] = 2.5
        elif r == "head":
            alpha_per_vert[vi] = 1.8
        else:
            alpha_per_vert[vi] = 7.0

    for vi in range(n_v):
        nbrs = adj_sets[vi]
        deg = len(nbrs)
        a = alpha_per_vert[vi]
        rows.append(vi)
        cols.append(vi)
        data.append(1.0 + a)
        if deg > 0:
            w_nbr = -a / deg
            for nb in nbrs:
                rows.append(vi)
                cols.append(nb)
                data.append(w_nbr)

    A_mat = sparse.csc_matrix((data, (rows, cols)), shape=(n_v, n_v))
    W = spsolve(A_mat, W0)
    W = np.clip(W, 0.0, None)

    joints_out = np.zeros((n_v, 4), dtype=np.uint8)
    weights_out = np.zeros((n_v, 4), dtype=np.float32)

    for vi in range(n_v):
        row = W[vi]
        top4 = np.argpartition(row, -4)[-4:]
        top4 = top4[np.argsort(row[top4])[::-1]]
        w4 = row[top4].astype(np.float64)
        w4[w4 < 1e-3] = 0.0
        s = w4.sum()
        if s <= 0:
            w4 = np.array([1.0, 0.0, 0.0, 0.0])
            top4[0] = int(np.argmax(W0[vi]))
        else:
            w4 /= s
        for k in range(4):
            if w4[k] == 0.0:
                top4[k] = 0
        joints_out[vi] = top4.astype(np.uint8)
        weights_out[vi] = w4.astype(np.float32)
        weights_out[vi, 0] += float(1.0 - weights_out[vi].sum())

    return joints_out, weights_out


# =============================================================================
# 6. VERTEX NORMALS, UVS & TRIANGULATION
# =============================================================================

def triangulate_and_compute_attributes(mesh: QuadMesh):
    V = np.array(mesh.verts, dtype=np.float32)
    n_v = len(V)

    tris = []
    for a, b, c, d in mesh.quads:
        d1 = np.sum((V[a] - V[c]) ** 2)
        d2 = np.sum((V[b] - V[d]) ** 2)
        if d1 <= d2:
            tris.append([a, b, c])
            tris.append([a, c, d])
        else:
            tris.append([a, b, d])
            tris.append([b, c, d])
    F = np.array(tris, dtype=np.uint32)

    v0 = V[F[:, 0]]
    v1 = V[F[:, 1]]
    v2 = V[F[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)

    N = np.zeros((n_v, 3), dtype=np.float64)
    np.add.at(N, F[:, 0], fn)
    np.add.at(N, F[:, 1], fn)
    np.add.at(N, F[:, 2], fn)
    lens = np.linalg.norm(N, axis=1, keepdims=True)
    N = (N / np.maximum(lens, 1e-12)).astype(np.float32)

    u = (np.arctan2(V[:, 0], V[:, 2]) / (2.0 * np.pi) + 0.5).astype(np.float32)
    v = np.clip(V[:, 1] / HEIGHT, 0.0, 1.0).astype(np.float32)
    UV = np.stack([u, v], axis=1)

    return V, N, UV, F


# =============================================================================
# 7. GLB 2.0 BINARY EXPORTER (SPEC-COMPLIANT)
# =============================================================================

def export_glb(filepath, V, N, UV, F, joints, weights, bones):
    bin_buf = bytearray()
    buffer_views = []
    accessors = []

    def add_buffer_data(raw_bytes, target=None):
        while len(bin_buf) % 4 != 0:
            bin_buf.append(0)
        offset = len(bin_buf)
        bin_buf.extend(raw_bytes)
        bv = {"buffer": 0, "byteOffset": offset, "byteLength": len(raw_bytes)}
        if target is not None:
            bv["target"] = target
        bv_idx = len(buffer_views)
        buffer_views.append(bv)
        return bv_idx

    def add_accessor(bv_idx, component_type, count, acc_type, mins=None, maxs=None):
        acc = {
            "bufferView": bv_idx,
            "byteOffset": 0,
            "componentType": component_type,
            "count": int(count),
            "type": acc_type,
        }
        if mins is not None:
            acc["min"] = [float(x) for x in mins]
        if maxs is not None:
            acc["max"] = [float(x) for x in maxs]
        idx = len(accessors)
        accessors.append(acc)
        return idx

    ARRAY_BUFFER = 34962
    ELEMENT_ARRAY_BUFFER = 34963
    UNSIGNED_BYTE = 5121
    UNSIGNED_SHORT = 5123
    UNSIGNED_INT = 5125
    FLOAT = 5126

    V_f32 = np.ascontiguousarray(V, dtype="<f4")
    N_f32 = np.ascontiguousarray(N, dtype="<f4")
    UV_f32 = np.ascontiguousarray(UV, dtype="<f4")
    J_u8 = np.ascontiguousarray(joints, dtype="<u1")
    W_f32 = np.ascontiguousarray(weights, dtype="<f4")

    n_v = len(V_f32)
    if n_v < 65535:
        I_arr = np.ascontiguousarray(F.reshape(-1), dtype="<u2")
        idx_comp = UNSIGNED_SHORT
    else:
        I_arr = np.ascontiguousarray(F.reshape(-1), dtype="<u4")
        idx_comp = UNSIGNED_INT

    bv_pos = add_buffer_data(V_f32.tobytes(), ARRAY_BUFFER)
    bv_nrm = add_buffer_data(N_f32.tobytes(), ARRAY_BUFFER)
    bv_uv  = add_buffer_data(UV_f32.tobytes(), ARRAY_BUFFER)
    bv_jnt = add_buffer_data(J_u8.tobytes(), ARRAY_BUFFER)
    bv_wgt = add_buffer_data(W_f32.tobytes(), ARRAY_BUFFER)
    bv_idx = add_buffer_data(I_arr.tobytes(), ELEMENT_ARRAY_BUFFER)

    acc_pos = add_accessor(bv_pos, FLOAT, n_v, "VEC3", V_f32.min(axis=0), V_f32.max(axis=0))
    acc_nrm = add_accessor(bv_nrm, FLOAT, n_v, "VEC3")
    acc_uv  = add_accessor(bv_uv,  FLOAT, n_v, "VEC2")
    acc_jnt = add_accessor(bv_jnt, UNSIGNED_BYTE, n_v, "VEC4")
    acc_wgt = add_accessor(bv_wgt, FLOAT, n_v, "VEC4")
    acc_idx = add_accessor(bv_idx, idx_comp, len(I_arr), "SCALAR", [int(I_arr.min())], [int(I_arr.max())])

    ibms = np.zeros((len(bones), 16), dtype="<f4")
    for i, b in enumerate(bones):
        m = np.eye(4, dtype=np.float32)
        m[0, 3] = -b["pos"][0]
        m[1, 3] = -b["pos"][1]
        m[2, 3] = -b["pos"][2]
        ibms[i] = m.T.reshape(16)

    bv_ibm = add_buffer_data(ibms.tobytes(), target=None)
    acc_ibm = add_accessor(bv_ibm, FLOAT, len(bones), "MAT4")

    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    bone_node_offset = 2
    children_map = defaultdict(list)
    for i, b in enumerate(bones):
        if b["parent"] >= 0:
            children_map[b["parent"]].append(bone_node_offset + i)

    nodes = [
        {"name": "Armature", "children": [1, bone_node_offset]},
        {"name": "MaleHuman_6ft", "mesh": 0, "skin": 0},
    ]

    for i, b in enumerate(bones):
        rel_t = b["pos"] if b["parent"] < 0 else (b["pos"] - bones[b["parent"]]["pos"])
        node = {
            "name": b["name"],
            "translation": [float(rel_t[0]), float(rel_t[1]), float(rel_t[2])],
        }
        if children_map[i]:
            node["children"] = children_map[i]
        nodes.append(node)

    joint_node_indices = [bone_node_offset + i for i in range(len(bones))]

    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "Procedural Human Male 6ft Generator (Mixamo-compatible)",
        },
        "scene": 0,
        "scenes": [{"name": "Scene", "nodes": [0]}],
        "nodes": nodes,
        "materials": [
            {
                "name": "HumanClayMaterial",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.76, 0.65, 0.56, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.62,
                },
                "doubleSided": False,
            }
        ],
        "meshes": [
            {
                "name": "MaleHumanMesh",
                "primitives": [
                    {
                        "attributes": {
                            "POSITION": acc_pos,
                            "NORMAL": acc_nrm,
                            "TEXCOORD_0": acc_uv,
                            "JOINTS_0": acc_jnt,
                            "WEIGHTS_0": acc_wgt,
                        },
                        "indices": acc_idx,
                        "material": 0,
                        "mode": 4,
                    }
                ],
            }
        ],
        "skins": [
            {
                "name": "MixamoSkeleton",
                "inverseBindMatrices": acc_ibm,
                "skeleton": bone_node_offset,
                "joints": joint_node_indices,
            }
        ],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_buf)}],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)

    with open(filepath, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_length))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_buf), 0x004E4942))
        f.write(bin_buf)

    return total_length


def main():
    print("Building base all-quad anatomical male mesh (6'0\" = 1.8288 m)...")
    base_mesh = build_human_base_mesh()
    mesh, scale, y_min, base_info, final_info = refine_and_normalize_mesh(
        base_mesh, subdiv_levels=1
    )
    print(f"  Base mesh:   {base_info}")
    print(f"  Subdiv mesh: {final_info}")

    print("Building 65-bone Mixamo skeleton...")
    bones = build_mixamo_skeleton(scale=scale, y_shift=y_min)

    print("Computing region-aware Laplacian-diffused blend weights...")
    joints, weights = compute_skin_weights(mesh, bones)

    print("Triangulating & computing smooth vertex normals...")
    V, N, UV, F = triangulate_and_compute_attributes(mesh)

    out_path = "/Users/markv/hooman/human_male_6ft.glb"
    size_bytes = export_glb(out_path, V, N, UV, F, joints, weights, bones)

    mins = V.min(axis=0)
    maxs = V.max(axis=0)
    print(f"\nExported: {out_path} ({size_bytes / 1024:.1f} KB)")
    print(f"  Vertices:  {len(V)} (all referenced!)")
    print(f"  Triangles: {len(F)}")
    print(f"  Bones:     {len(bones)}")
    print(f"  BBox min:  [{mins[0]:.4f}, {mins[1]:.4f}, {mins[2]:.4f}] m")
    print(f"  BBox max:  [{maxs[0]:.4f}, {maxs[1]:.4f}, {maxs[2]:.4f}] m")
    print(f"  Height:    {maxs[1] - mins[1]:.4f} m (target: {HEIGHT:.4f} m = 6'0\")")
    print(f"  Arm span:  {maxs[0] - mins[0]:.4f} m")
    print(f"  Volume:    {final_info['volume_m3'] * 1000:.1f} L (~{final_info['volume_m3'] * 1010:.1f} kg)")
    print(f"  Weight sum range: [{weights.sum(axis=1).min():.6f}, {weights.sum(axis=1).max():.6f}]")


if __name__ == "__main__":
    main()
