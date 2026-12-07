#!/usr/bin/env python3
"""
Builds the 100% self-contained interactive HTML/WebGL viewer (`viewer.html`)
by embedding `human_male_6ft.glb` as base64 (while also supporting live HTTP
fetching and drag-and-drop of any .glb file).

Zero external CDN dependencies — works offline and directly over file://.
"""

import base64
from pathlib import Path

GLB_PATH = Path("/Users/markv/hooman/human_male_6ft.glb")
OUT_PATH = Path("/Users/markv/hooman/viewer.html")

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>6'0" Male Human Model — Interactive GLB &amp; Mixamo Rig Viewer</title>
<style>
  :root {
    --bg: #11161f;
    --panel: rgba(20, 26, 36, 0.90);
    --panel-border: rgba(255, 255, 255, 0.10);
    --text: #e6ebf2;
    --muted: #8b97a8;
    --accent: #4c9aff;
    --accent-hover: #6ab0ff;
    --btn: rgba(255, 255, 255, 0.07);
    --btn-hover: rgba(255, 255, 255, 0.14);
    --danger: #e5534b;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%; height: 100%; overflow: hidden;
    background: radial-gradient(circle at 42% 38%, #222b3a 0%, #121721 68%, #0b0e14 100%);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    font-size: 13px;
    user-select: none;
  }
  #stage {
    position: fixed; inset: 0;
    cursor: grab;
  }
  #stage.dragging { cursor: grabbing; }
  #glCanvas, #hudCanvas {
    position: absolute; inset: 0;
    width: 100%; height: 100%; display: block;
  }
  #hudCanvas { pointer-events: none; }

  /* Top-left title badge */
  #header {
    position: fixed; top: 14px; left: 16px; z-index: 10;
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 10px;
    padding: 10px 14px;
    backdrop-filter: blur(10px);
    pointer-events: auto;
  }
  #header h1 { font-size: 14px; font-weight: 650; letter-spacing: 0.2px; }
  #header .sub { font-size: 11.5px; color: var(--muted); margin-top: 2px; }

  /* Bottom-left HUD stats & controls */
  #stats {
    position: fixed; bottom: 14px; left: 16px; z-index: 10;
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 10px;
    padding: 9px 13px;
    backdrop-filter: blur(10px);
    font-size: 11.5px;
    line-height: 1.55;
    color: var(--muted);
  }
  #stats strong { color: var(--text); font-weight: 600; }

  /* Right collapsible control sidebar */
  #sidebar {
    position: fixed; top: 14px; right: 14px; bottom: 14px; width: 318px; z-index: 15;
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 12px;
    backdrop-filter: blur(12px);
    display: flex; flex-direction: column;
    overflow: hidden;
    box-shadow: 0 12px 36px rgba(0, 0, 0, 0.42);
    transition: transform 0.22s ease;
  }
  #sidebar.collapsed { transform: translateX(338px); }
  #toggleSidebar {
    position: fixed; top: 18px; right: 18px; z-index: 14;
    background: var(--panel); color: var(--text);
    border: 1px solid var(--panel-border);
    border-radius: 8px; padding: 7px 11px; cursor: pointer;
    font-size: 12px; backdrop-filter: blur(10px);
  }
  .sb-header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 11px 14px;
    border-bottom: 1px solid var(--panel-border);
    font-weight: 650; font-size: 13px;
  }
  .sb-header button {
    background: var(--btn); color: var(--muted); border: none;
    border-radius: 6px; padding: 4px 8px; cursor: pointer; font-size: 11.5px;
  }
  .sb-header button:hover { background: var(--btn-hover); color: var(--text); }
  .sb-scroll {
    flex: 1; overflow-y: auto; padding: 10px 14px 16px;
  }
  .sb-scroll::-webkit-scrollbar { width: 6px; }
  .sb-scroll::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.16); border-radius: 3px; }

  .section {
    margin-bottom: 14px;
    padding-bottom: 12px;
    border-bottom: 1px solid rgba(255,255,255,0.07);
  }
  .section:last-child { border-bottom: none; margin-bottom: 0; }
  .sec-title {
    font-size: 11px; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.7px; color: var(--muted);
    margin-bottom: 8px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .btn-grid {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px;
  }
  .btn-grid-2 {
    display: grid; grid-template-columns: repeat(2, 1fr); gap: 5px;
  }
  button.ctrl {
    background: var(--btn); color: var(--text);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 6px; padding: 6px 7px;
    font-size: 11.5px; cursor: pointer;
    transition: background 0.14s, border-color 0.14s;
    text-align: center;
  }
  button.ctrl:hover { background: var(--btn-hover); }
  button.ctrl.active {
    background: rgba(76, 154, 255, 0.24);
    border-color: var(--accent);
    color: #fff;
  }
  button.ctrl.danger:hover {
    background: rgba(229, 83, 75, 0.25);
    border-color: var(--danger);
  }

  select {
    width: 100%; background: rgba(12, 16, 24, 0.85); color: var(--text);
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 6px; padding: 6px 8px; font-size: 12px;
    margin-bottom: 8px; outline: none;
  }
  select:focus { border-color: var(--accent); }

  .slider-row {
    display: grid; grid-template-columns: 20px 1fr 44px;
    align-items: center; gap: 8px; margin-bottom: 6px;
  }
  .slider-row label { font-weight: 600; font-size: 11.5px; color: var(--muted); }
  .slider-row .val {
    text-align: right; font-variant-numeric: tabular-nums;
    font-size: 11.5px; color: var(--text);
  }
  input[type="range"] {
    -webkit-appearance: none; appearance: none;
    width: 100%; height: 4px; border-radius: 2px;
    background: rgba(255,255,255,0.16); outline: none;
  }
  input[type="range"]::-webkit-slider-thumb {
    -webkit-appearance: none; appearance: none;
    width: 13px; height: 13px; border-radius: 50%;
    background: var(--accent); cursor: pointer;
    border: 2px solid #fff;
  }

  .check-row {
    display: flex; align-items: center; justify-content: space-between;
    padding: 4px 0; font-size: 12px; color: var(--text);
  }
  .check-row input[type="checkbox"] {
    width: 15px; height: 15px; accent-color: var(--accent); cursor: pointer;
  }

  .swatches {
    display: flex; gap: 7px; margin-top: 6px;
  }
  .swatch {
    width: 24px; height: 24px; border-radius: 50%; cursor: pointer;
    border: 2px solid rgba(255,255,255,0.2);
    transition: transform 0.12s, border-color 0.12s;
  }
  .swatch:hover { transform: scale(1.1); }
  .swatch.active { border-color: #fff; box-shadow: 0 0 0 2px var(--accent); }

  #dropOverlay {
    position: fixed; inset: 0; z-index: 50;
    background: rgba(15, 22, 34, 0.85);
    border: 3px dashed var(--accent);
    display: none; align-items: center; justify-content: center;
    font-size: 20px; font-weight: 650; color: #fff;
    pointer-events: none;
  }
  #dropOverlay.visible { display: flex; }

  .legend-bar {
    height: 8px; border-radius: 4px; margin-top: 5px;
    background: linear-gradient(90deg, #253b6e 0%, #26a0da 33%, #f4d03f 66%, #e74c3c 100%);
  }
  .legend-labels {
    display: flex; justify-content: space-between;
    font-size: 10px; color: var(--muted); margin-top: 2px;
  }
</style>
</head>
<body>

<div id="stage">
  <canvas id="glCanvas"></canvas>
  <canvas id="hudCanvas"></canvas>
</div>

<div id="header">
  <h1>6'0" Male Human — Mixamo Rig Viewer</h1>
  <div class="sub">Self-contained WebGL GLB 2.0 Poser &amp; Skin-Weight Inspector</div>
</div>

<div id="stats">
  <div><strong id="stModel">Loading model...</strong></div>
  <div id="stGeom">—</div>
  <div>Drag: Orbit &middot; Right/Shift-Drag: Pan &middot; Scroll: Zoom &middot; Click Joint: Select Bone</div>
</div>

<button id="toggleSidebar" title="Show Controls">Controls &#9776;</button>

<aside id="sidebar">
  <div class="sb-header">
    <span>Interactive Controls</span>
    <button id="hideSidebar">Hide &times;</button>
  </div>
  <div class="sb-scroll">

    <!-- Animations -->
    <div class="section">
      <div class="sec-title">
        <span>Live Animation</span>
        <button class="ctrl" id="btnPlayPause" style="padding:2px 8px;font-size:11px;">Pause</button>
      </div>
      <div class="btn-grid" id="animButtons">
        <button class="ctrl active" data-anim="none">Pose Only</button>
        <button class="ctrl" data-anim="idle">Breathing</button>
        <button class="ctrl" data-anim="walk">Walk</button>
        <button class="ctrl" data-anim="run">Run</button>
        <button class="ctrl" data-anim="wave">Wave</button>
        <button class="ctrl" data-anim="squat">Squat</button>
      </div>
      <div class="slider-row" style="margin-top:8px; grid-template-columns: 44px 1fr 38px;">
        <label>Speed</label>
        <input type="range" id="animSpeed" min="0.2" max="2.5" step="0.05" value="1.0" />
        <span class="val" id="animSpeedVal">1.0x</span>
      </div>
    </div>

    <!-- Preset Poses -->
    <div class="section">
      <div class="sec-title"><span>Preset Poses</span></div>
      <div class="btn-grid" id="poseButtons">
        <button class="ctrl active" data-pose="tpose">T-Pose</button>
        <button class="ctrl" data-pose="apose">A-Pose</button>
        <button class="ctrl" data-pose="wave">Wave</button>
        <button class="ctrl" data-pose="run">Stride</button>
        <button class="ctrl" data-pose="squat">Squat</button>
        <button class="ctrl" data-pose="victory">Victory</button>
      </div>
    </div>

    <!-- Interactive Bone Poser -->
    <div class="section">
      <div class="sec-title">
        <span>Bone Poser (65 Mixamo Bones)</span>
      </div>
      <select id="boneSelect"></select>
      <div id="boneHint" style="font-size:10.5px;color:var(--muted);margin:-4px 0 7px;line-height:1.35;"></div>
      <div class="slider-row">
        <label style="color:#f07178;">X</label>
        <input type="range" id="rotX" min="-160" max="160" step="1" value="0" />
        <span class="val" id="rotXVal">0&deg;</span>
      </div>
      <div class="slider-row">
        <label style="color:#c3e88d;">Y</label>
        <input type="range" id="rotY" min="-160" max="160" step="1" value="0" />
        <span class="val" id="rotYVal">0&deg;</span>
      </div>
      <div class="slider-row">
        <label style="color:#82aaff;">Z</label>
        <input type="range" id="rotZ" min="-160" max="160" step="1" value="0" />
        <span class="val" id="rotZVal">0&deg;</span>
      </div>
      <div class="check-row">
        <label for="chkMirror">Mirror Left &harr; Right</label>
        <input type="checkbox" id="chkMirror" />
      </div>
      <div class="btn-grid-2" style="margin-top:6px;">
        <button class="ctrl" id="btnResetBone">Reset Bone</button>
        <button class="ctrl danger" id="btnResetAll">Reset All (T-Pose)</button>
      </div>
    </div>

    <!-- Display & Inspection -->
    <div class="section">
      <div class="sec-title"><span>Display &amp; Inspection</span></div>
      <div class="check-row">
        <label for="chkSkeleton">Show Skeleton &amp; Joints</label>
        <input type="checkbox" id="chkSkeleton" checked />
      </div>
      <div class="check-row">
        <label for="chkWeights">Skin-Weight Heatmap (Selected Bone)</label>
        <input type="checkbox" id="chkWeights" />
      </div>
      <div id="weightLegend" style="display:none; margin-bottom:6px;">
        <div class="legend-bar"></div>
        <div class="legend-labels"><span>0.0 (None)</span><span>0.5</span><span>1.0 (Full)</span></div>
      </div>
      <div class="check-row">
        <label for="chkWireframe">Wireframe Overlay</label>
        <input type="checkbox" id="chkWireframe" />
      </div>
      <div class="check-row">
        <label for="chkGrid">Floor Grid &amp; 6'0" Scale Bar</label>
        <input type="checkbox" id="chkGrid" checked />
      </div>
      <div class="check-row">
        <label for="chkSpin">Auto-Rotate Turntable</label>
        <input type="checkbox" id="chkSpin" />
      </div>

      <div style="margin-top:8px; font-size:11.5px; color:var(--muted);">Material Finish</div>
      <div class="swatches" id="matSwatches">
        <div class="swatch active" data-rgb="0.77,0.66,0.57" data-spec="0.18" style="background:#c4a891;" title="Warm Clay"></div>
        <div class="swatch" data-rgb="0.86,0.87,0.89" data-spec="0.32" style="background:#dbdee3;" title="Sculptor Marble"></div>
        <div class="swatch" data-rgb="0.62,0.47,0.34" data-spec="0.55" style="background:#9e7857;" title="Cast Bronze"></div>
        <div class="swatch" data-rgb="0.48,0.55,0.64" data-spec="0.28" style="background:#7a8ca3;" title="Studio Slate"></div>
      </div>
    </div>

    <!-- Camera Presets -->
    <div class="section">
      <div class="sec-title"><span>Camera Views</span></div>
      <div class="btn-grid" id="camButtons">
        <button class="ctrl" data-cam="front">Front</button>
        <button class="ctrl" data-cam="threeq">3/4 View</button>
        <button class="ctrl" data-cam="side">Side</button>
        <button class="ctrl" data-cam="back">Back</button>
        <button class="ctrl" data-cam="head">Head</button>
        <button class="ctrl" data-cam="hand">Left Hand</button>
      </div>
    </div>

    <!-- Load Custom GLB -->
    <div class="section">
      <div class="sec-title"><span>Load Custom GLB</span></div>
      <input type="file" id="fileInput" accept=".glb" style="display:none;" />
      <button class="ctrl" id="btnLoadFile" style="width:100%;">Open .glb File (or Drag &amp; Drop)</button>
    </div>

  </div>
</aside>

<div id="dropOverlay">Drop .glb file to load &amp; inspect</div>

<script>
// Embedded human_male_6ft.glb (base64) for 100% offline / file:// standalone usage
const EMBEDDED_GLB_B64 = "__EMBEDDED_GLB_B64__";

(function () {
  "use strict";

  // =========================================================================
  // 1. COMPACT COLUMN-MAJOR MAT4 / VEC3 MATH
  // =========================================================================
  function mat4Identity(out = new Float32Array(16)) {
    out.fill(0);
    out[0] = out[5] = out[10] = out[15] = 1;
    return out;
  }

  function mat4Mul(out, a, b) {
    for (let c = 0; c < 4; c++) {
      const b0 = b[c * 4], b1 = b[c * 4 + 1], b2 = b[c * 4 + 2], b3 = b[c * 4 + 3];
      out[c * 4 + 0] = a[0] * b0 + a[4] * b1 + a[8] * b2 + a[12] * b3;
      out[c * 4 + 1] = a[1] * b0 + a[5] * b1 + a[9] * b2 + a[13] * b3;
      out[c * 4 + 2] = a[2] * b0 + a[6] * b1 + a[10] * b2 + a[14] * b3;
      out[c * 4 + 3] = a[3] * b0 + a[7] * b1 + a[11] * b2 + a[15] * b3;
    }
    return out;
  }

  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    const m = new Float32Array(16);
    m[0] = f / aspect;
    m[5] = f;
    m[10] = (far + near) * nf;
    m[11] = -1;
    m[14] = 2 * far * near * nf;
    return m;
  }

  function mat4LookAt(eye, target, up) {
    let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
    let zl = Math.hypot(zx, zy, zz) || 1;
    zx /= zl; zy /= zl; zz /= zl;

    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    let xl = Math.hypot(xx, xy, xz) || 1;
    xx /= xl; xy /= xl; xz /= xl;

    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;

    const m = new Float32Array(16);
    m[0] = xx; m[1] = yx; m[2] = zx; m[3] = 0;
    m[4] = xy; m[5] = yy; m[6] = zy; m[7] = 0;
    m[8] = xz; m[9] = yz; m[10] = zz; m[11] = 0;
    m[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
    m[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
    m[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
    m[15] = 1;
    return m;
  }

  // Matches Python R = Rz * Ry * Rx (column-major)
  function mat4FromTransEuler(out, tx, ty, tz, rxDeg, ryDeg, rzDeg) {
    const D2R = Math.PI / 180;
    const rx = rxDeg * D2R, ry = ryDeg * D2R, rz = rzDeg * D2R;
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const cz = Math.cos(rz), sz = Math.sin(rz);

    // Row-major entries of Rz * Ry * Rx:
    const r00 = cz * cy;
    const r01 = cz * sy * sx - sz * cx;
    const r02 = cz * sy * cx + sz * sx;
    const r10 = sz * cy;
    const r11 = sz * sy * sx + cz * cx;
    const r12 = sz * sy * cx - cz * sx;
    const r20 = -sy;
    const r21 = cy * sx;
    const r22 = cy * cx;

    out[0] = r00; out[1] = r10; out[2] = r20; out[3] = 0;
    out[4] = r01; out[5] = r11; out[6] = r21; out[7] = 0;
    out[8] = r02; out[9] = r12; out[10] = r22; out[11] = 0;
    out[12] = tx; out[13] = ty; out[14] = tz; out[15] = 1;
    return out;
  }

  // =========================================================================
  // 2. GLB 2.0 BINARY PARSER
  // =========================================================================
  const COMP_SIZE = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  const COMP_ARRAY = {
    5120: Int8Array, 5121: Uint8Array, 5122: Int16Array,
    5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array
  };
  const TYPE_COMPS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

  function parseGLB(arrayBuffer, filename = "human_male_6ft.glb") {
    const dv = new DataView(arrayBuffer);
    const magic = dv.getUint32(0, true);
    const version = dv.getUint32(4, true);
    if (magic !== 0x46546c67 || version !== 2) {
      throw new Error("Invalid GLB 2.0 file");
    }

    let offset = 12;
    const jsonLen = dv.getUint32(offset, true);
    const jsonType = dv.getUint32(offset + 4, true);
    if (jsonType !== 0x4e4f534a) throw new Error("Missing JSON chunk");
    const jsonStr = new TextDecoder().decode(new Uint8Array(arrayBuffer, offset + 8, jsonLen));
    const gltf = JSON.parse(jsonStr);
    offset += 8 + jsonLen;

    const binLen = dv.getUint32(offset, true);
    const binType = dv.getUint32(offset + 4, true);
    if (binType !== 0x004e4942) throw new Error("Missing BIN chunk");
    const binStart = offset + 8;

    function readAccessor(accIdx) {
      const acc = gltf.accessors[accIdx];
      const bv = gltf.bufferViews[acc.bufferView];
      const comps = TYPE_COMPS[acc.type];
      const cSize = COMP_SIZE[acc.componentType];
      const TypedArr = COMP_ARRAY[acc.componentType];
      const byteOffset = binStart + (bv.byteOffset || 0) + (acc.byteOffset || 0);
      const stride = bv.byteStride || (comps * cSize);
      const count = acc.count;

      if (stride === comps * cSize && (byteOffset % cSize === 0)) {
        return new TypedArr(arrayBuffer.slice(byteOffset, byteOffset + count * comps * cSize));
      }
      const out = new TypedArr(count * comps);
      const src = new DataView(arrayBuffer);
      for (let i = 0; i < count; i++) {
        const base = byteOffset + i * stride;
        for (let k = 0; k < comps; k++) {
          const p = base + k * cSize;
          if (acc.componentType === 5126) out[i * comps + k] = src.getFloat32(p, true);
          else if (acc.componentType === 5123) out[i * comps + k] = src.getUint16(p, true);
          else if (acc.componentType === 5125) out[i * comps + k] = src.getUint32(p, true);
          else if (acc.componentType === 5121) out[i * comps + k] = src.getUint8(p);
          else if (acc.componentType === 5122) out[i * comps + k] = src.getInt16(p, true);
          else out[i * comps + k] = src.getInt8(p);
        }
      }
      return out;
    }

    const prim = gltf.meshes[0].primitives[0];
    const attrs = prim.attributes;
    const positions = new Float32Array(readAccessor(attrs.POSITION));
    const normals = attrs.NORMAL !== undefined
      ? new Float32Array(readAccessor(attrs.NORMAL))
      : computeNormals(positions, readAccessor(prim.indices));
    const rawIdx = readAccessor(prim.indices);
    const indices = rawIdx instanceof Uint32Array ? rawIdx : new Uint32Array(rawIdx);

    let joints = null, weights = null, bones = [], ibms = [];
    if (gltf.skins && gltf.skins.length > 0 && attrs.JOINTS_0 !== undefined) {
      const rawJ = readAccessor(attrs.JOINTS_0);
      joints = new Uint16Array(rawJ);
      weights = new Float32Array(readAccessor(attrs.WEIGHTS_0));

      const skin = gltf.skins[0];
      const ibmData = new Float32Array(readAccessor(skin.inverseBindMatrices));
      const jointNodes = skin.joints;
      const nodeToJoint = new Map();
      jointNodes.forEach((nid, ji) => nodeToJoint.set(nid, ji));

      const parents = new Int32Array(jointNodes.length).fill(-1);
      jointNodes.forEach((nid, ji) => {
        const ch = gltf.nodes[nid].children || [];
        for (const c of ch) {
          if (nodeToJoint.has(c)) parents[nodeToJoint.get(c)] = ji;
        }
      });

      bones = jointNodes.map((nid, ji) => {
        const node = gltf.nodes[nid];
        const t = node.translation || [0, 0, 0];
        return {
          idx: ji,
          name: node.name || `Bone_${ji}`,
          parent: parents[ji],
          translation: [t[0], t[1], t[2]],
        };
      });

      for (let ji = 0; ji < jointNodes.length; ji++) {
        ibms.push(ibmData.slice(ji * 16, ji * 16 + 16));
      }
    }

    // Build unique edge index buffer for clean wireframe overlay
    const edgeSet = new Set();
    const edgeList = [];
    for (let t = 0; t < indices.length; t += 3) {
      const tri = [indices[t], indices[t + 1], indices[t + 2]];
      for (let k = 0; k < 3; k++) {
        const u = tri[k], v = tri[(k + 1) % 3];
        const a = u < v ? u : v, b = u < v ? v : u;
        const key = a * 1000003 + b;
        if (!edgeSet.has(key)) {
          edgeSet.add(key);
          edgeList.push(a, b);
        }
      }
    }

    // Compute bounds
    let minY = Infinity, maxY = -Infinity, minX = Infinity, maxX = -Infinity;
    for (let i = 0; i < positions.length; i += 3) {
      if (positions[i] < minX) minX = positions[i];
      if (positions[i] > maxX) maxX = positions[i];
      if (positions[i + 1] < minY) minY = positions[i + 1];
      if (positions[i + 1] > maxY) maxY = positions[i + 1];
    }

    return {
      filename,
      vertexCount: positions.length / 3,
      triCount: indices.length / 3,
      restPos: positions,
      restNorm: normals,
      posedPos: new Float32Array(positions),
      posedNorm: new Float32Array(normals),
      weightVis: new Float32Array(positions.length / 3),
      indices,
      edgeIndices: new Uint32Array(edgeList),
      joints,
      weights,
      bones,
      ibms,
      height: maxY - minY,
      armSpan: maxX - minX,
      minY,
    };
  }

  function computeNormals(pos, idx) {
    const n = new Float32Array(pos.length);
    for (let i = 0; i < idx.length; i += 3) {
      const a = idx[i] * 3, b = idx[i + 1] * 3, c = idx[i + 2] * 3;
      const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2];
      const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      n[a] += nx; n[a + 1] += ny; n[a + 2] += nz;
      n[b] += nx; n[b + 1] += ny; n[b + 2] += nz;
      n[c] += nx; n[c + 1] += ny; n[c + 2] += nz;
    }
    for (let i = 0; i < n.length; i += 3) {
      const l = Math.hypot(n[i], n[i + 1], n[i + 2]) || 1;
      n[i] /= l; n[i + 1] /= l; n[i + 2] /= l;
    }
    return n;
  }

  function b64ToArrayBuffer(b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }

  // =========================================================================
  // 3. WEBGL STUDIO RENDERER
  // =========================================================================
  const glCanvas = document.getElementById("glCanvas");
  const hudCanvas = document.getElementById("hudCanvas");
  const hudCtx = hudCanvas.getContext("2d");

  const gl = glCanvas.getContext("webgl2", { antialias: true, alpha: true })
          || glCanvas.getContext("webgl", { antialias: true, alpha: true });
  if (!gl) {
    alert("WebGL is required to run the interactive 3D viewer.");
    return;
  }
  const isWebGL2 = (typeof WebGL2RenderingContext !== "undefined") && (gl instanceof WebGL2RenderingContext);
  if (!isWebGL2) gl.getExtension("OES_element_index_uint");

  function compileShader(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(sh));
    }
    return sh;
  }
  function createProgram(vsSrc, fsSrc) {
    const prog = gl.createProgram();
    gl.attachShader(prog, compileShader(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compileShader(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(prog));
    }
    return prog;
  }

  // Mesh shader (3-point studio PBR-like shading + optional skin-weight heatmap)
  const meshProg = createProgram(`
    attribute vec3 aPos;
    attribute vec3 aNorm;
    attribute float aWeightVis;
    uniform mat4 uVP;
    varying vec3 vPos;
    varying vec3 vNorm;
    varying float vWeight;
    void main() {
      vPos = aPos;
      vNorm = aNorm;
      vWeight = aWeightVis;
      gl_Position = uVP * vec4(aPos, 1.0);
    }
  `, `
    precision highp float;
    varying vec3 vPos;
    varying vec3 vNorm;
    varying float vWeight;
    uniform vec3 uCamPos;
    uniform vec3 uBaseColor;
    uniform float uSpecStrength;
    uniform float uShowWeights;

    vec3 heatColor(float t) {
      vec3 c0 = vec3(0.14, 0.23, 0.43);
      vec3 c1 = vec3(0.15, 0.63, 0.85);
      vec3 c2 = vec3(0.96, 0.82, 0.25);
      vec3 c3 = vec3(0.92, 0.27, 0.22);
      if (t < 0.33) return mix(c0, c1, t / 0.33);
      if (t < 0.66) return mix(c1, c2, (t - 0.33) / 0.33);
      return mix(c2, c3, (t - 0.66) / 0.34);
    }

    void main() {
      vec3 N = normalize(vNorm);
      vec3 V = normalize(uCamPos - vPos);

      vec3 lKey  = normalize(vec3(0.55, 0.72, 0.58));
      vec3 lFill = normalize(vec3(-0.70, 0.28, 0.45));
      vec3 lRim  = normalize(vec3(0.05, 0.42, -0.90));

      float dKey  = max(dot(N, lKey), 0.0);
      float dFill = max(dot(N, lFill), 0.0);
      float dRim  = max(dot(N, lRim), 0.0);

      vec3 H = normalize(lKey + V);
      float spec = pow(max(dot(N, H), 0.0), 34.0) * uSpecStrength;
      float fresnel = pow(1.0 - max(dot(N, V), 0.0), 3.2) * 0.22;

      // Hemisphere ambient (warm sky / cool ground bounce)
      vec3 hemi = mix(vec3(0.16, 0.19, 0.25), vec3(0.32, 0.34, 0.38), N.y * 0.5 + 0.5);

      vec3 albedo = mix(uBaseColor, heatColor(clamp(vWeight, 0.0, 1.0)), uShowWeights);
      vec3 lit = albedo * (hemi + dKey * vec3(0.86, 0.83, 0.79) + dFill * vec3(0.24, 0.29, 0.38) + dRim * vec3(0.22, 0.26, 0.34))
               + vec3(1.0, 0.96, 0.92) * spec
               + vec3(0.55, 0.72, 0.95) * fresnel * (0.4 + 0.6 * dRim);

      // Subtle gamma curve
      lit = pow(clamp(lit, 0.0, 1.0), vec3(1.0 / 1.08));
      gl_FragColor = vec4(lit, 1.0);
    }
  `);

  // Simple line shader (for grid, 6ft scale bar, wireframe)
  const lineProg = createProgram(`
    attribute vec3 aPos;
    attribute vec4 aCol;
    uniform mat4 uVP;
    varying vec4 vCol;
    void main() {
      vCol = aCol;
      gl_Position = uVP * vec4(aPos, 1.0);
    }
  `, `
    precision mediump float;
    varying vec4 vCol;
    void main() { gl_FragColor = vCol; }
  `);

  // Build studio floor grid & 6'0" (1.8288 m) height gauge
  function buildGridBuffers() {
    const pos = [], col = [];
    const pushLine = (x0, y0, z0, x1, y1, z1, r, g, b, a) => {
      pos.push(x0, y0, z0, x1, y1, z1);
      col.push(r, g, b, a, r, g, b, a);
    };
    const ext = 2.0, step = 0.25;
    for (let v = -ext; v <= ext + 1e-4; v += step) {
      const major = Math.abs(v - Math.round(v)) < 1e-3;
      const isAxis = Math.abs(v) < 1e-3;
      const a = isAxis ? 0.42 : (major ? 0.22 : 0.09);
      const c = isAxis ? 0.75 : 0.65;
      pushLine(v, 0, -ext, v, 0, ext, c, c + 0.05, c + 0.12, a);
      pushLine(-ext, 0, v, ext, 0, v, c, c + 0.05, c + 0.12, a);
    }
    // 6'0" (1.8288 m) vertical height reference pole on the left (-1.15m)
    const rx = -1.12, rz = 0.0, H = 1.8288;
    pushLine(rx, 0, rz, rx, H, rz, 0.30, 0.62, 1.0, 0.55);
    for (let ft = 0; ft <= 6; ft++) {
      const y = ft * 0.3048;
      const tick = (ft === 0 || ft === 6) ? 0.10 : 0.05;
      pushLine(rx - tick, y, rz, rx + tick, y, rz, 0.30, 0.62, 1.0, 0.70);
    }
    // Soft shadow rings under feet
    const segs = 36, rad = 0.34;
    for (let i = 0; i < segs; i++) {
      const a0 = (i / segs) * Math.PI * 2, a1 = ((i + 1) / segs) * Math.PI * 2;
      pushLine(Math.cos(a0) * rad, 0.001, Math.sin(a0) * rad,
               Math.cos(a1) * rad, 0.001, Math.sin(a1) * rad, 0.3, 0.55, 0.9, 0.25);
    }

    const pBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, pBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.STATIC_DRAW);

    const cBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, cBuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(col), gl.STATIC_DRAW);

    return { pBuf, cBuf, count: pos.length / 3 };
  }
  const gridGeo = buildGridBuffers();

  // Dynamic mesh GL buffers
  const meshBufs = {
    pos: gl.createBuffer(),
    norm: gl.createBuffer(),
    wvis: gl.createBuffer(),
    idx: gl.createBuffer(),
    edgeIdx: gl.createBuffer(),
  };

  // =========================================================================
  // 4. POSE PRESETS, PROCEDURAL ANIMATIONS & SKELETAL SKINNING
  // =========================================================================
  const POSES = {
    tpose: { rootOffset: [0, 0, 0], rots: {} },
    apose: {
      rootOffset: [0, 0, 0],
      rots: {
        "mixamorig:LeftShoulder": [0, 0, -5],
        "mixamorig:RightShoulder": [0, 0, 5],
        "mixamorig:LeftArm": [0, 0, -56],
        "mixamorig:RightArm": [0, 0, 56],
        // Anatomical elbow hinge: LeftForeArm -Y bends forward, RightForeArm +Y bends forward
        "mixamorig:LeftForeArm": [0, -16, 0],
        "mixamorig:RightForeArm": [0, 16, 0],
        "mixamorig:LeftHandIndex1": [0, 0, -20], "mixamorig:LeftHandIndex2": [0, 0, -30],
        "mixamorig:LeftHandMiddle1": [0, 0, -24], "mixamorig:LeftHandMiddle2": [0, 0, -34],
        "mixamorig:LeftHandRing1": [0, 0, -28], "mixamorig:LeftHandRing2": [0, 0, -36],
        "mixamorig:LeftHandPinky1": [0, 0, -32], "mixamorig:LeftHandPinky2": [0, 0, -36],
        "mixamorig:RightHandIndex1": [0, 0, 20], "mixamorig:RightHandIndex2": [0, 0, 30],
        "mixamorig:RightHandMiddle1": [0, 0, 24], "mixamorig:RightHandMiddle2": [0, 0, 34],
        "mixamorig:RightHandRing1": [0, 0, 28], "mixamorig:RightHandRing2": [0, 0, 36],
        "mixamorig:RightHandPinky1": [0, 0, 32], "mixamorig:RightHandPinky2": [0, 0, 36],
      },
    },
    wave: {
      rootOffset: [0, 0, 0],
      rots: {
        "mixamorig:Spine": [0, 0, 5],
        "mixamorig:Spine1": [0, 0, 4],
        "mixamorig:Head": [-4, -8, -6],
        "mixamorig:LeftShoulder": [0, 0, 14],
        // External shoulder rotation (-85 X turns palm forward) + true elbow hinge (-82 Y)
        "mixamorig:LeftArm": [-85, 0, 26],
        "mixamorig:LeftForeArm": [0, -82, 0],
        "mixamorig:RightArm": [0, 0, 66],
        "mixamorig:RightForeArm": [0, 18, 0],
        "mixamorig:LeftUpLeg": [0, 0, 4],
        "mixamorig:RightUpLeg": [0, 0, -4],
      },
    },
    run: {
      rootOffset: [0, -0.05, 0],
      rots: {
        "mixamorig:Hips": [12, 0, 0],
        "mixamorig:Spine": [6, 9, 0],
        "mixamorig:Spine1": [4, 9, 0],
        "mixamorig:Head": [-14, -12, 0],
        "mixamorig:LeftArm": [0, 34, -66],
        "mixamorig:LeftForeArm": [0, -82, 0],
        "mixamorig:RightArm": [0, 38, 66],
        "mixamorig:RightForeArm": [0, 82, 0],
        "mixamorig:LeftUpLeg": [-48, 0, 0],
        "mixamorig:LeftLeg": [62, 0, 0],
        "mixamorig:LeftFoot": [-15, 0, 0],
        "mixamorig:RightUpLeg": [32, 0, 0],
        "mixamorig:RightLeg": [48, 0, 0],
        "mixamorig:RightFoot": [18, 0, 0],
      },
    },
    squat: {
      rootOffset: [0, -0.24, 0],
      rots: {
        "mixamorig:Spine": [18, 0, 0],
        "mixamorig:Spine1": [12, 0, 0],
        "mixamorig:Head": [-22, 0, 0],
        "mixamorig:LeftArm": [0, -68, -16],
        "mixamorig:LeftForeArm": [0, -24, 0],
        "mixamorig:RightArm": [0, 68, 16],
        "mixamorig:RightForeArm": [0, 24, 0],
        "mixamorig:LeftUpLeg": [-75, 0, 8],
        "mixamorig:LeftLeg": [98, 0, 0],
        "mixamorig:LeftFoot": [-23, 0, 0],
        "mixamorig:RightUpLeg": [-75, 0, -8],
        "mixamorig:RightLeg": [98, 0, 0],
        "mixamorig:RightFoot": [-23, 0, 0],
      },
    },
    victory: {
      rootOffset: [0, 0, 0],
      rots: {
        "mixamorig:Spine": [-6, 0, 0],
        "mixamorig:Spine1": [-6, 0, 0],
        "mixamorig:Head": [-12, 0, 0],
        "mixamorig:LeftShoulder": [0, 0, 16],
        "mixamorig:RightShoulder": [0, 0, -16],
        "mixamorig:LeftArm": [-68, 0, 50],
        "mixamorig:RightArm": [-68, 0, -50],
        "mixamorig:LeftForeArm": [0, -24, 0],
        "mixamorig:RightForeArm": [0, 24, 0],
        "mixamorig:LeftUpLeg": [0, 0, 8],
        "mixamorig:RightUpLeg": [0, 0, -8],
      },
    },
  };

  function evalProceduralAnim(animName, t) {
    const r = {};
    let rootOffset = [0, 0, 0];
    if (animName === "idle") {
      const b = Math.sin(t * 1.9);
      const sway = Math.sin(t * 0.95);
      r["mixamorig:Spine"] = [b * 1.6, sway * 1.5, sway * 1.2];
      r["mixamorig:Spine1"] = [b * 1.8, 0, 0];
      r["mixamorig:Head"] = [-b * 2.2, Math.sin(t * 0.6) * 6, -sway * 1.5];
      r["mixamorig:LeftShoulder"] = [0, 0, -4 + b * 2.2];
      r["mixamorig:RightShoulder"] = [0, 0, 4 - b * 2.2];
      r["mixamorig:LeftArm"] = [0, -4, -64 - b * 2.0];
      r["mixamorig:RightArm"] = [0, 4, 64 + b * 2.0];
      r["mixamorig:LeftForeArm"] = [0, -16, 0];
      r["mixamorig:RightForeArm"] = [0, 16, 0];
    } else if (animName === "walk") {
      const w = t * 4.4;
      const s = Math.sin(w), c = Math.cos(w);
      rootOffset = [0, Math.abs(s) * 0.025 - 0.015, 0];
      r["mixamorig:Hips"] = [3, s * 6, c * 2.5];
      r["mixamorig:Spine"] = [2, -s * 5, -c * 2];
      r["mixamorig:Spine1"] = [2, -s * 5, 0];
      r["mixamorig:Head"] = [-4, s * 4, 0];
      r["mixamorig:LeftUpLeg"] = [-s * 28, 0, 0];
      r["mixamorig:LeftLeg"] = [Math.max(0, -c) * 44 + 6, 0, 0];
      r["mixamorig:LeftFoot"] = [s * 12, 0, 0];
      r["mixamorig:RightUpLeg"] = [s * 28, 0, 0];
      r["mixamorig:RightLeg"] = [Math.max(0, c) * 44 + 6, 0, 0];
      r["mixamorig:RightFoot"] = [-s * 12, 0, 0];
      // Opposite arm swing + natural forward elbow flexion (Left -Y, Right +Y)
      r["mixamorig:LeftArm"] = [0, s * 22, -68];
      r["mixamorig:LeftForeArm"] = [0, -(Math.max(0, -s) * 28 + 14), 0];
      r["mixamorig:RightArm"] = [0, s * 22, 68];
      r["mixamorig:RightForeArm"] = [0, Math.max(0, s) * 28 + 14, 0];
    } else if (animName === "run") {
      const w = t * 7.2;
      const s = Math.sin(w), c = Math.cos(w);
      rootOffset = [0, Math.abs(s) * 0.055 - 0.045, 0];
      r["mixamorig:Hips"] = [10, s * 10, c * 3];
      r["mixamorig:Spine"] = [6, -s * 10, 0];
      r["mixamorig:Spine1"] = [4, -s * 8, 0];
      r["mixamorig:Head"] = [-14, s * 6, 0];
      r["mixamorig:LeftUpLeg"] = [-s * 48 - 6, 0, 0];
      r["mixamorig:LeftLeg"] = [Math.max(0, -c) * 76 + 18, 0, 0];
      r["mixamorig:LeftFoot"] = [s * 18, 0, 0];
      r["mixamorig:RightUpLeg"] = [s * 48 - 6, 0, 0];
      r["mixamorig:RightLeg"] = [Math.max(0, c) * 76 + 18, 0, 0];
      r["mixamorig:RightFoot"] = [-s * 18, 0, 0];
      r["mixamorig:LeftArm"] = [0, s * 40, -64];
      r["mixamorig:LeftForeArm"] = [0, -(74 - s * 14), 0];
      r["mixamorig:RightArm"] = [0, s * 40, 64];
      r["mixamorig:RightForeArm"] = [0, 74 + s * 14, 0];
    } else if (animName === "wave") {
      const w = Math.sin(t * 5.2);
      r["mixamorig:Spine"] = [0, 0, 4 + w * 2];
      r["mixamorig:Spine1"] = [0, 0, 3 + w * 2];
      r["mixamorig:Head"] = [-4, -8, -5 - w * 3];
      r["mixamorig:LeftShoulder"] = [0, 0, 14];
      // External shoulder rotation (-85 X) puts elbow hinge in the front plane!
      r["mixamorig:LeftArm"] = [-85, 0, 26];
      r["mixamorig:LeftForeArm"] = [0, -82 + w * 22, 0];
      r["mixamorig:LeftHand"] = [0, w * 12, 0];
      r["mixamorig:RightArm"] = [0, 0, 66];
      r["mixamorig:RightForeArm"] = [0, 18, 0];
    } else if (animName === "squat") {
      const u = 0.5 - 0.5 * Math.cos(t * 2.2);
      rootOffset = [0, -0.25 * u, 0];
      r["mixamorig:Spine"] = [18 * u, 0, 0];
      r["mixamorig:Spine1"] = [12 * u, 0, 0];
      r["mixamorig:Head"] = [-22 * u, 0, 0];
      r["mixamorig:LeftArm"] = [0, -68 * u, -62 + 46 * u];
      r["mixamorig:LeftForeArm"] = [0, -14 - 14 * u, 0];
      r["mixamorig:RightArm"] = [0, 68 * u, 62 - 46 * u];
      r["mixamorig:RightForeArm"] = [0, 14 + 14 * u, 0];
      r["mixamorig:LeftUpLeg"] = [-76 * u, 0, 8 * u];
      r["mixamorig:LeftLeg"] = [100 * u, 0, 0];
      r["mixamorig:LeftFoot"] = [-24 * u, 0, 0];
      r["mixamorig:RightUpLeg"] = [-76 * u, 0, -8 * u];
      r["mixamorig:RightLeg"] = [100 * u, 0, 0];
      r["mixamorig:RightFoot"] = [-24 * u, 0, 0];
    }
    return { rootOffset, rots: r };
  }

  // =========================================================================
  // 5. APPLICATION STATE
  // =========================================================================
  const state = {
    model: null,
    selectedBone: 0,
    manualRots: {},         // boneName -> [rx, ry, rz]
    targetRots: {},         // for smooth pose transitions
    currentRootOffset: [0, 0, 0],
    targetRootOffset: [0, 0, 0],
    anim: "none",
    animPlaying: true,
    animTime: 0,
    animSpeed: 1.0,
    mirror: false,
    showSkeleton: true,
    showWeights: false,
    showWireframe: false,
    showGrid: true,
    autoSpin: false,
    baseColor: [0.77, 0.66, 0.57],
    specStrength: 0.18,
    // Orbit camera
    yaw: 0.55,
    pitch: 0.14,
    dist: 3.15,
    target: [0, 0.92, 0],
    // Scratch skinning arrays
    worldMats: [],
    skinMats: [],
    jointScreenPos: [],     // [{x, y, z, idx}] for clicking joints
  };

  function setupModel(model) {
    state.model = model;
    state.manualRots = {};
    state.targetRots = {};
    state.currentRootOffset = [0, 0, 0];
    state.targetRootOffset = [0, 0, 0];
    state.selectedBone = 0;

    state.worldMats = model.bones.map(() => mat4Identity());
    state.skinMats = model.bones.map(() => mat4Identity());

    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.pos);
    gl.bufferData(gl.ARRAY_BUFFER, model.posedPos, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.norm);
    gl.bufferData(gl.ARRAY_BUFFER, model.posedNorm, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.wvis);
    gl.bufferData(gl.ARRAY_BUFFER, model.weightVis, gl.DYNAMIC_DRAW);

    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.idx);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, model.indices, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.edgeIdx);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, model.edgeIndices, gl.STATIC_DRAW);

    populateBoneSelect(model.bones);
    updateWeightVisBuffer();
    updateStatsHUD();
    evaluateSkinning();
  }

  function updateStatsHUD() {
    const m = state.model;
    const ft = Math.floor(m.height / 0.3048);
    const inch = ((m.height / 0.3048) - ft) * 12;
    document.getElementById("stModel").textContent =
      `${m.filename}  (${m.height.toFixed(4)} m / ${ft}'${inch.toFixed(1)}")`;
    document.getElementById("stGeom").textContent =
      `${m.vertexCount.toLocaleString()} verts · ${m.triCount.toLocaleString()} tris · ${m.bones.length} Mixamo bones · Span ${m.armSpan.toFixed(2)} m`;
  }

  function populateBoneSelect(bones) {
    const sel = document.getElementById("boneSelect");
    sel.innerHTML = "";
    const groups = {
      "Spine & Head": [],
      "Left Arm & Hand": [],
      "Right Arm & Hand": [],
      "Left Leg & Foot": [],
      "Right Leg & Foot": [],
    };
    bones.forEach((b) => {
      if (b.name.includes("Left") && (b.name.includes("Leg") || b.name.includes("Foot") || b.name.includes("Toe")))
        groups["Left Leg & Foot"].push(b);
      else if (b.name.includes("Right") && (b.name.includes("Leg") || b.name.includes("Foot") || b.name.includes("Toe")))
        groups["Right Leg & Foot"].push(b);
      else if (b.name.includes("Left"))
        groups["Left Arm & Hand"].push(b);
      else if (b.name.includes("Right"))
        groups["Right Arm & Hand"].push(b);
      else
        groups["Spine & Head"].push(b);
    });
    for (const [label, list] of Object.entries(groups)) {
      if (!list.length) continue;
      const og = document.createElement("optgroup");
      og.label = label;
      for (const b of list) {
        const opt = document.createElement("option");
        opt.value = b.idx;
        opt.textContent = b.name.replace("mixamorig:", "");
        og.appendChild(opt);
      }
      sel.appendChild(og);
    }
    sel.value = "0";
    syncSlidersToBone();
  }

  function updateWeightVisBuffer() {
    const m = state.model;
    if (!m || !m.joints) return;
    const targetJ = state.selectedBone;
    const wv = m.weightVis;
    const J = m.joints, W = m.weights;
    for (let i = 0; i < m.vertexCount; i++) {
      let sum = 0;
      const b4 = i * 4;
      if (J[b4] === targetJ) sum += W[b4];
      if (J[b4 + 1] === targetJ) sum += W[b4 + 1];
      if (J[b4 + 2] === targetJ) sum += W[b4 + 2];
      if (J[b4 + 3] === targetJ) sum += W[b4 + 3];
      wv[i] = sum;
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.wvis);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, wv);
  }

  const tmpLocal = new Float32Array(16);

  function evaluateSkinning(activeRots = null, activeRootOffset = null) {
    const m = state.model;
    if (!m || !m.bones.length) return;
    const rots = activeRots || state.manualRots;
    const roff = activeRootOffset || state.currentRootOffset;
    const nB = m.bones.length;

    for (let i = 0; i < nB; i++) {
      const b = m.bones[i];
      const r = rots[b.name] || [0, 0, 0];
      const tx = b.translation[0] + (i === 0 ? roff[0] : 0);
      const ty = b.translation[1] + (i === 0 ? roff[1] : 0);
      const tz = b.translation[2] + (i === 0 ? roff[2] : 0);
      mat4FromTransEuler(tmpLocal, tx, ty, tz, r[0], r[1], r[2]);
      if (b.parent < 0) {
        state.worldMats[i].set(tmpLocal);
      } else {
        mat4Mul(state.worldMats[i], state.worldMats[b.parent], tmpLocal);
      }
      mat4Mul(state.skinMats[i], state.worldMats[i], m.ibms[i]);
    }

    // Fast typed-array LBS for positions & normals
    const rp = m.restPos, rn = m.restNorm;
    const pp = m.posedPos, pn = m.posedNorm;
    const J = m.joints, W = m.weights;
    const SM = state.skinMats;
    const nV = m.vertexCount;

    for (let i = 0; i < nV; i++) {
      const i3 = i * 3, i4 = i * 4;
      const vx = rp[i3], vy = rp[i3 + 1], vz = rp[i3 + 2];
      const nx = rn[i3], ny = rn[i3 + 1], nz = rn[i3 + 2];

      let px = 0, py = 0, pz = 0;
      let qx = 0, qy = 0, qz = 0;

      for (let k = 0; k < 4; k++) {
        const w = W[i4 + k];
        if (w <= 0) continue;
        const M = SM[J[i4 + k]];
        px += w * (M[0] * vx + M[4] * vy + M[8] * vz + M[12]);
        py += w * (M[1] * vx + M[5] * vy + M[9] * vz + M[13]);
        pz += w * (M[2] * vx + M[6] * vy + M[10] * vz + M[14]);
        qx += w * (M[0] * nx + M[4] * ny + M[8] * nz);
        qy += w * (M[1] * nx + M[5] * ny + M[9] * nz);
        qz += w * (M[2] * nx + M[6] * ny + M[10] * nz);
      }
      pp[i3] = px; pp[i3 + 1] = py; pp[i3 + 2] = pz;
      const nl = Math.hypot(qx, qy, qz) || 1;
      pn[i3] = qx / nl; pn[i3 + 1] = qy / nl; pn[i3 + 2] = qz / nl;
    }

    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.pos);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, pp);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.norm);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, pn);
  }

  // =========================================================================
  // 6. MAIN RENDER LOOP & SKELETON 2D HUD OVERLAY
  // =========================================================================
  let lastTs = performance.now();

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.floor(window.innerWidth * dpr);
    const h = Math.floor(window.innerHeight * dpr);
    if (glCanvas.width !== w || glCanvas.height !== h) {
      glCanvas.width = w; glCanvas.height = h;
      hudCanvas.width = w; hudCanvas.height = h;
    }
  }
  window.addEventListener("resize", resize);
  resize();

  function renderFrame(ts) {
    requestAnimationFrame(renderFrame);
    const dt = Math.min((ts - lastTs) * 0.001, 0.05);
    lastTs = ts;

    resize();
    if (!state.model) return;

    if (state.autoSpin) state.yaw += dt * 0.55;

    // Update pose interpolation or procedural animation
    if (state.anim !== "none") {
      if (state.animPlaying) state.animTime += dt * state.animSpeed;
      const frame = evalProceduralAnim(state.anim, state.animTime);
      evaluateSkinning(frame.rots, frame.rootOffset);
    } else {
      // Smoothly ease manualRots toward targetRots when a preset pose is clicked
      let dirty = false;
      const lerpK = Math.min(1, dt * 10);
      for (let i = 0; i < 3; i++) {
        const diff = state.targetRootOffset[i] - state.currentRootOffset[i];
        if (Math.abs(diff) > 1e-4) {
          state.currentRootOffset[i] += diff * lerpK;
          dirty = true;
        }
      }
      const allKeys = new Set([...Object.keys(state.manualRots), ...Object.keys(state.targetRots)]);
      for (const k of allKeys) {
        const cur = state.manualRots[k] || [0, 0, 0];
        const tgt = state.targetRots[k] || [0, 0, 0];
        let changed = false;
        for (let a = 0; a < 3; a++) {
          const d = tgt[a] - cur[a];
          if (Math.abs(d) > 0.05) {
            cur[a] += d * lerpK;
            changed = true;
          } else if (cur[a] !== tgt[a]) {
            cur[a] = tgt[a];
            changed = true;
          }
        }
        if (changed) {
          state.manualRots[k] = cur;
          dirty = true;
        }
      }
      if (dirty) {
        evaluateSkinning();
        syncSlidersToBone();
      }
    }

    const w = glCanvas.width, h = glCanvas.height;
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);

    // Camera matrices
    const cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
    const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw);
    const eye = [
      state.target[0] + state.dist * cp * sy,
      state.target[1] + state.dist * sp,
      state.target[2] + state.dist * cp * cy,
    ];
    const proj = mat4Perspective(36 * Math.PI / 180, w / h, 0.03, 50.0);
    const view = mat4LookAt(eye, state.target, [0, 1, 0]);
    const vp = mat4Mul(new Float32Array(16), proj, view);

    // 1. Floor grid & 6'0" scale bar
    if (state.showGrid) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(lineProg);
      gl.uniformMatrix4fv(gl.getUniformLocation(lineProg, "uVP"), false, vp);

      const lp = gl.getAttribLocation(lineProg, "aPos");
      const lc = gl.getAttribLocation(lineProg, "aCol");
      gl.bindBuffer(gl.ARRAY_BUFFER, gridGeo.pBuf);
      gl.enableVertexAttribArray(lp);
      gl.vertexAttribPointer(lp, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, gridGeo.cBuf);
      gl.enableVertexAttribArray(lc);
      gl.vertexAttribPointer(lc, 4, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.LINES, 0, gridGeo.count);
      gl.disableVertexAttribArray(lp);
      gl.disableVertexAttribArray(lc);
      gl.disable(gl.BLEND);
    }

    // 2. Skinned Human Mesh
    gl.useProgram(meshProg);
    gl.uniformMatrix4fv(gl.getUniformLocation(meshProg, "uVP"), false, vp);
    gl.uniform3fv(gl.getUniformLocation(meshProg, "uCamPos"), eye);
    gl.uniform3fv(gl.getUniformLocation(meshProg, "uBaseColor"), state.baseColor);
    gl.uniform1f(gl.getUniformLocation(meshProg, "uSpecStrength"), state.specStrength);
    gl.uniform1f(gl.getUniformLocation(meshProg, "uShowWeights"), state.showWeights ? 1.0 : 0.0);

    const aPos = gl.getAttribLocation(meshProg, "aPos");
    const aNorm = gl.getAttribLocation(meshProg, "aNorm");
    const aWVis = gl.getAttribLocation(meshProg, "aWeightVis");

    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.pos);
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.norm);
    gl.enableVertexAttribArray(aNorm);
    gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.wvis);
    gl.enableVertexAttribArray(aWVis);
    gl.vertexAttribPointer(aWVis, 1, gl.FLOAT, false, 0, 0);

    if (state.showWireframe) {
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.0, 1.0);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.idx);
    gl.drawElements(gl.TRIANGLES, state.model.indices.length, gl.UNSIGNED_INT, 0);
    if (state.showWireframe) gl.disable(gl.POLYGON_OFFSET_FILL);

    gl.disableVertexAttribArray(aPos);
    gl.disableVertexAttribArray(aNorm);
    gl.disableVertexAttribArray(aWVis);

    // 3. Optional Wireframe Overlay
    if (state.showWireframe) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(lineProg);
      gl.uniformMatrix4fv(gl.getUniformLocation(lineProg, "uVP"), false, vp);
      const lp = gl.getAttribLocation(lineProg, "aPos");
      const lc = gl.getAttribLocation(lineProg, "aCol");
      gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.pos);
      gl.enableVertexAttribArray(lp);
      gl.vertexAttribPointer(lp, 3, gl.FLOAT, false, 0, 0);
      gl.disableVertexAttribArray(lc);
      gl.vertexAttrib4f(lc, 0.12, 0.16, 0.22, 0.42);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.edgeIdx);
      gl.drawElements(gl.LINES, state.model.edgeIndices.length, gl.UNSIGNED_INT, 0);
      gl.disableVertexAttribArray(lp);
      gl.disable(gl.BLEND);
    }

    // 4. 2D HUD Overlay: Skeleton Bones, Clickable Joints & 6'0" Label
    drawHUD(vp, w, h);
  }

  function projectToScreen(vp, x, y, z, w, h) {
    const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
    const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
    const cz = vp[2] * x + vp[6] * y + vp[10] * z + vp[14];
    const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
    if (cw <= 0.01) return null;
    return {
      x: (cx / cw * 0.5 + 0.5) * w,
      y: (0.5 - cy / cw * 0.5) * h,
      z: cz / cw,
    };
  }

  function drawHUD(vp, w, h) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    hudCtx.clearRect(0, 0, w, h);
    state.jointScreenPos = [];

    // 6'0" scale label
    if (state.showGrid) {
      const topPt = projectToScreen(vp, -1.12, 1.8288, 0, w, h);
      if (topPt) {
        hudCtx.save();
        hudCtx.font = `600 ${11 * dpr}px -apple-system, sans-serif`;
        hudCtx.fillStyle = "rgba(120, 180, 255, 0.85)";
        hudCtx.textAlign = "right";
        hudCtx.fillText(`6'0" (1.8288 m)`, topPt.x - 10 * dpr, topPt.y + 4 * dpr);
        hudCtx.restore();
      }
    }

    if (!state.showSkeleton || !state.model.bones.length) return;

    const bones = state.model.bones;
    const pts = bones.map((_, i) => {
      const M = state.worldMats[i];
      return projectToScreen(vp, M[12], M[13], M[14], w, h);
    });

    // Draw bone segments
    hudCtx.lineCap = "round";
    for (let i = 0; i < bones.length; i++) {
      const p = bones[i].parent;
      if (p < 0 || !pts[i] || !pts[p]) continue;
      const isSel = (i === state.selectedBone || p === state.selectedBone);
      hudCtx.beginPath();
      hudCtx.moveTo(pts[p].x, pts[p].y);
      hudCtx.lineTo(pts[i].x, pts[i].y);
      hudCtx.strokeStyle = isSel ? "rgba(255, 210, 75, 0.95)" : "rgba(85, 165, 255, 0.72)";
      hudCtx.lineWidth = (isSel ? 2.6 : 1.5) * dpr;
      hudCtx.stroke();
    }

    // Draw joint dots
    for (let i = 0; i < bones.length; i++) {
      const pt = pts[i];
      if (!pt) continue;
      state.jointScreenPos.push({ x: pt.x / dpr, y: pt.y / dpr, idx: i });
      const isSel = (i === state.selectedBone);
      const isFinger = bones[i].name.includes("Hand") && !bones[i].name.endsWith("Hand");
      const r = (isSel ? 5.5 : (isFinger ? 2.2 : 3.6)) * dpr;

      hudCtx.beginPath();
      hudCtx.arc(pt.x, pt.y, r, 0, Math.PI * 2);
      hudCtx.fillStyle = isSel ? "#ffd24b" : "#ff5a4f";
      hudCtx.fill();
      hudCtx.lineWidth = 1.2 * dpr;
      hudCtx.strokeStyle = "rgba(255,255,255,0.9)";
      hudCtx.stroke();

      if (isSel) {
        const label = bones[i].name.replace("mixamorig:", "");
        hudCtx.font = `600 ${11 * dpr}px -apple-system, sans-serif`;
        hudCtx.fillStyle = "#ffd24b";
        hudCtx.textAlign = "left";
        hudCtx.fillText(label, pt.x + 8 * dpr, pt.y + 4 * dpr);
      }
    }
  }

  // =========================================================================
  // 7. POINTER ORBIT / PAN / ZOOM & JOINT CLICK PICKING
  // =========================================================================
  const stage = document.getElementById("stage");
  let dragMode = null, downX = 0, downY = 0, lastX = 0, lastY = 0, moved = false;

  stage.addEventListener("pointerdown", (e) => {
    dragMode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit";
    downX = lastX = e.clientX;
    downY = lastY = e.clientY;
    moved = false;
    stage.classList.add("dragging");
    stage.setPointerCapture(e.pointerId);
  });

  stage.addEventListener("pointermove", (e) => {
    if (!dragMode) return;
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    lastX = e.clientX; lastY = e.clientY;
    if (Math.hypot(e.clientX - downX, e.clientY - downY) > 4) moved = true;

    if (dragMode === "orbit") {
      state.yaw -= dx * 0.007;
      state.pitch = Math.max(-1.45, Math.min(1.45, state.pitch + dy * 0.007));
    } else if (dragMode === "pan") {
      const scale = state.dist * 0.0014;
      const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw);
      state.target[0] -= dx * scale * cy;
      state.target[2] += dx * scale * sy;
      state.target[1] += dy * scale;
    }
  });

  stage.addEventListener("pointerup", (e) => {
    stage.classList.remove("dragging");
    if (!moved && state.showSkeleton) {
      // Pick closest joint within 14px
      let best = -1, bestD = 14;
      for (const j of state.jointScreenPos) {
        const d = Math.hypot(j.x - e.clientX, j.y - e.clientY);
        if (d < bestD) { bestD = d; best = j.idx; }
      }
      if (best >= 0) selectBone(best);
    }
    dragMode = null;
  });

  stage.addEventListener("contextmenu", (e) => e.preventDefault());
  stage.addEventListener("wheel", (e) => {
    e.preventDefault();
    state.dist = Math.max(0.45, Math.min(9.0, state.dist * Math.exp(e.deltaY * 0.0012)));
  }, { passive: false });

  // =========================================================================
  // 8. UI EVENT WIRING
  // =========================================================================
  function selectBone(idx) {
    state.selectedBone = idx;
    document.getElementById("boneSelect").value = String(idx);
    syncSlidersToBone();
    updateWeightVisBuffer();
  }

  function getBoneHint(name) {
    if (name === "mixamorig:LeftForeArm") return "Elbow hinge: Y (-145°..0°) bends forward; X pronates/supinates";
    if (name === "mixamorig:RightForeArm") return "Elbow hinge: Y (0°..+145°) bends forward; X pronates/supinates";
    if (name === "mixamorig:LeftArm") return "Shoulder: -Z lowers, -Y swings fwd, -X turns palm fwd";
    if (name === "mixamorig:RightArm") return "Shoulder: +Z lowers, +Y swings fwd, -X turns palm fwd";
    if (name.endsWith("Leg") && !name.endsWith("UpLeg")) return "Knee hinge: X (0°..+140°) bends backward";
    if (name.endsWith("UpLeg")) return "Hip: -X lifts thigh forward, +X extends backward";
    if (name.endsWith("Foot")) return "Ankle: +X points toes down, -X pulls toes up";
    if (name.includes("LeftHand") && !name.endsWith("Hand")) return "Left finger: -Z curls inward toward palm";
    if (name.includes("RightHand") && !name.endsWith("Hand")) return "Right finger: +Z curls inward toward palm";
    if (name.includes("Spine") || name.includes("Neck") || name.includes("Head"))
      return "Axis guide: +X leans/nods forward, Y turns left/right, Z tilts";
    return "Local XYZ Euler rotation around joint center";
  }

  function syncSlidersToBone() {
    if (!state.model || !state.model.bones.length) return;
    const b = state.model.bones[state.selectedBone];
    const r = state.manualRots[b.name] || [0, 0, 0];
    ["X", "Y", "Z"].forEach((ax, i) => {
      document.getElementById("rot" + ax).value = Math.round(r[i]);
      document.getElementById("rot" + ax + "Val").textContent = Math.round(r[i]) + "°";
    });
    const hintEl = document.getElementById("boneHint");
    if (hintEl) hintEl.textContent = getBoneHint(b.name);
  }

  function mirrorBoneName(name) {
    if (name.includes("Left")) return name.replace("Left", "Right");
    if (name.includes("Right")) return name.replace("Right", "Left");
    return null;
  }

  document.getElementById("boneSelect").addEventListener("change", (e) => {
    selectBone(parseInt(e.target.value, 10));
  });

  ["X", "Y", "Z"].forEach((ax, axisIdx) => {
    document.getElementById("rot" + ax).addEventListener("input", (e) => {
      if (!state.model) return;
      // Switch out of live animation when user manually drags a bone slider
      if (state.anim !== "none") setAnim("none");
      const deg = parseFloat(e.target.value);
      document.getElementById("rot" + ax + "Val").textContent = Math.round(deg) + "°";
      const b = state.model.bones[state.selectedBone];
      const cur = (state.manualRots[b.name] || [0, 0, 0]).slice();
      cur[axisIdx] = deg;
      state.manualRots[b.name] = cur;
      state.targetRots[b.name] = cur.slice();

      if (state.mirror) {
        const mName = mirrorBoneName(b.name);
        if (mName) {
          // Mirror across YZ plane: X stays same, Y and Z invert
          const mir = [cur[0], -cur[1], -cur[2]];
          state.manualRots[mName] = mir;
          state.targetRots[mName] = mir.slice();
        }
      }
      evaluateSkinning();
    });
  });

  document.getElementById("chkMirror").addEventListener("change", (e) => {
    state.mirror = e.target.checked;
  });

  document.getElementById("btnResetBone").addEventListener("click", () => {
    if (!state.model) return;
    if (state.anim !== "none") setAnim("none");
    const b = state.model.bones[state.selectedBone];
    state.manualRots[b.name] = [0, 0, 0];
    state.targetRots[b.name] = [0, 0, 0];
    if (state.mirror) {
      const mName = mirrorBoneName(b.name);
      if (mName) {
        state.manualRots[mName] = [0, 0, 0];
        state.targetRots[mName] = [0, 0, 0];
      }
    }
    syncSlidersToBone();
    evaluateSkinning();
  });

  document.getElementById("btnResetAll").addEventListener("click", () => {
    setAnim("none");
    applyPresetPose("tpose");
  });

  function setAnim(name) {
    state.anim = name;
    state.animTime = 0;
    document.querySelectorAll("#animButtons button").forEach((b) => {
      b.classList.toggle("active", b.dataset.anim === name);
    });
    if (name === "none") evaluateSkinning();
  }

  function applyPresetPose(poseName) {
    setAnim("none");
    const p = POSES[poseName] || POSES.tpose;
    state.targetRots = {};
    for (const [k, v] of Object.entries(p.rots)) state.targetRots[k] = v.slice();
    state.targetRootOffset = p.rootOffset.slice();
    document.querySelectorAll("#poseButtons button").forEach((b) => {
      b.classList.toggle("active", b.dataset.pose === poseName);
    });
  }

  document.querySelectorAll("#animButtons button").forEach((btn) => {
    btn.addEventListener("click", () => setAnim(btn.dataset.anim));
  });
  document.querySelectorAll("#poseButtons button").forEach((btn) => {
    btn.addEventListener("click", () => applyPresetPose(btn.dataset.pose));
  });

  document.getElementById("btnPlayPause").addEventListener("click", (e) => {
    state.animPlaying = !state.animPlaying;
    e.target.textContent = state.animPlaying ? "Pause" : "Play";
  });
  document.getElementById("animSpeed").addEventListener("input", (e) => {
    state.animSpeed = parseFloat(e.target.value);
    document.getElementById("animSpeedVal").textContent = state.animSpeed.toFixed(1) + "x";
  });

  document.getElementById("chkSkeleton").addEventListener("change", (e) => state.showSkeleton = e.target.checked);
  document.getElementById("chkWeights").addEventListener("change", (e) => {
    state.showWeights = e.target.checked;
    document.getElementById("weightLegend").style.display = state.showWeights ? "block" : "none";
  });
  document.getElementById("chkWireframe").addEventListener("change", (e) => state.showWireframe = e.target.checked);
  document.getElementById("chkGrid").addEventListener("change", (e) => state.showGrid = e.target.checked);
  document.getElementById("chkSpin").addEventListener("change", (e) => state.autoSpin = e.target.checked);

  document.querySelectorAll("#matSwatches .swatch").forEach((sw) => {
    sw.addEventListener("click", () => {
      document.querySelectorAll("#matSwatches .swatch").forEach((s) => s.classList.remove("active"));
      sw.classList.add("active");
      state.baseColor = sw.dataset.rgb.split(",").map(Number);
      state.specStrength = parseFloat(sw.dataset.spec);
    });
  });

  const CAM_PRESETS = {
    front:  { yaw: 0.0,   pitch: 0.06, dist: 3.15, target: [0, 0.92, 0] },
    threeq: { yaw: 0.58,  pitch: 0.14, dist: 3.15, target: [0, 0.92, 0] },
    side:   { yaw: 1.57,  pitch: 0.05, dist: 3.05, target: [0, 0.92, 0] },
    back:   { yaw: 3.14,  pitch: 0.06, dist: 3.15, target: [0, 0.92, 0] },
    head:   { yaw: 0.35,  pitch: 0.08, dist: 0.72, target: [0, 1.69, 0] },
    hand:   { yaw: 0.15,  pitch: 1.05, dist: 0.52, target: [0.82, 1.48, 0.01] },
  };
  document.querySelectorAll("#camButtons button").forEach((btn) => {
    btn.addEventListener("click", () => {
      const c = CAM_PRESETS[btn.dataset.cam];
      state.yaw = c.yaw; state.pitch = c.pitch; state.dist = c.dist;
      state.target = c.target.slice();
    });
  });

  // Sidebar collapse
  const sidebar = document.getElementById("sidebar");
  document.getElementById("hideSidebar").addEventListener("click", () => sidebar.classList.add("collapsed"));
  document.getElementById("toggleSidebar").addEventListener("click", () => sidebar.classList.remove("collapsed"));

  // File picker & drag-and-drop
  const fileInput = document.getElementById("fileInput");
  document.getElementById("btnLoadFile").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    file.arrayBuffer().then((buf) => setupModel(parseGLB(buf, file.name)))
      .catch((err) => alert("Failed to load GLB: " + err.message));
  });

  const dropOverlay = document.getElementById("dropOverlay");
  window.addEventListener("dragover", (e) => { e.preventDefault(); dropOverlay.classList.add("visible"); });
  window.addEventListener("dragleave", (e) => { if (e.relatedTarget === null) dropOverlay.classList.remove("visible"); });
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dropOverlay.classList.remove("visible");
    const file = e.dataTransfer.files[0];
    if (file) {
      file.arrayBuffer().then((buf) => setupModel(parseGLB(buf, file.name)))
        .catch((err) => alert("Failed to load GLB: " + err.message));
    }
  });

  // =========================================================================
  // 9. BOOTSTRAP: FETCH LIVE GLB OVER HTTP(S) OR USE EMBEDDED BASE64
  // =========================================================================
  async function boot() {
    if (location.protocol === "http:" || location.protocol === "https:") {
      try {
        const res = await fetch("./human_male_6ft.glb", { cache: "no-store" });
        if (res.ok) {
          const buf = await res.arrayBuffer();
          setupModel(parseGLB(buf, "human_male_6ft.glb"));
          requestAnimationFrame(renderFrame);
          return;
        }
      } catch (_) {}
    }
    const buf = b64ToArrayBuffer(EMBEDDED_GLB_B64);
    setupModel(parseGLB(buf, "human_male_6ft.glb"));
    requestAnimationFrame(renderFrame);
  }

  boot();
})();
</script>
</body>
</html>
"""


def main():
    raw = GLB_PATH.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    html = HTML_TEMPLATE.replace("__EMBEDDED_GLB_B64__", b64)
    OUT_PATH.write_text(html, encoding="utf-8")
    print(f"Built self-contained viewer: {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
