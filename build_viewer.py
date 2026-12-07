#!/usr/bin/env python3
"""
Builds the 100% self-contained interactive HTML/WebGL viewer (`index.html`)
by embedding `human_male_6ft.glb` as base64 (while also supporting live HTTP
fetching, interactive 3D Inverse Kinematics, and drag-and-drop of .glb,
pose-hooman FK .json, and ik-hooman IK .json files).

Zero external CDN dependencies — works offline and directly over file://.
"""

import base64
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
GLB_PATH = ROOT_DIR / "human_male_6ft.glb"
OUT_PATH = ROOT_DIR / "index.html"

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>6'0" Male Human Model — Interactive GLB, IK &amp; Mixamo Rig Viewer</title>
<style>
  :root {
    --bg: #11161f;
    --panel: rgba(20, 26, 36, 0.90);
    --panel-border: rgba(255, 255, 255, 0.10);
    --text: #e6ebf2;
    --muted: #8b97a8;
    --accent: #4c9aff;
    --accent-hover: #6ab0ff;
    --ik: #2ecc71;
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
  #stage.ik-hover { cursor: move; }
  #glCanvas, #hudCanvas {
    position: absolute; inset: 0;
    width: 100%; height: 100%; display: block;
  }
  #hudCanvas { pointer-events: none; }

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
  #ikBadge {
    display: none; margin-top: 5px;
    font-size: 11px; color: #7ef2ad; font-weight: 600;
  }
  #ikBadge.visible { display: block; }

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

  #sidebar {
    position: fixed; top: 14px; right: 14px; bottom: 14px; width: 326px; z-index: 15;
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 12px;
    backdrop-filter: blur(12px);
    display: flex; flex-direction: column;
    overflow: hidden;
    box-shadow: 0 12px 36px rgba(0, 0, 0, 0.42);
    transition: transform 0.22s ease;
  }
  #sidebar.collapsed { transform: translateX(346px); }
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
  button.ctrl.ik-active {
    background: rgba(46, 204, 113, 0.24);
    border-color: var(--ik);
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
    display: grid; grid-template-columns: 20px 1fr 48px;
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
  .ik-slider::-webkit-slider-thumb { background: var(--ik) !important; }

  .check-row {
    display: flex; align-items: center; justify-content: space-between;
    padding: 4px 0; font-size: 12px; color: var(--text);
  }
  .check-row input[type="checkbox"] {
    width: 15px; height: 15px; accent-color: var(--accent); cursor: pointer;
  }
  .hint-box {
    font-size: 10.5px; color: var(--muted); line-height: 1.4;
    margin: 2px 0 8px;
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
  <h1>6'0" Male Human — Mixamo &amp; IK Viewer</h1>
  <div class="sub">Self-contained WebGL GLB 2.0 Poser, Interactive 3D IK &amp; Skin-Weight Inspector</div>
  <div id="ikBadge">IK MODE ACTIVE — Drag effector/hips/gaze and cyan elbow/knee pole handles (Alt-drag: floor XZ plane)</div>
</div>

<div id="stats">
  <div><strong id="stModel">Loading model...</strong></div>
  <div id="stGeom">—</div>
  <div>Drag: Orbit (or Drag IK Handle) &middot; Right/Shift-Drag: Pan &middot; Scroll: Zoom</div>
</div>

<button id="toggleSidebar" title="Show Controls">Controls &#9776;</button>

<aside id="sidebar">
  <div class="sb-header">
    <span>Interactive Controls</span>
    <button id="hideSidebar">Hide &times;</button>
  </div>
  <div class="sb-scroll">

    <!-- Interactive 3D Inverse Kinematics (ik-hooman) -->
    <div class="section">
      <div class="sec-title">
        <span style="color:#7ef2ad;">Inverse Kinematics (3D IK)</span>
        <button class="ctrl" id="btnToggleIK" style="padding:2px 9px;font-size:11px;">Enable IK</button>
      </div>
      <div class="hint-box" id="ikStatus">
        Enable IK to drag hands, feet, hips, and gaze target directly in 3D with anatomical elbow/knee hinges.
      </div>
      <div class="btn-grid" id="ikPresetButtons">
        <button class="ctrl" data-ik="reach">Reach High</button>
        <button class="ctrl" data-ik="floor">Touch Floor</button>
        <button class="ctrl" data-ik="kick">High Kick</button>
      </div>
      <div id="ikControlsPanel" style="display:none; margin-top:9px;">
        <select id="ikHandleSelect">
          <option value="LeftHand">Left Hand (Wrist IK)</option>
          <option value="LeftHandPole">Left Elbow Pole</option>
          <option value="RightHand">Right Hand (Wrist IK)</option>
          <option value="RightHandPole">Right Elbow Pole</option>
          <option value="LeftFoot">Left Foot (Ankle IK)</option>
          <option value="LeftFootPole">Left Knee Pole</option>
          <option value="RightFoot">Right Foot (Ankle IK)</option>
          <option value="RightFootPole">Right Knee Pole</option>
          <option value="Hips">Hips (Pelvis Height / Shift)</option>
          <option value="LookAt">Look-At Gaze Target</option>
        </select>
        <div class="slider-row">
          <label style="color:#f07178;">X</label>
          <input type="range" class="ik-slider" id="ikX" min="-1.10" max="1.10" step="0.01" value="0" />
          <span class="val" id="ikXVal">0.00m</span>
        </div>
        <div class="slider-row">
          <label style="color:#c3e88d;">Y</label>
          <input type="range" class="ik-slider" id="ikY" min="0.00" max="2.20" step="0.01" value="1" />
          <span class="val" id="ikYVal">1.00m</span>
        </div>
        <div class="slider-row">
          <label style="color:#82aaff;">Z</label>
          <input type="range" class="ik-slider" id="ikZ" min="-0.90" max="1.20" step="0.01" value="0" />
          <span class="val" id="ikZVal">0.00m</span>
        </div>
        <div class="check-row">
          <label for="chkIKClavicle">Auto Clavicle Lift</label>
          <input type="checkbox" id="chkIKClavicle" checked />
        </div>
        <div class="check-row">
          <label for="chkIKSpineReach">Auto Spine Reach</label>
          <input type="checkbox" id="chkIKSpineReach" checked />
        </div>
        <div class="check-row">
          <label for="chkIKKeepFlat">Keep Feet Flat on Floor</label>
          <input type="checkbox" id="chkIKKeepFlat" checked />
        </div>
        <div class="check-row">
          <label for="chkIKLookAt">Track Gaze (Look-At Handle)</label>
          <input type="checkbox" id="chkIKLookAt" checked />
        </div>
        <div class="check-row">
          <label for="chkIKGround">Auto-Ground Feet (Y = 0)</label>
          <input type="checkbox" id="chkIKGround" />
        </div>
        <div class="btn-grid-2" style="margin-top:6px;">
          <button class="ctrl" id="btnIKReset">Reset IK (Stand)</button>
          <button class="ctrl" id="btnIKBakeToFK">Bake IK &rarr; FK</button>
        </div>
      </div>
    </div>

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

    <!-- Preset FK Poses -->
    <div class="section">
      <div class="sec-title"><span>Preset FK Poses</span></div>
      <div class="btn-grid" id="poseButtons">
        <button class="ctrl active" data-pose="tpose">T-Pose</button>
        <button class="ctrl" data-pose="apose">A-Pose</button>
        <button class="ctrl" data-pose="wave">Wave</button>
        <button class="ctrl" data-pose="run">Stride</button>
        <button class="ctrl" data-pose="squat">Squat</button>
        <button class="ctrl" data-pose="victory">Victory</button>
      </div>
    </div>

    <!-- Interactive Bone Poser (FK) -->
    <div class="section">
      <div class="sec-title">
        <span>FK Bone Poser (65 Bones)</span>
      </div>
      <select id="boneSelect"></select>
      <div id="boneHint" class="hint-box" style="margin:-4px 0 7px;"></div>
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

    <!-- Import / Export (GLB, FK Pose JSON, IK Spec JSON) -->
    <div class="section">
      <div class="sec-title"><span>Import / Export (Skills I/O)</span></div>
      <input type="file" id="fileInput" accept=".glb,.json" style="display:none;" />
      <button class="ctrl" id="btnLoadFile" style="width:100%; margin-bottom:6px;">
        Open .glb or Pose/IK .json (or Drag &amp; Drop)
      </button>
      <div class="btn-grid-2">
        <button class="ctrl" id="btnExportFK">Export FK JSON</button>
        <button class="ctrl" id="btnExportIK">Export IK JSON</button>
      </div>
    </div>

  </div>
</aside>

<div id="dropOverlay">Drop .glb, pose-hooman .json, or ik-hooman .json</div>

<script>
// Embedded human_male_6ft.glb (base64) for 100% offline / file:// standalone usage
const EMBEDDED_GLB_B64 = "__EMBEDDED_GLB_B64__";

(function () {
  "use strict";

  // =========================================================================
  // 1. COMPACT MAT4 / MAT3 / VEC3 / QUATERNION MATH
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

  function mat4Invert(m) {
    const inv = new Float32Array(16);
    inv[0]  =  m[5]*m[10]*m[15] - m[5]*m[11]*m[14] - m[9]*m[6]*m[15] + m[9]*m[7]*m[14] + m[13]*m[6]*m[11] - m[13]*m[7]*m[10];
    inv[4]  = -m[4]*m[10]*m[15] + m[4]*m[11]*m[14] + m[8]*m[6]*m[15] - m[8]*m[7]*m[14] - m[12]*m[6]*m[11] + m[12]*m[7]*m[10];
    inv[8]  =  m[4]*m[9]*m[15]  - m[4]*m[11]*m[13] - m[8]*m[5]*m[15] + m[8]*m[7]*m[13] + m[12]*m[5]*m[11] - m[12]*m[7]*m[9];
    inv[12] = -m[4]*m[9]*m[14]  + m[4]*m[10]*m[13] + m[8]*m[5]*m[14] - m[8]*m[6]*m[13] - m[12]*m[5]*m[10] + m[12]*m[6]*m[9];
    inv[1]  = -m[1]*m[10]*m[15] + m[1]*m[11]*m[14] + m[9]*m[2]*m[15] - m[9]*m[3]*m[14] - m[13]*m[2]*m[11] + m[13]*m[3]*m[10];
    inv[5]  =  m[0]*m[10]*m[15] - m[0]*m[11]*m[14] - m[8]*m[2]*m[15] + m[8]*m[3]*m[14] + m[12]*m[2]*m[11] - m[12]*m[3]*m[10];
    inv[9]  = -m[0]*m[9]*m[15]  + m[0]*m[11]*m[13] + m[8]*m[1]*m[15] - m[8]*m[3]*m[13] - m[12]*m[1]*m[11] + m[12]*m[3]*m[9];
    inv[13] =  m[0]*m[9]*m[14]  - m[0]*m[10]*m[13] - m[8]*m[1]*m[14] + m[8]*m[2]*m[13] + m[12]*m[1]*m[10] - m[12]*m[2]*m[9];
    inv[2]  =  m[1]*m[6]*m[15]  - m[1]*m[7]*m[14]  - m[5]*m[2]*m[15] + m[5]*m[3]*m[14] + m[13]*m[2]*m[7]  - m[13]*m[3]*m[6];
    inv[6]  = -m[0]*m[6]*m[15]  + m[0]*m[7]*m[14]  + m[4]*m[2]*m[15] - m[4]*m[3]*m[14] - m[12]*m[2]*m[7]  + m[12]*m[3]*m[6];
    inv[10] =  m[0]*m[5]*m[15]  - m[0]*m[7]*m[13]  - m[4]*m[1]*m[15] + m[4]*m[3]*m[13] + m[12]*m[1]*m[7]  - m[12]*m[3]*m[5];
    inv[14] = -m[0]*m[5]*m[14]  + m[0]*m[6]*m[13]  + m[4]*m[1]*m[14] - m[4]*m[2]*m[13] - m[12]*m[1]*m[6]  + m[12]*m[2]*m[5];
    inv[3]  = -m[1]*m[6]*m[11]  + m[1]*m[7]*m[10]  + m[5]*m[2]*m[11] - m[5]*m[3]*m[10] - m[9]*m[2]*m[7]   + m[9]*m[3]*m[6];
    inv[7]  =  m[0]*m[6]*m[11]  - m[0]*m[7]*m[10]  - m[4]*m[2]*m[11] + m[4]*m[3]*m[10] + m[8]*m[2]*m[7]   - m[8]*m[3]*m[6];
    inv[11] = -m[0]*m[5]*m[11]  + m[0]*m[7]*m[9]   + m[4]*m[1]*m[11] - m[4]*m[3]*m[9]  - m[8]*m[1]*m[7]   + m[8]*m[3]*m[5];
    inv[15] =  m[0]*m[5]*m[10]  - m[0]*m[6]*m[9]   - m[4]*m[1]*m[10] + m[4]*m[2]*m[9]  + m[8]*m[1]*m[6]   - m[8]*m[2]*m[5];
    let det = m[0]*inv[0] + m[1]*inv[4] + m[2]*inv[8] + m[3]*inv[12];
    if (Math.abs(det) < 1e-12) return mat4Identity();
    det = 1.0 / det;
    for (let i = 0; i < 16; i++) inv[i] *= det;
    return inv;
  }

  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    const m = new Float32Array(16);
    m[0] = f / aspect; m[5] = f;
    m[10] = (far + near) * nf; m[11] = -1;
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
    const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    const m = new Float32Array(16);
    m[0] = xx; m[1] = yx; m[2] = zx;
    m[4] = xy; m[5] = yy; m[6] = zy;
    m[8] = xz; m[9] = yz; m[10] = zz;
    m[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
    m[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
    m[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
    m[15] = 1;
    return m;
  }

  // Matches Python R = Rz * Ry * Rx (column-major mat4)
  function mat4FromTransEuler(out, tx, ty, tz, rxDeg, ryDeg, rzDeg) {
    const D2R = Math.PI / 180;
    const rx = rxDeg * D2R, ry = ryDeg * D2R, rz = rzDeg * D2R;
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const cz = Math.cos(rz), sz = Math.sin(rz);
    const r00 = cz * cy, r01 = cz * sy * sx - sz * cx, r02 = cz * sy * cx + sz * sx;
    const r10 = sz * cy, r11 = sz * sy * sx + cz * cx, r12 = sz * sy * cx - cz * sx;
    const r20 = -sy,     r21 = cy * sx,                r22 = cy * cx;
    out[0] = r00; out[1] = r10; out[2] = r20; out[3] = 0;
    out[4] = r01; out[5] = r11; out[6] = r21; out[7] = 0;
    out[8] = r02; out[9] = r12; out[10] = r22; out[11] = 0;
    out[12] = tx; out[13] = ty; out[14] = tz; out[15] = 1;
    return out;
  }

  // Row-major 3x3 rotation matrix helpers for IK math
  function mat3FromEuler(rxDeg, ryDeg, rzDeg) {
    const D2R = Math.PI / 180;
    const rx = rxDeg * D2R, ry = ryDeg * D2R, rz = rzDeg * D2R;
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const cz = Math.cos(rz), sz = Math.sin(rz);
    return [
      cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx,
      sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx,
      -sy,     cy * sx,                cy * cx,
    ];
  }

  function mat3FromColMat4(m4) {
    return [m4[0], m4[4], m4[8], m4[1], m4[5], m4[9], m4[2], m4[6], m4[10]];
  }
  function mat3Transpose(R) {
    return [R[0], R[3], R[6], R[1], R[4], R[7], R[2], R[5], R[8]];
  }
  function mat3Mul(A, B) {
    const O = new Array(9);
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 3; c++) {
        O[r * 3 + c] = A[r * 3] * B[c] + A[r * 3 + 1] * B[3 + c] + A[r * 3 + 2] * B[6 + c];
      }
    }
    return O;
  }
  function mat3MulVec(R, v) {
    return [
      R[0] * v[0] + R[1] * v[1] + R[2] * v[2],
      R[3] * v[0] + R[4] * v[1] + R[5] * v[2],
      R[6] * v[0] + R[7] * v[1] + R[8] * v[2],
    ];
  }
  function rotmatToEulerXYZDeg(R) {
    const R2D = 180 / Math.PI;
    const sy = Math.max(-1, Math.min(1, -R[6]));
    const ry = Math.asin(sy);
    const cy = Math.cos(ry);
    let rx, rz;
    if (Math.abs(cy) > 1e-6) {
      rx = Math.atan2(R[7], R[8]);
      rz = Math.atan2(R[3], R[0]);
    } else {
      rx = 0;
      rz = Math.atan2(-R[1], R[4]);
    }
    return [rx * R2D, ry * R2D, rz * R2D];
  }
  function quatToEulerXYZDeg(q) {
    const [x, y, z, w] = q;
    const R = [
      1 - 2*(y*y + z*z), 2*(x*y - z*w),     2*(x*z + y*w),
      2*(x*y + z*w),     1 - 2*(x*x + z*z), 2*(y*z - x*w),
      2*(x*z - y*w),     2*(y*z + x*w),     1 - 2*(x*x + y*y),
    ];
    return rotmatToEulerXYZDeg(R);
  }
  function vSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function vScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vCross(a, b) {
    return [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]];
  }
  function vLen(a) { return Math.hypot(a[0], a[1], a[2]); }
  function vNorm(a) { const l = vLen(a) || 1; return [a[0]/l, a[1]/l, a[2]/l]; }

  // =========================================================================
  // 2. GLB 2.0 BINARY PARSER (SUPPORTS REST & POSED GLBS)
  // =========================================================================
  const COMP_SIZE = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  const COMP_ARRAY = {
    5120: Int8Array, 5121: Uint8Array, 5122: Int16Array,
    5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array
  };
  const TYPE_COMPS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

  function parseGLB(arrayBuffer, filename = "human_male_6ft.glb") {
    const dv = new DataView(arrayBuffer);
    if (dv.getUint32(0, true) !== 0x46546c67 || dv.getUint32(4, true) !== 2) {
      throw new Error("Invalid GLB 2.0 file");
    }
    let offset = 12;
    const jsonLen = dv.getUint32(offset, true);
    if (dv.getUint32(offset + 4, true) !== 0x4e4f534a) throw new Error("Missing JSON chunk");
    const gltf = JSON.parse(new TextDecoder().decode(new Uint8Array(arrayBuffer, offset + 8, jsonLen)));
    offset += 8 + jsonLen;
    if (dv.getUint32(offset + 4, true) !== 0x004e4942) throw new Error("Missing BIN chunk");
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

    let joints = null, weights = null, bones = [], ibms = [], initialRots = {};
    if (gltf.skins && gltf.skins.length > 0 && attrs.JOINTS_0 !== undefined) {
      joints = new Uint16Array(readAccessor(attrs.JOINTS_0));
      weights = new Float32Array(readAccessor(attrs.WEIGHTS_0));
      const skin = gltf.skins[0];
      const ibmData = new Float32Array(readAccessor(skin.inverseBindMatrices));
      const jointNodes = skin.joints;
      const nodeToJoint = new Map();
      jointNodes.forEach((nid, ji) => nodeToJoint.set(nid, ji));

      const parents = new Int32Array(jointNodes.length).fill(-1);
      jointNodes.forEach((nid, ji) => {
        for (const c of (gltf.nodes[nid].children || [])) {
          if (nodeToJoint.has(c)) parents[nodeToJoint.get(c)] = ji;
        }
      });

      bones = jointNodes.map((nid, ji) => {
        const node = gltf.nodes[nid];
        const t = node.translation || [0, 0, 0];
        const name = node.name || `Bone_${ji}`;
        if (node.rotation) initialRots[name] = quatToEulerXYZDeg(node.rotation);
        return { idx: ji, name, parent: parents[ji], translation: [t[0], t[1], t[2]] };
      });
      for (let ji = 0; ji < jointNodes.length; ji++) {
        ibms.push(ibmData.slice(ji * 16, ji * 16 + 16));
      }
    }

    const edgeSet = new Set(), edgeList = [];
    for (let t = 0; t < indices.length; t += 3) {
      const tri = [indices[t], indices[t + 1], indices[t + 2]];
      for (let k = 0; k < 3; k++) {
        const u = tri[k], v = tri[(k + 1) % 3];
        const a = u < v ? u : v, b = u < v ? v : u;
        const key = a * 1000003 + b;
        if (!edgeSet.has(key)) { edgeSet.add(key); edgeList.push(a, b); }
      }
    }

    let minY = Infinity, maxY = -Infinity, minX = Infinity, maxX = -Infinity;
    for (let i = 0; i < positions.length; i += 3) {
      if (positions[i] < minX) minX = positions[i];
      if (positions[i] > maxX) maxX = positions[i];
      if (positions[i + 1] < minY) minY = positions[i + 1];
      if (positions[i + 1] > maxY) maxY = positions[i + 1];
    }

    const boneIndex = {};
    bones.forEach((b) => { boneIndex[b.name] = b.idx; });

    return {
      filename,
      vertexCount: positions.length / 3,
      triCount: indices.length / 3,
      restPos: positions, restNorm: normals,
      posedPos: new Float32Array(positions), posedNorm: new Float32Array(normals),
      weightVis: new Float32Array(positions.length / 3),
      indices, edgeIndices: new Uint32Array(edgeList),
      joints, weights, bones, boneIndex, ibms, initialRots,
      height: maxY - minY, armSpan: maxX - minX, minY,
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
  // 3. EXACT CLOSED-FORM 2-BONE HUMANOID IK ENGINE (PORTED FROM ik-hooman)
  // =========================================================================
  function computeFKWorldMats(model, rotMap, rootOffset) {
    const nB = model.bones.length;
    const wm = new Array(nB);
    const loc = new Float32Array(16);
    for (let i = 0; i < nB; i++) {
      const b = model.bones[i];
      const r = rotMap[b.name] || [0, 0, 0];
      const tx = b.translation[0] + (i === 0 ? rootOffset[0] : 0);
      const ty = b.translation[1] + (i === 0 ? rootOffset[1] : 0);
      const tz = b.translation[2] + (i === 0 ? rootOffset[2] : 0);
      mat4FromTransEuler(loc, tx, ty, tz, r[0], r[1], r[2]);
      if (b.parent < 0) wm[i] = new Float32Array(loc);
      else wm[i] = mat4Mul(new Float32Array(16), wm[b.parent], loc);
    }
    return wm;
  }

  function solveTwoBoneIKJS(model, rotMap, rootOffset, limb, targetPos, polePos, opts = {}) {
    const bmap = model.boneIndex;
    const cfgMap = {
      LeftHand:  { bA: "mixamorig:LeftArm",    bB: "mixamorig:LeftForeArm",  bC: "mixamorig:LeftHand",  axis: "Y", pMin: -142*Math.PI/180, pMax: 0,               fb: [0,0,-1], side:  1, arm: true },
      RightHand: { bA: "mixamorig:RightArm",   bB: "mixamorig:RightForeArm", bC: "mixamorig:RightHand", axis: "Y", pMin: 0,                pMax: 142*Math.PI/180, fb: [0,0,-1], side: -1, arm: true },
      LeftFoot:  { bA: "mixamorig:LeftUpLeg",  bB: "mixamorig:LeftLeg",      bC: "mixamorig:LeftFoot",  axis: "X", pMin: 0,                pMax: 138*Math.PI/180, fb: [0,0, 1], side:  1, arm: false },
      RightFoot: { bA: "mixamorig:RightUpLeg", bB: "mixamorig:RightLeg",     bC: "mixamorig:RightFoot", axis: "X", pMin: 0,                pMax: 138*Math.PI/180, fb: [0,0, 1], side: -1, arm: false },
    };
    const c = cfgMap[limb];
    if (!c || bmap[c.bA] === undefined) return null;
    const iA = bmap[c.bA], iB = bmap[c.bB], iC = bmap[c.bC];
    const iP = model.bones[iA].parent;

    const wm = computeFKWorldMats(model, rotMap, rootOffset);
    const R_parent = iP >= 0 ? mat3FromColMat4(wm[iP]) : [1,0,0, 0,1,0, 0,0,1];
    const P_A = [wm[iA][12], wm[iA][13], wm[iA][14]];

    const v1 = model.bones[iB].translation.slice();
    const v2 = model.bones[iC].translation.slice();
    const T = targetPos.slice();
    const D = vSub(T, P_A);
    const dReq = vLen(D);

    const P_pole = polePos ? polePos.slice() : (
      c.arm ? vAdd(P_A, [c.side * 0.35, -0.45, -0.55])
            : vAdd(P_A, [c.side * 0.14, -0.30,  0.70])
    );

    const twist = (c.arm && opts.forearm_twist_deg) ? opts.forearm_twist_deg : 0;
    const v2Eff = Math.abs(twist) > 1e-6 ? mat3MulVec(mat3FromEuler(twist, 0, 0), v2) : v2;

    let C0, A, B;
    if (c.axis === "Y") {
      C0 = vDot(v1, v1) + vDot(v2Eff, v2Eff) + 2 * v1[1] * v2Eff[1];
      A  = 2 * (v1[0] * v2Eff[0] + v1[2] * v2Eff[2]);
      B  = 2 * (v1[0] * v2Eff[2] - v1[2] * v2Eff[0]);
    } else {
      C0 = vDot(v1, v1) + vDot(v2Eff, v2Eff) + 2 * v1[0] * v2Eff[0];
      A  = 2 * (v1[1] * v2Eff[1] + v1[2] * v2Eff[2]);
      B  = 2 * (v1[2] * v2Eff[1] - v1[1] * v2Eff[2]);
    }
    const Ramp = Math.hypot(A, B);
    const phi0 = Math.atan2(B, A);
    const rhs = Math.max(-1, Math.min(1, (dReq * dReq - C0) / Math.max(Ramp, 1e-12)));
    const delta = Math.acos(rhs);
    const wrapPi = (a) => ((a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    const cands = [wrapPi(phi0 - delta), wrapPi(phi0 + delta), c.pMin, c.pMax];

    let bestPhi = 0, bestErr = 1e9;
    for (const ph of cands) {
      const pc = Math.max(c.pMin, Math.min(c.pMax, ph));
      const d2c = C0 + A * Math.cos(pc) + B * Math.sin(pc);
      const err = Math.abs(Math.sqrt(Math.max(0, d2c)) - dReq);
      if (err < bestErr - 1e-9) { bestErr = err; bestPhi = pc; }
    }

    const hingeDeg = bestPhi * 180 / Math.PI;
    const rotBDeg = c.axis === "Y" ? [twist, hingeDeg, 0] : [hingeDeg, 0, 0];
    const R_B_local = mat3FromEuler(rotBDeg[0], rotBDeg[1], rotBDeg[2]);

    const vAC = vAdd(v1, mat3MulVec(R_B_local, v2));
    const e1L = vNorm(vAC);
    let pL = vSub(v1, vScale(e1L, vDot(v1, e1L)));
    if (vLen(pL) < 1e-5) pL = vSub(c.fb, vScale(e1L, vDot(c.fb, e1L)));
    const e2L = vNorm(pL);
    const e3L = vCross(e1L, e2L);
    const F_local = [e1L[0], e2L[0], e3L[0], e1L[1], e2L[1], e3L[1], e1L[2], e2L[2], e3L[2]];

    const e1W = vNorm(D);
    const toPole = vSub(P_pole, P_A);
    let pW = vSub(toPole, vScale(e1W, vDot(toPole, e1W)));
    if (vLen(pW) < 1e-5) {
      pW = vSub(c.fb, vScale(e1W, vDot(c.fb, e1W)));
      if (vLen(pW) < 1e-5) pW = vCross(e1W, [1, 0, 0]);
    }
    const e2W = vNorm(pW);
    const e3W = vCross(e1W, e2W);
    const F_world = [e1W[0], e2W[0], e3W[0], e1W[1], e2W[1], e3W[1], e1W[2], e2W[2], e3W[2]];

    const R_A_world = mat3Mul(F_world, mat3Transpose(F_local));
    const R_A_local = mat3Mul(mat3Transpose(R_parent), R_A_world);
    rotMap[c.bA] = rotmatToEulerXYZDeg(R_A_local);
    rotMap[c.bB] = rotBDeg;

    if (!c.arm && opts.keep_flat !== false) {
      const R_shin = mat3Mul(R_A_world, R_B_local);
      const R_footW = mat3FromEuler(opts.pitch_deg || 0, opts.yaw_deg || 0, 0);
      const [fx, fy, fz] = rotmatToEulerXYZDeg(mat3Mul(mat3Transpose(R_shin), R_footW));
      rotMap[c.bC] = [
        Math.max(-45, Math.min(60, fx)),
        Math.max(-30, Math.min(30, fy)),
        Math.max(-30, Math.min(30, fz)),
      ];
    }

    const wmAfter = computeFKWorldMats(model, rotMap, rootOffset);
    const solved = [wmAfter[iC][12], wmAfter[iC][13], wmAfter[iC][14]];
    return { limb, solved, errorMm: vLen(vSub(solved, T)) * 1000, hingeDeg };
  }

  function applyClavicleAutoLiftJS(model, rotMap, rootOffset, targets) {
    const bmap = model.boneIndex;
    const wm = computeFKWorldMats(model, rotMap, rootOffset);
    const iSp2 = bmap["mixamorig:Spine2"];
    if (iSp2 === undefined) return;
    const R_sp2_T = mat3Transpose(mat3FromColMat4(wm[iSp2]));

    for (const [limb, bClav, bArm, side] of [
      ["LeftHand",  "mixamorig:LeftShoulder",  "mixamorig:LeftArm",   1],
      ["RightHand", "mixamorig:RightShoulder", "mixamorig:RightArm", -1],
    ]) {
      if (!targets[limb]) continue;
      const iArm = bmap[bArm];
      if (iArm === undefined) continue;
      const P_sh = [wm[iArm][12], wm[iArm][13], wm[iArm][14]];
      const rel = mat3MulVec(R_sp2_T, vSub(targets[limb].pos, P_sh));
      let elev = Math.max(-0.25, Math.min(1.0, (rel[1] - 0.05) / 0.45)) * 16.0;
      if (rel[1] < -0.35) elev = Math.max(-6.0, (rel[1] + 0.35) * 18.0);
      const protract = Math.max(-0.3, Math.min(1.0, (rel[2] - 0.15) / 0.45)) * 12.0;
      rotMap[bClav] = [0, -side * protract, side * elev];
    }
  }

  function solveLookAtJS(model, rotMap, rootOffset, lookTarget) {
    const bmap = model.boneIndex;
    const iSp2 = bmap["mixamorig:Spine2"], iHead = bmap["mixamorig:Head"];
    if (iSp2 === undefined || iHead === undefined) return;
    const wm = computeFKWorldMats(model, rotMap, rootOffset);
    const R_sp2 = mat3FromColMat4(wm[iSp2]);
    const R_head = mat3FromColMat4(wm[iHead]);
    const P_eyes = vAdd([wm[iHead][12], wm[iHead][13], wm[iHead][14]], mat3MulVec(R_head, [0, 0.11, 0.09]));
    const vW = vSub(lookTarget, P_eyes);
    if (vLen(vW) < 1e-4) return;
    const vL = mat3MulVec(mat3Transpose(R_sp2), vNorm(vW));
    const yawDeg = Math.max(-65, Math.min(65, Math.atan2(vL[0], vL[2] > -0.2 ? Math.max(vL[2], 1e-4) : vL[2]) * 180 / Math.PI));
    const pitchDeg = Math.max(-42, Math.min(48, -Math.asin(Math.max(-0.95, Math.min(0.95, vL[1]))) * 180 / Math.PI));
    rotMap["mixamorig:Neck"] = [pitchDeg * 0.35, yawDeg * 0.35, 0];
    rotMap["mixamorig:Head"] = [pitchDeg * 0.65, yawDeg * 0.65, 0];
  }

  // Smooth analytic torso lean toward far hand targets (zero external optimizer needed!)
  function applySimpleSpineReachJS(model, rotMap, rootOffset, targets, spineLean, autoSpineReach = true) {
    const bmap = model.boneIndex;
    const iSp2 = bmap["mixamorig:Spine2"];
    if (iSp2 === undefined) return;
    if (!autoSpineReach && !spineLean) return;
    let leanVec = [0, 0, 0];
    let leanW = 0;

    if (spineLean && spineLean.target) {
      const wm0 = computeFKWorldMats(model, rotMap, rootOffset);
      const P_sp2 = [wm0[iSp2][12], wm0[iSp2][13], wm0[iSp2][14]];
      const d = vSub(spineLean.target, P_sp2);
      const w = spineLean.weight !== undefined ? spineLean.weight : 0.45;
      leanVec = vAdd(leanVec, vScale(vNorm(d), w));
      leanW += w;
    }

    // Also lean gently if a hand target exceeds comfortable arm length (~0.51m)
    const wm0 = computeFKWorldMats(model, rotMap, rootOffset);
    if (autoSpineReach) {
      for (const [limb, bArm] of [["LeftHand", "mixamorig:LeftArm"], ["RightHand", "mixamorig:RightArm"]]) {
        if (!targets[limb] || bmap[bArm] === undefined) continue;
        const P_sh = [wm0[bmap[bArm]][12], wm0[bmap[bArm]][13], wm0[bmap[bArm]][14]];
        const d = vSub(targets[limb].pos, P_sh);
        const dist = vLen(d);
        if (dist > 0.50) {
          const excess = Math.min(1.0, (dist - 0.50) / 0.28);
          leanVec = vAdd(leanVec, vScale(vNorm(d), excess * 0.75));
          leanW += excess * 0.75;
        }
      }
    }

    if (leanW < 1e-4) return;
    // Map leanVec (+Z fwd -> +rx, +X left -> +ry/-rz, -Y down -> +rx) across 3 spine segments
    const fwdPitch = Math.max(-18, Math.min(48, (leanVec[2] * 26 - Math.min(0, leanVec[1]) * 38)));
    const yawTwist = Math.max(-36, Math.min(36, leanVec[0] * 32));
    const sideTilt = Math.max(-24, Math.min(24, -leanVec[0] * 18));
    for (const bn of ["mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2"]) {
      rotMap[bn] = [fwdPitch / 3, yawTwist / 3, sideTilt / 3];
    }
  }

  // IK Presets matching .agents/skills/ik-hooman/examples/
  const IK_PRESETS = {
    stand: {
      name: "Natural IK Stand",
      hipsOffset: [0, -0.02, 0],
      hipsRot: [0, 0, 0],
      groundFeet: true,
      lookAt: [0, 1.72, 1.10],
      targets: {
        LeftHand:  { pos: [ 0.34, 1.02, 0.14], pole: [ 0.48, 1.18, -0.35] },
        RightHand: { pos: [-0.34, 1.02, 0.14], pole: [-0.48, 1.18, -0.35] },
        LeftFoot:  { pos: [ 0.12, 0.088, 0.00], pole: [ 0.18, 0.50, 0.65], keep_flat: true, yaw_deg: 6 },
        RightFoot: { pos: [-0.12, 0.088, 0.00], pole: [-0.18, 0.50, 0.65], keep_flat: true, yaw_deg: -6 },
      },
      fkOverrides: {},
      spineLean: null,
    },
    reach: {
      name: "Reach Overhead",
      hipsOffset: [0, -0.04, 0],
      hipsRot: [2, 10, 0],
      groundFeet: true,
      lookAt: [0.24, 1.98, 0.48],
      spineLean: { target: [0.22, 1.85, 0.45], weight: 0.40 },
      targets: {
        LeftHand:  { pos: [ 0.22, 1.94, 0.42], pole: [ 0.48, 1.48, 0.05] },
        RightHand: { pos: [-0.36, 1.02, 0.16], pole: [-0.46, 1.12, -0.35] },
        LeftFoot:  { pos: [ 0.15, 0.088, 0.18], pole: [ 0.20, 0.52, 0.70], keep_flat: true, yaw_deg: 12 },
        RightFoot: { pos: [-0.15, 0.088,-0.14], pole: [-0.20, 0.52, 0.40], keep_flat: true, yaw_deg: -14 },
      },
      fkOverrides: {
        "mixamorig:LeftHandIndex1": [0,0,-25], "mixamorig:LeftHandIndex2": [0,0,-35],
        "mixamorig:LeftHandMiddle1": [0,0,-28], "mixamorig:LeftHandMiddle2": [0,0,-38],
        "mixamorig:LeftHandRing1": [0,0,-32], "mixamorig:LeftHandRing2": [0,0,-40],
        "mixamorig:LeftHandPinky1": [0,0,-35], "mixamorig:LeftHandPinky2": [0,0,-40],
      },
    },
    floor: {
      name: "Crouch Touch Floor",
      hipsOffset: [0, -0.39, -0.04],
      hipsRot: [18, -8, 0],
      groundFeet: true,
      lookAt: [-0.08, 0.12, 0.44],
      spineLean: { target: [-0.08, 0.25, 0.42], weight: 0.55 },
      targets: {
        RightHand: { pos: [-0.08, 0.16, 0.40], pole: [-0.38, 0.65, -0.05] },
        LeftHand:  { pos: [ 0.36, 0.72,-0.12], pole: [ 0.46, 0.92, -0.45] },
        LeftFoot:  { pos: [ 0.18, 0.088, 0.16], pole: [ 0.28, 0.48, 0.68], keep_flat: true, yaw_deg: 18 },
        RightFoot: { pos: [-0.18, 0.088,-0.10], pole: [-0.28, 0.48, 0.46], keep_flat: true, yaw_deg: -16 },
      },
      fkOverrides: {},
    },
    kick: {
      name: "Martial Arts High Kick",
      hipsOffset: [0, -0.04, 0],
      hipsRot: [-12, 18, 6],
      autoSpineReach: false,
      groundFeet: true,
      lookAt: [-0.06, 1.35, 1.30],
      spineLean: null,
      targets: {
        RightFoot: { pos: [-0.06, 1.24, 0.70], pole: [-0.14, 1.55, 0.35], keep_flat: false },
        LeftFoot:  { pos: [ 0.10, 0.088,-0.04], pole: [ 0.18, 0.50, 0.60], keep_flat: true, yaw_deg: 24 },
        LeftHand:  { pos: [ 0.22, 1.34, 0.36], pole: [ 0.42, 1.06, -0.10] },
        RightHand: { pos: [-0.18, 1.40, 0.40], pole: [-0.42, 1.12, -0.05] },
      },
      fkOverrides: {
        "mixamorig:RightFoot": [28, 0, 0],
        "mixamorig:LeftHandIndex1": [0,0,-78], "mixamorig:LeftHandIndex2": [0,0,-90],
        "mixamorig:LeftHandMiddle1": [0,0,-82], "mixamorig:LeftHandMiddle2": [0,0,-92],
        "mixamorig:LeftHandRing1": [0,0,-84], "mixamorig:LeftHandRing2": [0,0,-92],
        "mixamorig:LeftHandPinky1": [0,0,-86], "mixamorig:LeftHandPinky2": [0,0,-90],
        "mixamorig:RightHandIndex1": [0,0,78], "mixamorig:RightHandIndex2": [0,0,90],
        "mixamorig:RightHandMiddle1": [0,0,82], "mixamorig:RightHandMiddle2": [0,0,92],
        "mixamorig:RightHandRing1": [0,0,84], "mixamorig:RightHandRing2": [0,0,92],
        "mixamorig:RightHandPinky1": [0,0,86], "mixamorig:RightHandPinky2": [0,0,90],
      },
    },
  };

  // =========================================================================
  // 4. WEBGL STUDIO RENDERER
  // =========================================================================
  const glCanvas = document.getElementById("glCanvas");
  const hudCanvas = document.getElementById("hudCanvas");
  const hudCtx = hudCanvas.getContext("2d");

  const gl = glCanvas.getContext("webgl2", { antialias: true, alpha: true })
          || glCanvas.getContext("webgl", { antialias: true, alpha: true });
  if (!gl) { alert("WebGL is required."); return; }
  const isWebGL2 = (typeof WebGL2RenderingContext !== "undefined") && (gl instanceof WebGL2RenderingContext);
  if (!isWebGL2) gl.getExtension("OES_element_index_uint");

  function compileShader(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
    return sh;
  }
  function createProgram(vsSrc, fsSrc) {
    const prog = gl.createProgram();
    gl.attachShader(prog, compileShader(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compileShader(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    return prog;
  }

  const meshProg = createProgram(`
    attribute vec3 aPos;
    attribute vec3 aNorm;
    attribute float aWeightVis;
    uniform mat4 uVP;
    varying vec3 vPos;
    varying vec3 vNorm;
    varying float vWeight;
    void main() {
      vPos = aPos; vNorm = aNorm; vWeight = aWeightVis;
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
      vec3 hemi = mix(vec3(0.16, 0.19, 0.25), vec3(0.32, 0.34, 0.38), N.y * 0.5 + 0.5);
      vec3 albedo = mix(uBaseColor, heatColor(clamp(vWeight, 0.0, 1.0)), uShowWeights);
      vec3 lit = albedo * (hemi + dKey * vec3(0.86, 0.83, 0.79) + dFill * vec3(0.24, 0.29, 0.38) + dRim * vec3(0.22, 0.26, 0.34))
               + vec3(1.0, 0.96, 0.92) * spec
               + vec3(0.55, 0.72, 0.95) * fresnel * (0.4 + 0.6 * dRim);
      lit = pow(clamp(lit, 0.0, 1.0), vec3(1.0 / 1.08));
      gl_FragColor = vec4(lit, 1.0);
    }
  `);

  const lineProg = createProgram(`
    attribute vec3 aPos;
    attribute vec4 aCol;
    uniform mat4 uVP;
    varying vec4 vCol;
    void main() { vCol = aCol; gl_Position = uVP * vec4(aPos, 1.0); }
  `, `
    precision mediump float;
    varying vec4 vCol;
    void main() { gl_FragColor = vCol; }
  `);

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
    const rx = -1.12, rz = 0.0, H = 1.8288;
    pushLine(rx, 0, rz, rx, H, rz, 0.30, 0.62, 1.0, 0.55);
    for (let ft = 0; ft <= 6; ft++) {
      const y = ft * 0.3048;
      const tick = (ft === 0 || ft === 6) ? 0.10 : 0.05;
      pushLine(rx - tick, y, rz, rx + tick, y, rz, 0.30, 0.62, 1.0, 0.70);
    }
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

  const meshBufs = {
    pos: gl.createBuffer(), norm: gl.createBuffer(),
    wvis: gl.createBuffer(), idx: gl.createBuffer(), edgeIdx: gl.createBuffer(),
  };

  // =========================================================================
  // 5. FK PRESET POSES & PROCEDURAL ANIMATIONS (BIOMECHANICALLY VERIFIED)
  // =========================================================================
  const POSES = {
    tpose: { rootOffset: [0, 0, 0], rots: {} },
    apose: {
      rootOffset: [0, 0, 0],
      rots: {
        "mixamorig:LeftShoulder": [0, 0, -5], "mixamorig:RightShoulder": [0, 0, 5],
        "mixamorig:LeftArm": [0, 0, -56], "mixamorig:RightArm": [0, 0, 56],
        "mixamorig:LeftForeArm": [0, -16, 0], "mixamorig:RightForeArm": [0, 16, 0],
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
        "mixamorig:Spine": [0, 0, 5], "mixamorig:Spine1": [0, 0, 4],
        "mixamorig:Head": [-4, -8, -6], "mixamorig:LeftShoulder": [0, 0, 14],
        "mixamorig:LeftArm": [-85, 0, 26], "mixamorig:LeftForeArm": [0, -82, 0],
        "mixamorig:RightArm": [0, 0, 66], "mixamorig:RightForeArm": [0, 18, 0],
        "mixamorig:LeftUpLeg": [0, 0, 4], "mixamorig:RightUpLeg": [0, 0, -4],
      },
    },
    run: {
      rootOffset: [0, -0.05, 0],
      rots: {
        "mixamorig:Hips": [12, 0, 0], "mixamorig:Spine": [6, 9, 0], "mixamorig:Spine1": [4, 9, 0],
        "mixamorig:Head": [-14, -12, 0],
        "mixamorig:LeftArm": [0, 34, -66], "mixamorig:LeftForeArm": [0, -82, 0],
        "mixamorig:RightArm": [0, 38, 66], "mixamorig:RightForeArm": [0, 82, 0],
        "mixamorig:LeftUpLeg": [-48, 0, 0], "mixamorig:LeftLeg": [62, 0, 0], "mixamorig:LeftFoot": [-15, 0, 0],
        "mixamorig:RightUpLeg": [32, 0, 0], "mixamorig:RightLeg": [48, 0, 0], "mixamorig:RightFoot": [18, 0, 0],
      },
    },
    squat: {
      rootOffset: [0, -0.24, 0],
      rots: {
        "mixamorig:Spine": [18, 0, 0], "mixamorig:Spine1": [12, 0, 0], "mixamorig:Head": [-22, 0, 0],
        "mixamorig:LeftArm": [0, -68, -16], "mixamorig:LeftForeArm": [0, -24, 0],
        "mixamorig:RightArm": [0, 68, 16], "mixamorig:RightForeArm": [0, 24, 0],
        "mixamorig:LeftUpLeg": [-75, 0, 8], "mixamorig:LeftLeg": [98, 0, 0], "mixamorig:LeftFoot": [-23, 0, 0],
        "mixamorig:RightUpLeg": [-75, 0, -8], "mixamorig:RightLeg": [98, 0, 0], "mixamorig:RightFoot": [-23, 0, 0],
      },
    },
    victory: {
      rootOffset: [0, 0, 0],
      rots: {
        "mixamorig:Spine": [-6, 0, 0], "mixamorig:Spine1": [-6, 0, 0], "mixamorig:Head": [-12, 0, 0],
        "mixamorig:LeftShoulder": [0, 0, 16], "mixamorig:RightShoulder": [0, 0, -16],
        "mixamorig:LeftArm": [-68, 0, 50], "mixamorig:RightArm": [-68, 0, -50],
        "mixamorig:LeftForeArm": [0, -24, 0], "mixamorig:RightForeArm": [0, 24, 0],
        "mixamorig:LeftUpLeg": [0, 0, 8], "mixamorig:RightUpLeg": [0, 0, -8],
      },
    },
  };

  function evalProceduralAnim(animName, t) {
    const r = {};
    let rootOffset = [0, 0, 0];
    if (animName === "idle") {
      const b = Math.sin(t * 1.9), sway = Math.sin(t * 0.95);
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
      const w = t * 4.4, s = Math.sin(w), c = Math.cos(w);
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
      r["mixamorig:LeftArm"] = [0, s * 22, -68];
      r["mixamorig:LeftForeArm"] = [0, -(Math.max(0, -s) * 28 + 14), 0];
      r["mixamorig:RightArm"] = [0, s * 22, 68];
      r["mixamorig:RightForeArm"] = [0, Math.max(0, s) * 28 + 14, 0];
    } else if (animName === "run") {
      const w = t * 7.2, s = Math.sin(w), c = Math.cos(w);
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
  // 6. APPLICATION STATE & INTERACTIVE IK CONTROLLER
  // =========================================================================
  const state = {
    model: null,
    selectedBone: 0,
    manualRots: {},
    targetRots: {},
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
    // Camera
    yaw: 0.55, pitch: 0.14, dist: 3.15, target: [0, 0.92, 0],
    lastVP: mat4Identity(),
    lastEye: [0, 1, 3],
    // Interactive IK state
    ikEnabled: false,
    ikSelectedHandle: "LeftHand",
    ikAutoClavicle: true,
    ikAutoSpineReach: true,
    ikKeepFlat: true,
    ikLookAtEnabled: true,
    ikGroundFeet: false,
    ikGroundShift: 0,
    ikHipsRot: [0, 0, 0],
    ikSpineLean: null,
    ikFKOverrides: {},
    ikTargets: {},   // LeftHand/RightHand/LeftFoot/RightFoot -> {pos, pole, keep_flat, yaw_deg, pitch_deg}
    ikHipsPos: [0, 0.985, 0],
    ikLookAtPos: [0, 1.72, 1.10],
    ikHandleScreenPos: [], // [{id, x, y, color, label}]
    ikLastReports: {},
    // Skinning scratch
    worldMats: [], skinMats: [], jointScreenPos: [],
  };

  function captureCurrentPoseToIK() {
    const m = state.model;
    if (!m || !m.bones.length) return;
    const bmap = m.boneIndex;
    const wm = state.worldMats;
    const getPos = (bn) => {
      const i = bmap[bn];
      return i !== undefined ? [wm[i][12], wm[i][13], wm[i][14]] : [0, 0, 0];
    };
    state.ikHipsPos = getPos("mixamorig:Hips");
    state.ikHipsRot = (state.manualRots["mixamorig:Hips"] || [0, 0, 0]).slice();
    state.ikSpineLean = null;
    state.ikFKOverrides = {};
    // Preserve finger curls as FK overrides
    for (const [k, v] of Object.entries(state.manualRots)) {
      if (k.includes("Hand") && !k.endsWith("Hand")) state.ikFKOverrides[k] = v.slice();
    }
    state.ikTargets = {
      LeftHand:  { pos: getPos("mixamorig:LeftHand"),  pole: null },
      RightHand: { pos: getPos("mixamorig:RightHand"), pole: null },
      LeftFoot:  { pos: getPos("mixamorig:LeftFoot"),  pole: null, keep_flat: true, yaw_deg: 0 },
      RightFoot: { pos: getPos("mixamorig:RightFoot"), pole: null, keep_flat: true, yaw_deg: 0 },
    };
    const headP = getPos("mixamorig:Head");
    state.ikLookAtPos = [headP[0], headP[1] + 0.10, headP[2] + 1.05];
  }

  function solveInteractiveIK() {
    const m = state.model;
    if (!m || !m.bones.length) return;
    const hipsRest = m.bones[0].translation;
    const rootOffset = [
      state.ikHipsPos[0] - hipsRest[0],
      state.ikHipsPos[1] - hipsRest[1],
      state.ikHipsPos[2] - hipsRest[2],
    ];
    const rots = {};
    if (state.ikHipsRot.some((v) => Math.abs(v) > 1e-4)) {
      rots["mixamorig:Hips"] = state.ikHipsRot.slice();
    }

    // 1. Spine lean / reach
    applySimpleSpineReachJS(m, rots, rootOffset, state.ikTargets, state.ikSpineLean, state.ikAutoSpineReach);

    // 2. Clavicle auto-lift
    if (state.ikAutoClavicle) {
      applyClavicleAutoLiftJS(m, rots, rootOffset, state.ikTargets);
    }

    // 3. Analytic 2-bone IK for all 4 limbs
    state.ikLastReports = {};
    for (const limb of ["LeftHand", "RightHand", "LeftFoot", "RightFoot"]) {
      const cfg = state.ikTargets[limb];
      if (!cfg) continue;
      const keepFlat = (cfg.keep_flat !== undefined) ? (cfg.keep_flat && state.ikKeepFlat) : state.ikKeepFlat;
      const rep = solveTwoBoneIKJS(m, rots, rootOffset, limb, cfg.pos, cfg.pole, {
        forearm_twist_deg: cfg.forearm_twist_deg || 0,
        keep_flat: keepFlat,
        yaw_deg: cfg.yaw_deg || 0,
        pitch_deg: cfg.pitch_deg || 0,
      });
      if (rep) state.ikLastReports[limb] = rep;
    }

    // 4. Gaze Look-At
    if (state.ikLookAtEnabled) {
      solveLookAtJS(m, rots, rootOffset, state.ikLookAtPos);
    }

    // 5. FK overrides (fingers, etc.)
    for (const [k, v] of Object.entries(state.ikFKOverrides)) {
      rots[k] = v.slice();
    }

    state.manualRots = rots;
    state.targetRots = {};
    for (const [k, v] of Object.entries(rots)) state.targetRots[k] = v.slice();
    state.ikGroundShift = 0;
    state.currentRootOffset = rootOffset.slice();
    state.targetRootOffset = rootOffset.slice();

    evaluateSkinning();

    if (state.ikGroundFeet) {
      let minY = Infinity;
      const pp = m.posedPos;
      for (let i = 1; i < pp.length; i += 3) if (pp[i] < minY) minY = pp[i];
      if (Math.abs(minY) > 1e-4) {
        state.ikGroundShift = -minY;
        state.currentRootOffset[1] += state.ikGroundShift;
        state.targetRootOffset[1] = state.currentRootOffset[1];
        evaluateSkinning();
      }
    }

    syncIKSliders();
    syncSlidersToBone();
  }

  function applyIKPreset(key) {
    const p = IK_PRESETS[key] || IK_PRESETS.stand;
    setAnim("none");
    setIKMode(true, false);
    const hipsRest = state.model.bones[0].translation;
    state.ikHipsPos = vAdd(hipsRest, p.hipsOffset);
    state.ikHipsRot = p.hipsRot.slice();
    state.ikLookAtPos = p.lookAt.slice();
    state.ikAutoClavicle = p.autoClavicle !== false;
    state.ikAutoSpineReach = p.autoSpineReach !== false;
    state.ikKeepFlat = true;
    state.ikLookAtEnabled = !!p.lookAt;
    state.ikGroundFeet = !!p.groundFeet;
    document.getElementById("chkIKClavicle").checked = state.ikAutoClavicle;
    document.getElementById("chkIKSpineReach").checked = state.ikAutoSpineReach;
    document.getElementById("chkIKKeepFlat").checked = state.ikKeepFlat;
    document.getElementById("chkIKLookAt").checked = state.ikLookAtEnabled;
    document.getElementById("chkIKGround").checked = state.ikGroundFeet;
    state.ikSpineLean = p.spineLean ? { target: p.spineLean.target.slice(), weight: p.spineLean.weight } : null;
    state.ikTargets = {};
    for (const [k, v] of Object.entries(p.targets)) {
      state.ikTargets[k] = {
        pos: v.pos.slice(),
        pole: v.pole ? v.pole.slice() : null,
        keep_flat: v.keep_flat,
        yaw_deg: v.yaw_deg || 0,
        pitch_deg: v.pitch_deg || 0,
        forearm_twist_deg: v.forearm_twist_deg || 0,
      };
    }
    state.ikFKOverrides = {};
    for (const [k, v] of Object.entries(p.fkOverrides || {})) state.ikFKOverrides[k] = v.slice();
    solveInteractiveIK();
    document.querySelectorAll("#ikPresetButtons button").forEach((b) => {
      b.classList.toggle("ik-active", b.dataset.ik === key);
    });
  }

  function setIKMode(enabled, capture = true) {
    state.ikEnabled = enabled;
    document.querySelectorAll("#ikPresetButtons button").forEach((b) => b.classList.remove("ik-active"));
    if (enabled) {
      if (state.anim !== "none") setAnim("none");
      if (capture) captureCurrentPoseToIK();
    }
    document.getElementById("ikControlsPanel").style.display = enabled ? "block" : "none";
    document.getElementById("ikBadge").classList.toggle("visible", enabled);
    const btn = document.getElementById("btnToggleIK");
    btn.textContent = enabled ? "Disable IK" : "Enable IK";
    btn.classList.toggle("ik-active", enabled);
    if (enabled) syncIKSliders();
  }

  function getSelectedIKPos() {
    const id = state.ikSelectedHandle;
    let p;
    if (id === "Hips") p = state.ikHipsPos;
    else if (id === "LookAt") p = state.ikLookAtPos;
    else if (id.endsWith("Pole")) {
      const limb = id.slice(0, -4);
      const cfg = state.ikTargets[limb];
      p = cfg ? (cfg.pole || getDefaultIKPole(limb)) : [0, 1, 0];
    }
    else p = state.ikTargets[id] ? state.ikTargets[id].pos : [0, 1, 0];
    return displayIKPos(p);
  }

  function getDefaultIKPole(limb) {
    const bA = {
      LeftHand: "mixamorig:LeftArm", RightHand: "mixamorig:RightArm",
      LeftFoot: "mixamorig:LeftUpLeg", RightFoot: "mixamorig:RightUpLeg",
    }[limb];
    const i = bA && state.model ? state.model.boneIndex[bA] : undefined;
    if (i === undefined || !state.worldMats[i]) return [0, 1, 0];
    const M = state.worldMats[i];
    const P = [M[12], M[13] - state.ikGroundShift, M[14]];
    const side = limb.startsWith("Left") ? 1 : -1;
    return limb.endsWith("Hand")
      ? vAdd(P, [side * 0.35, -0.45, -0.55])
      : vAdd(P, [side * 0.14, -0.30, 0.70]);
  }

  function displayIKPos(pos) {
    return [pos[0], pos[1] + state.ikGroundShift, pos[2]];
  }

  function setSelectedIKPos(pos) {
    const id = state.ikSelectedHandle;
    const raw = [pos[0], pos[1] - state.ikGroundShift, pos[2]];
    if (id === "Hips") state.ikHipsPos = raw;
    else if (id === "LookAt") state.ikLookAtPos = raw;
    else if (id.endsWith("Pole")) {
      const limb = id.slice(0, -4);
      if (state.ikTargets[limb]) state.ikTargets[limb].pole = raw;
    }
    else if (state.ikTargets[id]) state.ikTargets[id].pos = raw;
  }

  function syncIKSliders() {
    const p = getSelectedIKPos();
    ["X", "Y", "Z"].forEach((ax, i) => {
      document.getElementById("ik" + ax).value = p[i].toFixed(2);
      document.getElementById("ik" + ax + "Val").textContent = p[i].toFixed(2) + "m";
    });
    const rep = state.ikLastReports[state.ikSelectedHandle];
    const st = document.getElementById("ikStatus");
    if (rep) {
      st.textContent = `${rep.limb}: (${p[0].toFixed(2)}, ${p[1].toFixed(2)}, ${p[2].toFixed(2)}) m · hinge ${rep.hingeDeg.toFixed(0)}° · err ${rep.errorMm.toFixed(1)} mm`;
    } else if (state.ikEnabled) {
      st.textContent = `${state.ikSelectedHandle}: (${p[0].toFixed(2)}, ${p[1].toFixed(2)}, ${p[2].toFixed(2)}) m — drag handle in 3D or use sliders`;
    } else {
      st.textContent = "Enable IK to drag hands, feet, hips, and gaze target directly in 3D with anatomical elbow/knee hinges.";
    }
  }

  function setupModel(model) {
    state.model = model;
    state.manualRots = {};
    state.targetRots = {};
    for (const [k, v] of Object.entries(model.initialRots || {})) {
      state.manualRots[k] = v.slice();
      state.targetRots[k] = v.slice();
    }
    state.currentRootOffset = [0, 0, 0];
    state.targetRootOffset = [0, 0, 0];
    state.ikGroundShift = 0;
    state.selectedBone = 0;
    setIKMode(false, false);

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
      "Spine & Head": [], "Left Arm & Hand": [], "Right Arm & Hand": [],
      "Left Leg & Foot": [], "Right Leg & Foot": [],
    };
    bones.forEach((b) => {
      if (b.name.includes("Left") && (b.name.includes("Leg") || b.name.includes("Foot") || b.name.includes("Toe")))
        groups["Left Leg & Foot"].push(b);
      else if (b.name.includes("Right") && (b.name.includes("Leg") || b.name.includes("Foot") || b.name.includes("Toe")))
        groups["Right Leg & Foot"].push(b);
      else if (b.name.includes("Left")) groups["Left Arm & Hand"].push(b);
      else if (b.name.includes("Right")) groups["Right Arm & Hand"].push(b);
      else groups["Spine & Head"].push(b);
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
    const wv = m.weightVis, J = m.joints, W = m.weights;
    for (let i = 0; i < m.vertexCount; i++) {
      let sum = 0; const b4 = i * 4;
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
      if (b.parent < 0) state.worldMats[i].set(tmpLocal);
      else mat4Mul(state.worldMats[i], state.worldMats[b.parent], tmpLocal);
      mat4Mul(state.skinMats[i], state.worldMats[i], m.ibms[i]);
    }

    const rp = m.restPos, rn = m.restNorm, pp = m.posedPos, pn = m.posedNorm;
    const J = m.joints, W = m.weights, SM = state.skinMats, nV = m.vertexCount;
    for (let i = 0; i < nV; i++) {
      const i3 = i * 3, i4 = i * 4;
      const vx = rp[i3], vy = rp[i3 + 1], vz = rp[i3 + 2];
      const nx = rn[i3], ny = rn[i3 + 1], nz = rn[i3 + 2];
      let px = 0, py = 0, pz = 0, qx = 0, qy = 0, qz = 0;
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
  // 7. MAIN RENDER LOOP & 2D HUD (SKELETON + DRAGGABLE IK HANDLES)
  // =========================================================================
  let lastTs = performance.now();

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.floor(window.innerWidth * dpr), h = Math.floor(window.innerHeight * dpr);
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

    if (state.anim !== "none") {
      if (state.animPlaying) state.animTime += dt * state.animSpeed;
      const frame = evalProceduralAnim(state.anim, state.animTime);
      evaluateSkinning(frame.rots, frame.rootOffset);
    } else if (!state.ikEnabled) {
      let dirty = false;
      const lerpK = Math.min(1, dt * 10);
      for (let i = 0; i < 3; i++) {
        const diff = state.targetRootOffset[i] - state.currentRootOffset[i];
        if (Math.abs(diff) > 1e-4) { state.currentRootOffset[i] += diff * lerpK; dirty = true; }
      }
      const allKeys = new Set([...Object.keys(state.manualRots), ...Object.keys(state.targetRots)]);
      for (const k of allKeys) {
        const cur = state.manualRots[k] || [0, 0, 0];
        const tgt = state.targetRots[k] || [0, 0, 0];
        let changed = false;
        for (let a = 0; a < 3; a++) {
          const d = tgt[a] - cur[a];
          if (Math.abs(d) > 0.05) { cur[a] += d * lerpK; changed = true; }
          else if (cur[a] !== tgt[a]) { cur[a] = tgt[a]; changed = true; }
        }
        if (changed) { state.manualRots[k] = cur; dirty = true; }
      }
      if (dirty) { evaluateSkinning(); syncSlidersToBone(); }
    }

    const w = glCanvas.width, h = glCanvas.height;
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);

    const cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
    const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw);
    const eye = [
      state.target[0] + state.dist * cp * sy,
      state.target[1] + state.dist * sp,
      state.target[2] + state.dist * cp * cy,
    ];
    state.lastEye = eye;
    const proj = mat4Perspective(36 * Math.PI / 180, w / h, 0.03, 50.0);
    const view = mat4LookAt(eye, state.target, [0, 1, 0]);
    const vp = mat4Mul(new Float32Array(16), proj, view);
    state.lastVP = vp;

    if (state.showGrid) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(lineProg);
      gl.uniformMatrix4fv(gl.getUniformLocation(lineProg, "uVP"), false, vp);
      const lp = gl.getAttribLocation(lineProg, "aPos"), lc = gl.getAttribLocation(lineProg, "aCol");
      gl.bindBuffer(gl.ARRAY_BUFFER, gridGeo.pBuf);
      gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, gridGeo.cBuf);
      gl.enableVertexAttribArray(lc); gl.vertexAttribPointer(lc, 4, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.LINES, 0, gridGeo.count);
      gl.disableVertexAttribArray(lp); gl.disableVertexAttribArray(lc);
      gl.disable(gl.BLEND);
    }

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
    gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.norm);
    gl.enableVertexAttribArray(aNorm); gl.vertexAttribPointer(aNorm, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.wvis);
    gl.enableVertexAttribArray(aWVis); gl.vertexAttribPointer(aWVis, 1, gl.FLOAT, false, 0, 0);

    if (state.showWireframe) { gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.0, 1.0); }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.idx);
    gl.drawElements(gl.TRIANGLES, state.model.indices.length, gl.UNSIGNED_INT, 0);
    if (state.showWireframe) gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.disableVertexAttribArray(aPos); gl.disableVertexAttribArray(aNorm); gl.disableVertexAttribArray(aWVis);

    if (state.showWireframe) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(lineProg);
      gl.uniformMatrix4fv(gl.getUniformLocation(lineProg, "uVP"), false, vp);
      const lp = gl.getAttribLocation(lineProg, "aPos"), lc = gl.getAttribLocation(lineProg, "aCol");
      gl.bindBuffer(gl.ARRAY_BUFFER, meshBufs.pos);
      gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp, 3, gl.FLOAT, false, 0, 0);
      gl.disableVertexAttribArray(lc); gl.vertexAttrib4f(lc, 0.12, 0.16, 0.22, 0.42);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, meshBufs.edgeIdx);
      gl.drawElements(gl.LINES, state.model.edgeIndices.length, gl.UNSIGNED_INT, 0);
      gl.disableVertexAttribArray(lp); gl.disable(gl.BLEND);
    }

    drawHUD(vp, w, h);
  }

  function projectToScreen(vp, x, y, z, w, h) {
    const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
    const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
    const cz = vp[2] * x + vp[6] * y + vp[10] * z + vp[14];
    const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
    if (cw <= 0.01) return null;
    return { x: (cx / cw * 0.5 + 0.5) * w, y: (0.5 - cy / cw * 0.5) * h, z: cz / cw };
  }

  function drawHUD(vp, w, h) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    hudCtx.clearRect(0, 0, w, h);
    state.jointScreenPos = [];
    state.ikHandleScreenPos = [];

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

    if (state.showSkeleton && state.model.bones.length) {
      const bones = state.model.bones;
      const pts = bones.map((_, i) => {
        const M = state.worldMats[i];
        return projectToScreen(vp, M[12], M[13], M[14], w, h);
      });
      hudCtx.lineCap = "round";
      for (let i = 0; i < bones.length; i++) {
        const p = bones[i].parent;
        if (p < 0 || !pts[i] || !pts[p]) continue;
        const isSel = !state.ikEnabled && (i === state.selectedBone || p === state.selectedBone);
        hudCtx.beginPath();
        hudCtx.moveTo(pts[p].x, pts[p].y);
        hudCtx.lineTo(pts[i].x, pts[i].y);
        hudCtx.strokeStyle = isSel ? "rgba(255, 210, 75, 0.95)" : "rgba(85, 165, 255, 0.65)";
        hudCtx.lineWidth = (isSel ? 2.6 : 1.4) * dpr;
        hudCtx.stroke();
      }
      for (let i = 0; i < bones.length; i++) {
        const pt = pts[i];
        if (!pt) continue;
        state.jointScreenPos.push({ x: pt.x / dpr, y: pt.y / dpr, idx: i });
        const isSel = !state.ikEnabled && (i === state.selectedBone);
        const isFinger = bones[i].name.includes("Hand") && !bones[i].name.endsWith("Hand");
        const r = (isSel ? 5.5 : (isFinger ? 2.0 : 3.2)) * dpr;
        hudCtx.beginPath();
        hudCtx.arc(pt.x, pt.y, r, 0, Math.PI * 2);
        hudCtx.fillStyle = isSel ? "#ffd24b" : "#ff5a4f";
        hudCtx.fill();
        hudCtx.lineWidth = 1.1 * dpr;
        hudCtx.strokeStyle = "rgba(255,255,255,0.85)";
        hudCtx.stroke();
        if (isSel) {
          hudCtx.font = `600 ${11 * dpr}px -apple-system, sans-serif`;
          hudCtx.fillStyle = "#ffd24b";
          hudCtx.textAlign = "left";
          hudCtx.fillText(bones[i].name.replace("mixamorig:", ""), pt.x + 8 * dpr, pt.y + 4 * dpr);
        }
      }
    }

    // Draw Interactive 3D IK Handles when IK Mode is ON
    if (state.ikEnabled) {
      const handles = [
        { id: "LeftHand",  pos: state.ikTargets.LeftHand && displayIKPos(state.ikTargets.LeftHand.pos),   color: "#2ecc71", label: "L Hand" },
        { id: "RightHand", pos: state.ikTargets.RightHand && displayIKPos(state.ikTargets.RightHand.pos), color: "#2ecc71", label: "R Hand" },
        { id: "LeftFoot",  pos: state.ikTargets.LeftFoot && displayIKPos(state.ikTargets.LeftFoot.pos),   color: "#38bdf8", label: "L Foot" },
        { id: "RightFoot", pos: state.ikTargets.RightFoot && displayIKPos(state.ikTargets.RightFoot.pos), color: "#38bdf8", label: "R Foot" },
        { id: "Hips",      pos: displayIKPos(state.ikHipsPos), color: "#c084fc", label: "Hips" },
      ];
      for (const [limb, label] of [
        ["LeftHand", "L Elbow Pole"], ["RightHand", "R Elbow Pole"],
        ["LeftFoot", "L Knee Pole"], ["RightFoot", "R Knee Pole"],
      ]) {
        const cfg = state.ikTargets[limb];
        if (cfg) {
          handles.push({
            id: limb + "Pole",
            pos: displayIKPos(cfg.pole || getDefaultIKPole(limb)),
            color: "#22d3ee",
            label,
          });
        }
      }
      if (state.ikLookAtEnabled) {
        handles.push({ id: "LookAt", pos: displayIKPos(state.ikLookAtPos), color: "#facc15", label: "Gaze" });
      }
      // Subtle dashed gaze ray from Head to LookAt handle
      if (state.ikLookAtEnabled && state.model.boneIndex["mixamorig:Head"] !== undefined) {
        const hi = state.model.boneIndex["mixamorig:Head"];
        const M = state.worldMats[hi];
        const hp = projectToScreen(vp, M[12], M[13] + 0.11, M[14], w, h);
        const gazePos = displayIKPos(state.ikLookAtPos);
        const lp = projectToScreen(vp, gazePos[0], gazePos[1], gazePos[2], w, h);
        if (hp && lp) {
          hudCtx.save();
          hudCtx.setLineDash([5 * dpr, 5 * dpr]);
          hudCtx.beginPath();
          hudCtx.moveTo(hp.x, hp.y); hudCtx.lineTo(lp.x, lp.y);
          hudCtx.strokeStyle = "rgba(250, 204, 21, 0.55)";
          hudCtx.lineWidth = 1.4 * dpr;
          hudCtx.stroke();
          hudCtx.restore();
        }
      }

      for (const hd of handles) {
        if (!hd.pos) continue;
        const sp = projectToScreen(vp, hd.pos[0], hd.pos[1], hd.pos[2], w, h);
        if (!sp) continue;
        state.ikHandleScreenPos.push({ id: hd.id, x: sp.x / dpr, y: sp.y / dpr });
        const isSel = (hd.id === state.ikSelectedHandle);
        const r = (isSel ? 11 : 8.5) * dpr;

        // Outer glowing ring + crosshair
        hudCtx.beginPath();
        hudCtx.arc(sp.x, sp.y, r, 0, Math.PI * 2);
        hudCtx.fillStyle = isSel ? "rgba(255,255,255,0.22)" : "rgba(15,20,30,0.45)";
        hudCtx.fill();
        hudCtx.lineWidth = (isSel ? 2.6 : 1.9) * dpr;
        hudCtx.strokeStyle = hd.color;
        hudCtx.stroke();

        // Crosshair ticks
        const cLen = (isSel ? 15 : 11) * dpr;
        hudCtx.beginPath();
        hudCtx.moveTo(sp.x - cLen, sp.y); hudCtx.lineTo(sp.x - r + 2*dpr, sp.y);
        hudCtx.moveTo(sp.x + r - 2*dpr, sp.y); hudCtx.lineTo(sp.x + cLen, sp.y);
        hudCtx.moveTo(sp.x, sp.y - cLen); hudCtx.lineTo(sp.x, sp.y - r + 2*dpr);
        hudCtx.moveTo(sp.x, sp.y + r - 2*dpr); hudCtx.lineTo(sp.x, sp.y + cLen);
        hudCtx.strokeStyle = hd.color;
        hudCtx.lineWidth = 1.6 * dpr;
        hudCtx.stroke();

        // Label
        hudCtx.font = `650 ${10.5 * dpr}px -apple-system, sans-serif`;
        hudCtx.fillStyle = isSel ? "#fff" : hd.color;
        hudCtx.textAlign = "left";
        hudCtx.fillText(hd.label, sp.x + cLen + 4 * dpr, sp.y + 3.5 * dpr);
      }
    }
  }

  // =========================================================================
  // 8. POINTER ORBIT / PAN / ZOOM & 3D IK HANDLE DRAGGING
  // =========================================================================
  const stage = document.getElementById("stage");
  let dragMode = null, downX = 0, downY = 0, lastX = 0, lastY = 0, moved = false;
  let dragIKId = null, dragPlanePoint = [0, 0, 0], dragPlaneNormal = [0, 0, 1];

  function screenToWorldRay(clientX, clientY) {
    const nx = (clientX / window.innerWidth) * 2 - 1;
    const ny = 1 - (clientY / window.innerHeight) * 2;
    const invVP = mat4Invert(state.lastVP);
    const unproj = (nz) => {
      const x = invVP[0]*nx + invVP[4]*ny + invVP[8]*nz + invVP[12];
      const y = invVP[1]*nx + invVP[5]*ny + invVP[9]*nz + invVP[13];
      const z = invVP[2]*nx + invVP[6]*ny + invVP[10]*nz + invVP[14];
      const w = invVP[3]*nx + invVP[7]*ny + invVP[11]*nz + invVP[15];
      return [x/w, y/w, z/w];
    };
    const pNear = unproj(-1), pFar = unproj(1);
    return { origin: pNear, dir: vNorm(vSub(pFar, pNear)) };
  }

  function intersectRayPlane(ray, planePt, planeNorm) {
    const denom = vDot(ray.dir, planeNorm);
    if (Math.abs(denom) < 1e-5) return null;
    const t = vDot(vSub(planePt, ray.origin), planeNorm) / denom;
    if (t < 0) return null;
    return vAdd(ray.origin, vScale(ray.dir, t));
  }

  function hitTestIKHandle(clientX, clientY) {
    if (!state.ikEnabled) return null;
    let best = null, bestD = 18;
    for (const h of state.ikHandleScreenPos) {
      const d = Math.hypot(h.x - clientX, h.y - clientY);
      if (d < bestD) { bestD = d; best = h.id; }
    }
    return best;
  }

  stage.addEventListener("pointerdown", (e) => {
    downX = lastX = e.clientX; downY = lastY = e.clientY; moved = false;

    const ikHit = (e.button === 0 && !e.shiftKey) ? hitTestIKHandle(e.clientX, e.clientY) : null;
    if (ikHit) {
      dragMode = "ik";
      dragIKId = ikHit;
      state.ikSelectedHandle = ikHit;
      document.getElementById("ikHandleSelect").value = ikHit;
      dragPlanePoint = getSelectedIKPos().slice();
      // Alt-drag slides horizontally on the XZ floor plane; normal drag moves parallel to screen
      dragPlaneNormal = e.altKey ? [0, 1, 0] : vNorm(vSub(state.target, state.lastEye));
      syncIKSliders();
      stage.classList.add("dragging");
      stage.setPointerCapture(e.pointerId);
      return;
    }

    dragMode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit";
    stage.classList.add("dragging");
    stage.setPointerCapture(e.pointerId);
  });

  stage.addEventListener("pointermove", (e) => {
    if (!dragMode) {
      stage.classList.toggle("ik-hover", hitTestIKHandle(e.clientX, e.clientY) !== null);
      return;
    }
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    lastX = e.clientX; lastY = e.clientY;
    if (Math.hypot(e.clientX - downX, e.clientY - downY) > 4) moved = true;

    if (dragMode === "ik" && dragIKId) {
      const planeN = e.altKey ? [0, 1, 0] : dragPlaneNormal;
      const ray = screenToWorldRay(e.clientX, e.clientY);
      const hit = intersectRayPlane(ray, dragPlanePoint, planeN);
      if (hit) {
        hit[0] = Math.max(-1.2, Math.min(1.2, hit[0]));
        hit[1] = Math.max(0.0,  Math.min(2.3, hit[1]));
        hit[2] = Math.max(-1.0, Math.min(1.3, hit[2]));
        state.ikSelectedHandle = dragIKId;
        setSelectedIKPos(hit);
        state.ikSpineLean = null;
        solveInteractiveIK();
      }
      return;
    }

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
    if (!moved && dragMode !== "ik" && state.showSkeleton && !state.ikEnabled) {
      let best = -1, bestD = 14;
      for (const j of state.jointScreenPos) {
        const d = Math.hypot(j.x - e.clientX, j.y - e.clientY);
        if (d < bestD) { bestD = d; best = j.idx; }
      }
      if (best >= 0) selectBone(best);
    }
    dragMode = null; dragIKId = null;
  });
  stage.addEventListener("pointercancel", () => {
    stage.classList.remove("dragging", "ik-hover");
    dragMode = null; dragIKId = null;
  });

  stage.addEventListener("contextmenu", (e) => e.preventDefault());
  stage.addEventListener("wheel", (e) => {
    e.preventDefault();
    state.dist = Math.max(0.45, Math.min(9.0, state.dist * Math.exp(e.deltaY * 0.0012)));
  }, { passive: false });

  // =========================================================================
  // 9. UI EVENT WIRING & SKILLS JSON IMPORT / EXPORT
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

  // IK UI wiring
  document.getElementById("btnToggleIK").addEventListener("click", () => {
    setIKMode(!state.ikEnabled, true);
    if (state.ikEnabled) solveInteractiveIK();
  });
  document.querySelectorAll("#ikPresetButtons button").forEach((btn) => {
    btn.addEventListener("click", () => applyIKPreset(btn.dataset.ik));
  });
  document.getElementById("ikHandleSelect").addEventListener("change", (e) => {
    state.ikSelectedHandle = e.target.value;
    syncIKSliders();
  });
  ["X", "Y", "Z"].forEach((ax, axisIdx) => {
    document.getElementById("ik" + ax).addEventListener("input", (e) => {
      if (!state.ikEnabled) setIKMode(true, true);
      const val = parseFloat(e.target.value);
      const p = getSelectedIKPos();
      p[axisIdx] = val;
      setSelectedIKPos(p);
      state.ikSpineLean = null;
      solveInteractiveIK();
    });
  });
  document.getElementById("chkIKClavicle").addEventListener("change", (e) => { state.ikAutoClavicle = e.target.checked; if (state.ikEnabled) solveInteractiveIK(); });
  document.getElementById("chkIKSpineReach").addEventListener("change", (e) => { state.ikAutoSpineReach = e.target.checked; if (state.ikEnabled) solveInteractiveIK(); });
  document.getElementById("chkIKKeepFlat").addEventListener("change", (e) => { state.ikKeepFlat = e.target.checked; if (state.ikEnabled) solveInteractiveIK(); });
  document.getElementById("chkIKLookAt").addEventListener("change", (e) => { state.ikLookAtEnabled = e.target.checked; if (state.ikEnabled) solveInteractiveIK(); });
  document.getElementById("chkIKGround").addEventListener("change", (e) => { state.ikGroundFeet = e.target.checked; if (state.ikEnabled) solveInteractiveIK(); });
  document.getElementById("btnIKReset").addEventListener("click", () => applyIKPreset("stand"));
  document.getElementById("btnIKBakeToFK").addEventListener("click", () => {
    setIKMode(false, false);
    syncSlidersToBone();
  });

  // FK UI wiring
  document.getElementById("boneSelect").addEventListener("change", (e) => selectBone(parseInt(e.target.value, 10)));
  ["X", "Y", "Z"].forEach((ax, axisIdx) => {
    document.getElementById("rot" + ax).addEventListener("input", (e) => {
      if (!state.model) return;
      if (state.anim !== "none") setAnim("none");
      if (state.ikEnabled) setIKMode(false, false);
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
          const mir = [cur[0], -cur[1], -cur[2]];
          state.manualRots[mName] = mir;
          state.targetRots[mName] = mir.slice();
        }
      }
      evaluateSkinning();
    });
  });
  document.getElementById("chkMirror").addEventListener("change", (e) => state.mirror = e.target.checked);
  document.getElementById("btnResetBone").addEventListener("click", () => {
    if (!state.model) return;
    if (state.anim !== "none") setAnim("none");
    if (state.ikEnabled) setIKMode(false, false);
    const b = state.model.bones[state.selectedBone];
    state.manualRots[b.name] = [0, 0, 0];
    state.targetRots[b.name] = [0, 0, 0];
    if (state.mirror) {
      const mName = mirrorBoneName(b.name);
      if (mName) { state.manualRots[mName] = [0, 0, 0]; state.targetRots[mName] = [0, 0, 0]; }
    }
    syncSlidersToBone(); evaluateSkinning();
  });
  document.getElementById("btnResetAll").addEventListener("click", () => {
    setIKMode(false, false); setAnim("none"); applyPresetPose("tpose");
  });

  function setAnim(name) {
    state.anim = name; state.animTime = 0;
    if (name !== "none" && state.ikEnabled) setIKMode(false, false);
    document.querySelectorAll("#animButtons button").forEach((b) => b.classList.toggle("active", b.dataset.anim === name));
    if (name === "none") evaluateSkinning();
  }
  function applyPresetPose(poseName) {
    setIKMode(false, false); setAnim("none");
    const p = POSES[poseName] || POSES.tpose;
    state.targetRots = {};
    for (const [k, v] of Object.entries(p.rots)) state.targetRots[k] = v.slice();
    state.targetRootOffset = p.rootOffset.slice();
    document.querySelectorAll("#poseButtons button").forEach((b) => b.classList.toggle("active", b.dataset.pose === poseName));
  }
  document.querySelectorAll("#animButtons button").forEach((btn) => btn.addEventListener("click", () => setAnim(btn.dataset.anim)));
  document.querySelectorAll("#poseButtons button").forEach((btn) => btn.addEventListener("click", () => applyPresetPose(btn.dataset.pose)));
  document.getElementById("btnPlayPause").addEventListener("click", (e) => {
    state.animPlaying = !state.animPlaying; e.target.textContent = state.animPlaying ? "Pause" : "Play";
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
      state.yaw = c.yaw; state.pitch = c.pitch; state.dist = c.dist; state.target = c.target.slice();
    });
  });

  const sidebar = document.getElementById("sidebar");
  document.getElementById("hideSidebar").addEventListener("click", () => sidebar.classList.add("collapsed"));
  document.getElementById("toggleSidebar").addEventListener("click", () => sidebar.classList.remove("collapsed"));

  // JSON Import (supports BOTH pose-hooman FK JSON and ik-hooman IK JSON!)
  function normalizeBone(k) {
    if (state.model.boneIndex[k] !== undefined) return k;
    if (state.model.boneIndex["mixamorig:" + k] !== undefined) return "mixamorig:" + k;
    return k;
  }

  function loadPoseOrIKJSON(spec) {
    if (!state.model) throw new Error("Wait for a model to finish loading before importing a pose.");
    if (spec.targets) {
      // ik-hooman IK spec!
      setAnim("none");
      setIKMode(true, false);
      const hipsRest = state.model.bones[0].translation;
      const hoff = (spec.hips && spec.hips.offset) ? spec.hips.offset : [0, 0, 0];
      state.ikHipsPos = vAdd(hipsRest, hoff);
      state.ikHipsRot = (spec.hips && spec.hips.rotation) ? spec.hips.rotation.slice() : [0, 0, 0];
      state.ikSpineLean = spec.spine_lean || null;
      state.ikAutoSpineReach = spec.auto_spine_reach !== false;
      state.ikAutoClavicle = spec.auto_clavicle !== false;
      state.ikKeepFlat = true;
      state.ikLookAtEnabled = !!spec.look_at;
      if (spec.look_at) {
        state.ikLookAtPos = spec.look_at.slice();
      } else {
        state.ikLookAtPos = [0, 1.72, 1.10];
      }
      state.ikGroundFeet = !!spec.ground_feet;
      document.getElementById("chkIKSpineReach").checked = state.ikAutoSpineReach;
      document.getElementById("chkIKClavicle").checked = state.ikAutoClavicle;
      document.getElementById("chkIKKeepFlat").checked = state.ikKeepFlat;
      document.getElementById("chkIKLookAt").checked = state.ikLookAtEnabled;
      document.getElementById("chkIKGround").checked = state.ikGroundFeet;
      state.ikTargets = {};
      for (const limb of ["LeftHand", "RightHand", "LeftFoot", "RightFoot"]) {
        if (spec.targets[limb]) {
          const t = Array.isArray(spec.targets[limb]) ? { pos: spec.targets[limb] } : spec.targets[limb];
          state.ikTargets[limb] = {
            pos: t.pos.slice(), pole: t.pole ? t.pole.slice() : null,
            keep_flat: t.keep_flat, yaw_deg: t.yaw_deg || 0, pitch_deg: t.pitch_deg || 0,
            forearm_twist_deg: t.forearm_twist_deg || 0,
          };
        }
      }
      state.ikFKOverrides = {};
      for (const [k, v] of Object.entries(spec.fk_overrides || {})) {
        state.ikFKOverrides[normalizeBone(k)] = v.slice();
      }
      solveInteractiveIK();
    } else if (spec.rotations) {
      // pose-hooman FK spec!
      setIKMode(false, false);
      setAnim("none");
      const rots = {};
      for (const [k, v] of Object.entries(spec.rotations)) rots[normalizeBone(k)] = v.slice();
      if (spec.mirror === "L->R" || spec.mirror === "R->L") {
        const src = spec.mirror === "L->R" ? "Left" : "Right";
        for (const [k, v] of Object.entries(rots)) {
          if (k.includes(src)) {
            const mk = mirrorBoneName(k);
            if (mk && !rots[mk]) rots[mk] = [v[0], -v[1], -v[2]];
          }
        }
      }
      state.targetRots = rots;
      state.manualRots = {};
      for (const [k, v] of Object.entries(rots)) state.manualRots[k] = v.slice();
      state.currentRootOffset = (spec.root_offset || [0, 0, 0]).slice();
      state.targetRootOffset = state.currentRootOffset.slice();
      evaluateSkinning();
      if (spec.ground_feet) {
        let minY = Infinity;
        for (let i = 1; i < state.model.posedPos.length; i += 3)
          if (state.model.posedPos[i] < minY) minY = state.model.posedPos[i];
        state.currentRootOffset[1] -= minY;
        state.targetRootOffset[1] = state.currentRootOffset[1];
        evaluateSkinning();
      }
      syncSlidersToBone();
    } else {
      throw new Error("JSON must contain either 'targets' (IK) or 'rotations' (FK).");
    }
  }

  function downloadJSON(obj, filename) {
    const blob = new Blob([JSON.stringify(obj, null, 2) + "\n"], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  document.getElementById("btnExportFK").addEventListener("click", () => {
    if (!state.model) return;
    const rots = {};
    for (const [k, v] of Object.entries(state.manualRots)) {
      if (Math.hypot(v[0], v[1], v[2]) > 0.05) rots[k] = v.map((n) => Math.round(n * 100) / 100);
    }
    downloadJSON({
      name: "Viewer Exported Pose",
      root_offset: state.currentRootOffset.map((n) => Math.round(n * 10000) / 10000),
      ground_feet: false,
      rotations: rots,
    }, "hooman_fk_pose.json");
  });

  document.getElementById("btnExportIK").addEventListener("click", () => {
    if (!state.model) return;
    if (!state.ikEnabled) captureCurrentPoseToIK();
    const hipsRest = state.model.bones[0].translation;
    const r3 = (arr) => arr.map((n) => Math.round(n * 1000) / 1000);
    const targets = {};
    for (const [k, v] of Object.entries(state.ikTargets)) {
      targets[k] = { pos: r3(v.pos) };
      if (v.pole) targets[k].pole = r3(v.pole);
      if (k.includes("Foot")) {
        targets[k].keep_flat = v.keep_flat !== false && state.ikKeepFlat;
        if (v.yaw_deg) targets[k].yaw_deg = v.yaw_deg;
        if (v.pitch_deg) targets[k].pitch_deg = v.pitch_deg;
      }
      if (v.forearm_twist_deg) targets[k].forearm_twist_deg = v.forearm_twist_deg;
    }
    const spec = {
      name: "Viewer Exported IK Pose",
      hips: { offset: r3(vSub(state.ikHipsPos, hipsRest)), rotation: state.ikHipsRot.slice() },
      auto_spine_reach: state.ikAutoSpineReach,
      auto_clavicle: state.ikAutoClavicle,
      targets,
      ground_feet: state.ikGroundFeet,
    };
    if (state.ikSpineLean) {
      spec.spine_lean = {
        target: r3(state.ikSpineLean.target),
        weight: state.ikSpineLean.weight !== undefined ? state.ikSpineLean.weight : 0.45,
      };
    }
    if (state.ikLookAtEnabled) spec.look_at = r3(state.ikLookAtPos);
    if (Object.keys(state.ikFKOverrides).length) spec.fk_overrides = state.ikFKOverrides;
    downloadJSON(spec, "hooman_ik_spec.json");
  });

  function handleFile(file) {
    if (file.name.toLowerCase().endsWith(".json")) {
      file.text().then((txt) => loadPoseOrIKJSON(JSON.parse(txt)))
        .catch((err) => alert("Failed to load JSON: " + err.message));
    } else {
      file.arrayBuffer().then((buf) => setupModel(parseGLB(buf, file.name)))
        .catch((err) => alert("Failed to load GLB: " + err.message));
    }
  }

  const fileInput = document.getElementById("fileInput");
  document.getElementById("btnLoadFile").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", (e) => { if (e.target.files[0]) handleFile(e.target.files[0]); });

  const dropOverlay = document.getElementById("dropOverlay");
  window.addEventListener("dragover", (e) => { e.preventDefault(); dropOverlay.classList.add("visible"); });
  window.addEventListener("dragleave", (e) => { if (e.relatedTarget === null) dropOverlay.classList.remove("visible"); });
  window.addEventListener("drop", (e) => {
    e.preventDefault(); dropOverlay.classList.remove("visible");
    if (e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
  });

  // =========================================================================
  // 10. BOOTSTRAP: FETCH LIVE GLB OVER HTTP(S) OR USE EMBEDDED BASE64
  // =========================================================================
  async function boot() {
    if (location.protocol === "http:" || location.protocol === "https:") {
      try {
        const res = await fetch("./human_male_6ft.glb", { cache: "no-store" });
        if (res.ok) {
          setupModel(parseGLB(await res.arrayBuffer(), "human_male_6ft.glb"));
          requestAnimationFrame(renderFrame);
          return;
        }
      } catch (_) {}
    }
    setupModel(parseGLB(b64ToArrayBuffer(EMBEDDED_GLB_B64), "human_male_6ft.glb"));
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
