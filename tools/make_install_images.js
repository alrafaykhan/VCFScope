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

  // the four pictures of the release page (one per step, as on SangerScope's release page)
  'release-step1.png': `
<div class="canvas">
  <p class="title">Step 1 · Click “More info”</p>
  <div class="panel">
    <div class="ss">
      <h2>Windows protected your PC</h2>
      <p>Microsoft Defender SmartScreen prevented an unrecognized app from starting. Running this app might put your
      PC at risk.</p>
      <span class="link hit">More info</span>
      <div class="btns"><span class="btn">Don't run</span></div>
    </div>
    ${badge(1, 'Click “More info”', 'left: 120px; top: 150px')}
  </div>
</div>`,

  'release-step2.png': `
<div class="canvas">
  <p class="title">Step 2 · Click “Run anyway”</p>
  <div class="panel">
    <div class="ss">
      <h2>Windows protected your PC</h2>
      <p>Microsoft Defender SmartScreen prevented an unrecognized app from starting. Running this app might put your
      PC at risk.</p>
      <p class="kv">App: &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;${setup}</p>
      <p class="kv">Publisher: &nbsp;Unknown publisher</p>
      <div class="btns"><span class="btn hit">Run anyway</span><span class="btn">Don't run</span></div>
    </div>
    ${badge(2, 'Click “Run anyway”', 'left: 120px; top: 238px')}
  </div>
</div>`,

  'release-step3.png': `
<div class="canvas">
  <p class="title">Step 3 · The setup downloads VCFScope</p>
  <div class="panel">
    <div class="win wiz" style="width: 470px"><div class="bar">Setup - VCFScope<span class="x">— ✕</span></div>
      <div class="body"><h3>Downloading VCFScope</h3><p class="hint">VCFScope is downloaded from GitHub (about
        150 MB). This can take a few minutes.</p>
        <div style="margin-top: 18px; font-size: 12.5px">Downloading VCFScope-${version}-portable.zip</div>
        <div style="margin-top: 8px; height: 16px; border: 1px solid #94a3b8; border-radius: 3px; overflow: hidden">
          <div style="width: 62%; height: 100%; background: #22c55e"></div></div>
        <div style="margin-top: 6px; font-size: 12px; color: #64748b">95.5 MB of 154 MB</div></div>
      <div class="foot"><span class="b">Cancel</span></div></div>
    ${badge(3, 'Wait, then click Finish', 'left: 110px; top: 236px')}
  </div>
</div>`,

  'release-step4.png': `
<div class="canvas">
  <p class="title">Step 4 · Double-click the VCFScope icon</p>
  <div class="panel">
    <div class="desk">
      <div class="bin"><div></div>Recycle Bin</div>
      <div class="item" style="left: 24px; top: 120px"><img class="hit" src="${icon}">VCFScope</div>
      <div class="taskbar"></div>
    </div>
    ${badge(4, 'Double-click', 'left: 130px; top: 140px')}
  </div>
</div>`,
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
  await browser.close();
})();
