// Draws the step-by-step installation pictures of the README (fig/install/*.png).
// They are illustrations (not screenshots) of what Windows shows, with numbered "click here" marks.
// Run from the repository root:  node tools/make_install_images.js [screenshot of the app's start page]
// Needs Playwright (npm install playwright) with its Chromium.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '..');
const version = /__version__ = "([^"]+)"/.exec(fs.readFileSync(path.join(root, 'vcfscope', '__init__.py'), 'utf8'))[1];
const setup = `VCFScope-${version}-Setup.exe`;
const dataUri = (file, type) => `data:${type};base64,${fs.readFileSync(file).toString('base64')}`;
const icon = dataUri(path.join(root, 'vcfscope', 'assets', 'icon.png'), 'image/png');
const appShot = process.argv[2] && fs.existsSync(process.argv[2]) ? dataUri(process.argv[2], 'image/png') : null;
const out = path.join(root, 'fig', 'install');
fs.mkdirSync(out, { recursive: true });

const CSS = `
* { box-sizing: border-box; }
body { margin: 0; font-family: Inter, "Segoe UI", sans-serif; color: #1e293b; background: transparent; }
.canvas { display: inline-block; padding: 26px; background: #f5f7fa; border-radius: 18px; }
.title { font-size: 21px; font-weight: 700; margin: 0 0 4px; color: #142a45; }
.sub { font-size: 14.5px; color: #475569; margin: 0 0 18px; max-width: 980px; line-height: 1.45; }
.row { display: flex; gap: 26px; align-items: flex-start; }
.arrow { align-self: center; font-size: 40px; color: #94a3b8; }
.panel { position: relative; }
.caption { margin-top: 12px; font-size: 14px; color: #334155; max-width: 420px; line-height: 1.4; }
/* the "click here" marks */
.hit { position: relative; outline: 3px solid #e11d48; outline-offset: 4px; border-radius: 6px;
       box-shadow: 0 0 0 9px rgba(225, 29, 72, .14); }
.badge { position: absolute; z-index: 5; display: flex; align-items: center; gap: 8px; white-space: nowrap;
         background: #e11d48; color: #fff; font-weight: 700; font-size: 14.5px; padding: 6px 12px 6px 6px;
         border-radius: 999px; box-shadow: 0 4px 12px rgba(225, 29, 72, .35); }
.badge b { display: inline-flex; width: 26px; height: 26px; border-radius: 50%; background: #fff; color: #e11d48;
           align-items: center; justify-content: center; font-size: 14px; }
/* a window */
.win { background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; overflow: hidden;
       box-shadow: 0 10px 30px rgba(15, 23, 42, .15); }
.bar { height: 34px; background: #f1f5f9; border-bottom: 1px solid #e2e8f0; display: flex; align-items: center;
       padding: 0 12px; font-size: 13px; color: #475569; gap: 10px; }
.bar .x { margin-left: auto; letter-spacing: 14px; color: #64748b; }
.url { flex: 1; background: #fff; border: 1px solid #e2e8f0; border-radius: 999px; padding: 4px 12px; color: #334155; }
/* SmartScreen */
.ss { width: 430px; height: 330px; background: #0063b1; color: #fff; padding: 26px 28px; position: relative;
      box-shadow: 0 10px 30px rgba(15, 23, 42, .25); font-family: "Segoe UI", Inter, sans-serif; }
.ss h2 { font-weight: 300; font-size: 27px; margin: 0 0 16px; }
.ss p { font-size: 14.5px; margin: 0 0 12px; line-height: 1.4; }
.ss .link { text-decoration: underline; display: inline-block; padding: 1px 3px; }
.ss .btns { position: absolute; right: 22px; bottom: 20px; display: flex; gap: 10px; }
.ss .btn { border: 2px solid #fff; padding: 6px 22px; font-size: 14.5px; }
.ss .kv { font-size: 14.5px; margin: 0 0 6px; }
/* setup wizard */
.wiz { width: 470px; }
.wiz .body { padding: 18px 22px; height: 236px; font-size: 13.5px; position: relative; }
.wiz h3 { margin: 0 0 4px; font-size: 15px; } .wiz .hint { color: #64748b; margin: 0 0 12px; }
.wiz .box { border: 1px solid #cbd5e1; height: 84px; padding: 8px; color: #64748b; font-size: 11.5px; overflow: hidden; }
.wiz .opt { display: flex; align-items: center; gap: 8px; margin: 10px 0; }
.wiz .radio { width: 15px; height: 15px; border: 1.5px solid #64748b; border-radius: 50%; display: inline-flex;
              align-items: center; justify-content: center; }
.wiz .radio.on::after { content: ""; width: 7px; height: 7px; border-radius: 50%; background: #1e293b; }
.wiz .check { width: 15px; height: 15px; border: 1.5px solid #2563eb; background: #2563eb; color: #fff;
              font-size: 11px; display: inline-flex; align-items: center; justify-content: center; }
.wiz .foot { border-top: 1px solid #e2e8f0; background: #f8fafc; padding: 12px 16px; display: flex;
             justify-content: flex-end; gap: 8px; }
.wiz .b { border: 1px solid #94a3b8; background: #fff; padding: 5px 18px; border-radius: 4px; font-size: 13px; }
.wiz .b.main { border-color: #2563eb; }
.wiz .side { display: flex; } .wiz .side img { width: 64px; height: 64px; margin-right: 14px; }
/* desktop and folder */
.desk { width: 430px; height: 300px; border-radius: 10px; position: relative; overflow: hidden;
        background: linear-gradient(135deg, #1e3a8a, #0ea5e9); box-shadow: 0 10px 30px rgba(15,23,42,.2); }
.desk .item { position: absolute; width: 92px; text-align: center; color: #fff; font-size: 13px;
              text-shadow: 0 1px 2px rgba(0,0,0,.6); }
.desk .item img { width: 56px; height: 56px; display: block; margin: 0 auto 6px; }
.desk .bin { position: absolute; left: 24px; top: 22px; width: 92px; text-align: center; color: #fff; font-size: 13px; }
.desk .bin div { width: 48px; height: 52px; margin: 0 auto 6px; border-radius: 6px; background: rgba(255,255,255,.35); }
.desk .taskbar { position: absolute; left: 0; right: 0; bottom: 0; height: 40px; background: rgba(15,23,42,.75); }
.files { width: 430px; } .files .list { padding: 8px 0; font-size: 13.5px; }
.files .f { display: flex; align-items: center; gap: 10px; padding: 7px 16px; }
.files .f .ic { width: 22px; height: 22px; border-radius: 4px; flex: none; }
.files .f .ic.folder { background: #fbbf24; } .files .f .ic.doc { background: #e2e8f0; border: 1px solid #cbd5e1; }
.files .f img { width: 22px; height: 22px; }
.files .f .t { color: #64748b; margin-left: auto; font-size: 12.5px; }
.browser { width: 560px; } .browser img { width: 100%; display: block; }
.tab { background: #fff; border: 1px solid #e2e8f0; border-bottom: none; border-radius: 8px 8px 0 0;
       padding: 6px 12px; font-size: 12.5px; display: flex; align-items: center; gap: 8px; margin-top: 6px; }
.tab img { width: 14px; height: 14px; }
.tab .close { margin-left: 12px; font-size: 14px; color: #334155; padding: 0 4px; }
.note { margin-top: 16px; font-size: 13.5px; color: #475569; background: #fff; border: 1px solid #e2e8f0;
        border-radius: 10px; padding: 10px 14px; max-width: 1000px; line-height: 1.45; }
`;

const badge = (n, text, style) => `<div class="badge" style="${style}"><b>${n}</b>${text}</div>`;

const pages = {
  'install-1-download.png': `
<div class="canvas">
  <p class="title">Step 1 · Download the setup program</p>
  <p class="sub">Open the latest release page of VCFScope and click <b>${setup}</b> under “Assets”. Your browser
  saves it in the Downloads folder.</p>
  <div class="win" style="width: 760px">
    <div class="bar"><span>‹ ›</span><span class="url">github.com/alrafaykhan/VCFScope/releases/latest</span></div>
    <div style="padding: 20px 26px 26px">
      <div style="font-size: 24px; font-weight: 700; margin-bottom: 4px">VCFScope ${version}</div>
      <div style="font-size: 13.5px; color: #475569; margin-bottom: 20px">Windows: download ${setup} and run it.
        Nothing else needs to be installed.</div>
      <div style="font-weight: 600; font-size: 15px; margin-bottom: 8px">▾ Assets <span style="color:#64748b;
        font-weight: 400">3</span></div>
      <div style="border: 1px solid #e2e8f0; border-radius: 8px; font-size: 14px">
        <div style="padding: 10px 14px; display: flex; border-bottom: 1px solid #e2e8f0">
          <span class="hit" style="color: #2563eb; font-weight: 600; padding: 1px 4px">📦 ${setup}</span>
          <span style="margin-left: auto; color: #64748b">2 MB</span></div>
        <div style="padding: 10px 14px; border-bottom: 1px solid #e2e8f0; color: #2563eb">📄 Source code (zip)</div>
        <div style="padding: 10px 14px; color: #2563eb">📄 Source code (tar.gz)</div>
      </div>
    </div>
  </div>
  ${badge(1, 'Click to download', 'left: 470px; top: 302px')}
</div>`,

  'install-2-windows-protected.png': `
<div class="canvas">
  <p class="title">Step 2 · Open it, and let Windows run it</p>
  <p class="sub">Double-click the downloaded file. Because the setup program is not code-signed yet, Windows shows a
  blue window, <b>“Windows protected your PC”</b>, once. This is expected.</p>
  <div class="row">
    <div class="panel">
      <div class="ss">
        <h2>Windows protected your PC</h2>
        <p>Microsoft Defender SmartScreen prevented an unrecognized app from starting. Running this app might put your
        PC at risk.</p>
        <span class="link hit">More info</span>
        <div class="btns"><span class="btn">Don't run</span></div>
      </div>
      ${badge(2, 'Click “More info”', 'left: 120px; top: 150px')}
      <div class="caption">The first window: do not press “Don't run”; click the small <b>More info</b> link.</div>
    </div>
    <div class="arrow">→</div>
    <div class="panel">
      <div class="ss">
        <h2>Windows protected your PC</h2>
        <p>Microsoft Defender SmartScreen prevented an unrecognized app from starting. Running this app might put your
        PC at risk.</p>
        <p class="kv">App: &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;${setup}</p>
        <p class="kv">Publisher: &nbsp;Unknown publisher</p>
        <div class="btns"><span class="btn hit">Run anyway</span><span class="btn">Don't run</span></div>
      </div>
      ${badge(3, 'Click “Run anyway”', 'left: 120px; top: 238px')}
      <div class="caption">The window grows: check that the app is <b>${setup}</b>, then click <b>Run anyway</b>.</div>
    </div>
  </div>
</div>`,

  'install-3-setup.png': `
<div class="canvas">
  <p class="title">Step 3 · Install</p>
  <p class="sub">The VCFScope setup opens. Click through its pages as marked. After <b>Install</b> it downloads
  VCFScope (about 150 MB) with a progress bar, checks it and unpacks it by itself. It installs for your own user
  account (no administrator rights needed) and creates a VCFScope icon on the desktop.</p>
  <div class="row" style="margin-bottom: 30px">
    <div class="panel">
      <div class="win wiz" style="width: 420px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
        <div class="body"><h3>License Agreement</h3><p class="hint">Please read the following important information
          before continuing.</p>
          <div class="box">Apache License, Version 2.0 …</div>
          <div class="opt"><span class="radio on hit"></span> I accept the agreement</div>
          <div class="opt"><span class="radio"></span> I do not accept the agreement</div></div>
        <div class="foot"><span class="b main hit">Next</span><span class="b">Cancel</span></div></div>
      ${badge(4, 'Accept, then Next', 'left: 196px; top: 182px')}
    </div>
    <div class="arrow">→</div>
    <div class="panel">
      <div class="win wiz" style="width: 420px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
        <div class="body"><h3>Select Additional Tasks</h3><p class="hint">Which additional tasks should be
          performed?</p>
          <div class="opt"><span class="check hit">✓</span> Create a desktop shortcut</div></div>
        <div class="foot"><span class="b">Back</span><span class="b main hit">Next</span><span class="b">Cancel</span></div></div>
      ${badge(5, 'Keep the tick, then Next', 'left: 150px; top: 118px')}
    </div>
    <div class="arrow">→</div>
    <div class="panel">
      <div class="win wiz" style="width: 420px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
        <div class="body"><h3>Ready to Install</h3><p class="hint">Setup is now ready to begin installing VCFScope
          on your computer.</p>
          <div class="box" style="height: 70px">Additional tasks:<br>&nbsp;&nbsp;&nbsp;Create a desktop shortcut</div></div>
        <div class="foot"><span class="b">Back</span><span class="b main hit">Install</span><span class="b">Cancel</span></div></div>
      ${badge(6, 'Install', 'left: 250px; top: 236px')}
    </div>
  </div>
  <div class="row">
    <div class="panel">
      <div class="win wiz" style="width: 420px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
        <div class="body"><h3>Downloading VCFScope</h3><p class="hint">VCFScope is downloaded from GitHub (about
          150 MB). This can take a few minutes.</p>
          <div style="margin-top: 18px; font-size: 12.5px">Downloading VCFScope-${version}-portable.zip</div>
          <div style="margin-top: 8px; height: 16px; border: 1px solid #94a3b8; border-radius: 3px; overflow: hidden">
            <div style="width: 62%; height: 100%; background: #22c55e"></div></div>
          <div style="margin-top: 6px; font-size: 12px; color: #64748b">95.5 MB of 154 MB</div></div>
        <div class="foot"><span class="b">Cancel</span></div></div>
      ${badge('…', 'Wait: it downloads and unpacks by itself', 'left: 60px; top: 236px')}
    </div>
    <div class="arrow">→</div>
    <div class="panel">
      <div class="win wiz" style="width: 420px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
        <div class="body"><div class="side"><img src="${icon}"><div><h3>Completing the VCFScope Setup Wizard</h3>
          <p class="hint">Setup has finished installing VCFScope on your computer.</p></div></div>
          <div class="opt" style="margin-top: 18px"><span class="check">✓</span> Start VCFScope now</div></div>
        <div class="foot"><span class="b main hit">Finish</span></div></div>
      ${badge(7, 'Finish: VCFScope starts', 'left: 180px; top: 236px')}
    </div>
  </div>
</div>`,

  'install-4-start-and-stop.png': `
<div class="canvas">
  <p class="title">Step 4 · Start VCFScope, and stop it</p>
  <p class="sub">From now on, start VCFScope from the <b>VCFScope icon on the desktop</b> (or the Start menu). It opens
  in your web browser; no other window appears. In a portable copy, double-click <b>VCFScope.exe</b>, the file with
  the VCFScope icon.</p>
  <div class="row">
    <div style="display: flex; flex-direction: column; gap: 22px">
      <div class="panel">
        <div class="desk">
          <div class="bin"><div></div>Recycle Bin</div>
          <div class="item" style="left: 24px; top: 120px"><img class="hit" src="${icon}">VCFScope</div>
          <div class="taskbar"></div>
        </div>
        ${badge(8, 'Double-click the VCFScope icon', 'left: 130px; top: 140px')}
      </div>
      <div class="panel">
        <div class="win files"><div class="bar">📁 VCFScope (portable copy)</div>
          <div class="list">
            <div class="f"><span class="ic folder"></span>python<span class="t">Folder</span></div>
            <div class="f"><span class="ic folder"></span>troubleshooting<span class="t">Folder</span></div>
            <div class="f"><img class="hit" src="${icon}"><b>VCFScope.exe</b></div>
            <div class="f"><span class="ic doc"></span>LICENSE · NOTICE · README.md · Terms_of_use.txt</div>
          </div></div>
        ${badge('or', 'Double-click VCFScope.exe', 'left: 190px; top: 112px')}
      </div>
    </div>
    <div class="arrow">→</div>
    <div class="panel">
      <div class="tab" style="width: 230px"><img src="${icon}">VCFScope<span class="close hit">✕</span></div>
      <div class="win browser">
        <div class="bar"><span>‹ ›</span><span class="url">localhost:8502</span></div>
        <div style="position: relative">
          ${appShot ? `<img src="${appShot}">` : '<div style="height: 360px"></div>'}
          <!-- the app's "Close VCFScope" button: x 955-1120, y 26-66 of a 1200-wide screenshot, shown 560 wide -->
          <div class="hit" style="position: absolute; left: 444px; top: 11px; width: 80px; height: 21px"></div>
          ${badge('or', 'Click “Close VCFScope”', 'left: 196px; top: 3px')}
        </div>
      </div>
      ${badge(9, 'To stop: close the tab', 'left: 150px; top: -10px')}
      <div class="caption" style="max-width: 560px">VCFScope stops by itself a few seconds after its tab is closed (a
      page reload does not stop it), or at once with the <b>Close VCFScope</b> button at the top of the page.</div>
    </div>
  </div>
</div>`,

};

// ----------------------------------------------------------------------------- release page pictures
// Drawn as SangerScope's release pictures are: a 1400 x 896 picture of a Windows desktop with the real-size window,
// red highlights, arrows and a red callout with the step. Designed at 700 x 448 and saved at twice the resolution.
let sourceSans = '';
try {
  const dir = require('child_process').execSync(
    'python3 -c "import streamlit, os; print(os.path.dirname(streamlit.__file__))"').toString().trim();
  const media = path.join(dir, 'static', 'static', 'media');
  const file = fs.readdirSync(media).find(f => f.startsWith('SourceSansVF-Upright'));
  if (file) sourceSans = `@font-face { font-family: "Source Sans"; src: url(data:font/woff2;base64,${
    fs.readFileSync(path.join(media, file)).toString('base64')}) format("woff2"); font-weight: 200 900; }`;
} catch (e) { /* Inter is used instead */ }

const RCSS = sourceSans + `
* { box-sizing: border-box; margin: 0; }
body { width: 700px; height: 448px; overflow: hidden; font-family: "Segoe UI", "Source Sans", Inter, sans-serif; }
.desk { position: absolute; inset: 0; background: radial-gradient(120% 120% at 70% 20%, #2f6fd6 0%, #1a46a8 35%,
        #0c2463 70%, #071436 100%); }
.note { position: absolute; left: 11px; top: 9px; font-size: 10px; color: #c9d6f2; }
.ss { position: absolute; left: 133px; top: 49px; width: 434px; height: 329px; background: #0f62c9; color: #fff;
      padding: 22px 24px; box-shadow: 0 10px 40px rgba(0,0,0,.45); }
.ss .x { position: absolute; right: 12px; top: 6px; font-size: 15px; }
.ss h2 { font-weight: 300; font-size: 25px; margin-bottom: 14px; }
.ss p { font-size: 12.5px; line-height: 1.33; }
.ss .link { text-decoration: underline; font-size: 12.5px; }
.ss .kv { margin-top: 20px; font-size: 12.5px; line-height: 1.75; }
.ss .btn { position: absolute; top: 280px; width: 105px; height: 27px; background: #fff; color: #111;
           font-size: 12.5px; display: flex; align-items: center; justify-content: center; }
.ring { position: absolute; border: 3px solid #ef4444; border-radius: 9px; }
.call { position: absolute; background: #ef4444; color: #fff; border-radius: 6px; padding: 8px 14px;
        font-family: "Source Sans", Inter, sans-serif; box-shadow: 0 4px 14px rgba(0,0,0,.25); }
.call b { display: block; font-size: 17.5px; font-weight: 700; line-height: 1.2; }
.call span { display: block; font-size: 11.5px; font-weight: 600; margin-top: 3px; }
svg.arrow { position: absolute; inset: 0; width: 700px; height: 448px; pointer-events: none; }
.icon { position: absolute; left: 375px; top: 266px; width: 52px; }
.tile { position: absolute; left: 50px; top: 85px; width: 104px; height: 106px; border: 1px solid rgba(255,255,255,.55);
        border-radius: 4px; background: rgba(255,255,255,.12); color: #fff; text-align: center; font-size: 12.5px; }
.tile img { width: 58px; margin: 12px auto 6px; display: block; border-radius: 10px; }
.browser { position: absolute; left: 293px; top: 48px; width: 393px; background: #fff; border-radius: 7px;
           overflow: hidden; box-shadow: 0 10px 36px rgba(0,0,0,.45); }
.browser .bar { height: 21px; background: #eef1f5; display: flex; align-items: center; gap: 4px; padding: 0 7px; }
.browser .dot { width: 6px; height: 6px; border-radius: 50%; background: #c3c9d3; }
.browser .url { margin-left: 8px; flex: 1; height: 13px; background: #fff; border-radius: 7px; font-size: 7.5px;
                color: #333; padding: 1px 8px; }
.browser img { width: 100%; display: block; }
.text { position: absolute; color: #fff; font-size: 11.5px; line-height: 1.4; }
`;

function arrow(x1, y1, x2, y2) {
  return `<svg class="arrow"><defs><marker id="h" markerWidth="8" markerHeight="8" refX="5" refY="4" orient="auto">
    <path d="M0,0 L8,4 L0,8 z" fill="#ef4444"/></marker></defs>
    <line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="#ef4444" stroke-width="3" marker-end="url(#h)"/></svg>`;
}

const releasePages = {
  'release-step1.png': `<div class="desk"></div>
  <div class="note">Illustration of the Windows warning shown for new programs that are not yet code-signed</div>
  <div class="ss"><span class="x">✕</span><h2>Windows protected your PC</h2>
    <p>Microsoft Defender SmartScreen prevented an unrecognized app<br>from starting. Running this app might put your PC at risk.</p>
    <span class="link">More info</span>
    <div class="btn" style="left: 305px">Don't run</div></div>
  <div class="ring" style="left: 149px; top: 147px; width: 86px; height: 28px"></div>
  ${arrow(302, 230, 244, 180)}
  <div class="call" style="left: 280px; top: 231px; width: 416px"><b>Step 1: click "More info"</b>
    <span>The warning appears because VCFScope is new, not because it is harmful.</span></div>`,

  'release-step2.png': `<div class="desk"></div>
  <div class="note">Illustration of the Windows warning shown for new programs that are not yet code-signed</div>
  <div class="ss"><span class="x">✕</span><h2>Windows protected your PC</h2>
    <p>Microsoft Defender SmartScreen prevented an unrecognized app<br>from starting. Running this app might put your PC at risk.</p>
    <div class="kv">App:&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;${setup}<br>Publisher:&nbsp;&nbsp;&nbsp;Unknown publisher</div>
    <div class="btn" style="left: 188px">Run anyway</div><div class="btn" style="left: 305px">Don't run</div></div>
  <div class="ring" style="left: 1021px; top: 326px; width: 114px; height: 35px; left: 316px"></div>
  ${arrow(373, 390, 373, 368)}
  <div class="call" style="left: 210px; top: 389px; padding: 9px 14px"><b>Step 2: click "Run anyway" &nbsp;→ the setup opens</b></div>`,

  'release-step4.png': `<div class="desk"></div>
  <div class="tile"><img src="${icon}">VCFScope</div>
  <div class="ring" style="left: 40px; top: 75px; width: 124px; height: 126px"></div>
  ${arrow(180, 140, 272, 140)}
  <div class="browser"><div class="bar"><span class="dot"></span><span class="dot"></span><span class="dot"></span>
    <span class="url">localhost:8502</span></div>${appShot ? `<img src="${appShot}">` : ''}</div>
  <div class="call" style="left: 42px; top: 330px; width: 236px"><b>Step 3: double-click the VCFScope icon</b>
    <span>It opens in your web browser.</span></div>
  <div class="text" style="left: 300px; top: 336px; width: 380px">After installation the icon is on your desktop and in
    the Start menu. When you are done, just close the browser tab: VCFScope stops by itself.</div>`,
};

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 2, viewport: { width: 1300, height: 900 } });
  for (const [name, html] of Object.entries(pages)) {
    await page.setContent(`<html><head><style>${CSS}</style></head><body>${html}</body></html>`);
    await page.waitForTimeout(200);
    await page.locator('.canvas').screenshot({ path: path.join(out, name), omitBackground: true });
    console.log('written', path.join('fig', 'install', name));
  }
  const small = await browser.newPage({ deviceScaleFactor: 2, viewport: { width: 700, height: 448 } });
  for (const [name, html] of Object.entries(releasePages)) {
    await small.setContent(`<html><head><style>${RCSS}</style></head><body>${html}</body></html>`);
    await small.waitForTimeout(300);
    await small.screenshot({ path: path.join(out, name) });
    console.log('written', path.join('fig', 'install', name));
  }
  await browser.close();
})();
