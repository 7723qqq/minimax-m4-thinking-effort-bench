#!/usr/bin/env node
/**
 * Zero-dependency CDP probe for design-task artifacts.
 *
 * Starts a static file server, launches headless Chrome with WebGL (SwiftShader),
 * loads a page, and records:
 *   - console errors / uncaught exceptions
 *   - every network request (to detect forbidden external resources)
 *   - requestAnimationFrame activity (to prove an animation loop exists)
 *   - canvas / DOM facts (to detect UI elements)
 *   - screenshots at given times
 *   - optional interactions: orbit drag, wheel zoom, date-input change, hover
 *
 * Usage:
 *   node cdp_probe.mjs --root <dir> --page <urlPath> --out <dir> \
 *        [--shots 1500,5000,9000] [--width 1280] [--height 720] \
 *        [--drag] [--wheel] [--setdates] [--hover] [--timeout 120]
 */
import { spawn } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';
import { setTimeout as sleep } from 'node:timers/promises';

const argv = process.argv.slice(2);
function arg(name, fallback = null) {
  const i = argv.indexOf(`--${name}`);
  if (i === -1) return fallback;
  const next = argv[i + 1];
  return next === undefined || next.startsWith('--') ? true : next;
}

const ROOT = path.resolve(arg('root', '.'));
const PAGE = arg('page', 'index.html');
const OUT = path.resolve(arg('out', 'probe_out'));
const WIDTH = Number(arg('width', 1280));
const HEIGHT = Number(arg('height', 720));
const SHOTS = String(arg('shots', '1500,5000,9000'))
  .split(',')
  .map((s) => Number(s.trim()))
  .filter((n) => Number.isFinite(n));
const TIMEOUT_S = Number(arg('timeout', 120));
const DO_DRAG = arg('drag', false) !== false;
const DO_WHEEL = arg('wheel', false) !== false;
const DO_SETDATES = arg('setdates', false) !== false;
const DO_HOVER = arg('hover', false) !== false;
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.wasm': 'application/wasm',
  '.txt': 'text/plain; charset=utf-8',
};

fs.mkdirSync(OUT, { recursive: true });

const report = {
  startedAt: new Date().toISOString(),
  root: ROOT,
  page: PAGE,
  viewport: { width: WIDTH, height: HEIGHT },
  chrome: CHROME,
  consoleErrors: [],
  consoleWarnings: [],
  exceptions: [],
  requests: [],
  externalRequests: [],
  shots: [],
  interactions: {},
  probes: {},
  finished: false,
  error: null,
};

function finish(code) {
  report.finished = code === 0;
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 2));
  process.exit(code);
}

// ---------------------------------------------------------------- static server
const server = http.createServer((req, res) => {
  try {
    const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
    if (urlPath === '/favicon.ico') {
      // avoid a 404 console error that has nothing to do with the artifact
      res.writeHead(204).end();
      return;
    }
    const rel = urlPath === '/' ? PAGE : urlPath.replace(/^\/+/, '');
    const filePath = path.resolve(ROOT, rel);
    if (!filePath.startsWith(ROOT)) {
      res.writeHead(403).end('forbidden');
      return;
    }
    if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      res.writeHead(404).end('not found');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Cache-Control': 'no-store',
    });
    fs.createReadStream(filePath).pipe(res);
  } catch (e) {
    res.writeHead(500).end(String(e));
  }
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const httpPort = server.address().port;
const pageUrl = `http://127.0.0.1:${httpPort}/${PAGE.replace(/^\/+/, '')}`;
report.pageUrl = pageUrl;

// ---------------------------------------------------------------- free port + chrome
function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.on('error', reject);
    s.listen(0, '127.0.0.1', () => {
      const p = s.address().port;
      s.close(() => resolve(p));
    });
  });
}

const debugPort = await freePort();
const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cdp-profile-'));
const chromeArgs = [
  '--headless=new',
  `--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${profileDir}`,
  `--window-size=${WIDTH},${HEIGHT}`,
  '--hide-scrollbars',
  '--no-first-run',
  '--no-default-browser-check',
  '--disable-extensions',
  '--use-angle=swiftshader',
  '--enable-unsafe-swiftshader',
  '--ignore-gpu-blocklist',
  '--enable-webgl',
  '--disable-background-timer-throttling',
  '--disable-renderer-backgrounding',
  '--disable-backgrounding-occluded-windows',
  '--mute-audio',
  'about:blank',
];
const chrome = spawn(CHROME, chromeArgs, { stdio: 'ignore' });

async function cleanup() {
  try {
    chrome.kill();
  } catch {}
  try {
    server.close();
  } catch {}
  try {
    fs.rmSync(profileDir, { recursive: true, force: true });
  } catch {}
}

process.on('uncaughtException', async (e) => {
  report.error = `uncaught: ${e && e.stack ? e.stack : e}`;
  await cleanup();
  finish(1);
});

const globalTimeout = setTimeout(async () => {
  report.error = `global timeout after ${TIMEOUT_S}s`;
  await cleanup();
  finish(1);
}, TIMEOUT_S * 1000);

// ---------------------------------------------------------------- CDP client
async function getPageTarget() {
  for (let i = 0; i < 80; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
      const list = await res.json();
      const page = list.find((t) => t.type === 'page');
      if (page && page.webSocketDebuggerUrl) return page;
    } catch {}
    await sleep(250);
  }
  throw new Error('chrome did not expose a page target');
}

const target = await getPageTarget();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  ws.addEventListener('open', resolve, { once: true });
  ws.addEventListener('error', reject, { once: true });
});

let nextId = 1;
const pending = new Map();
const listeners = new Map();
ws.addEventListener('message', (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(`${msg.error.message} (${JSON.stringify(msg.error.data || {})})`));
    else resolve(msg.result);
    return;
  }
  if (msg.method) {
    const ls = listeners.get(msg.method) || [];
    for (const fn of ls) fn(msg.params);
  }
});

function send(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
function on(method, fn) {
  if (!listeners.has(method)) listeners.set(method, []);
  listeners.get(method).push(fn);
}

on('Runtime.consoleAPICalled', (p) => {
  const text = (p.args || []).map((a) => a.value ?? a.description ?? '').join(' ');
  if (p.type === 'error') report.consoleErrors.push(text.slice(0, 500));
  else if (p.type === 'warning') report.consoleWarnings.push(text.slice(0, 300));
});
on('Runtime.exceptionThrown', (p) => {
  const d = p.exceptionDetails || {};
  const desc = (d.exception && (d.exception.description || d.exception.value)) || d.text || '';
  report.exceptions.push(String(desc).slice(0, 800));
});
on('Log.entryAdded', (p) => {
  const e = p.entry || {};
  if (e.level === 'error') report.consoleErrors.push(`[log] ${String(e.text || '').slice(0, 400)}`);
});
on('Network.requestWillBeSent', (p) => {
  const url = p.request?.url || '';
  report.requests.push(url);
  if (!url.startsWith(`http://127.0.0.1:${httpPort}`) && !url.startsWith('data:') && !url.startsWith('blob:')) {
    report.externalRequests.push(url);
  }
});

await send('Page.enable');
await send('Runtime.enable');
await send('Log.enable');
await send('Network.enable');
await send('Emulation.setDeviceMetricsOverride', {
  width: WIDTH,
  height: HEIGHT,
  deviceScaleFactor: 1,
  mobile: false,
});

await send('Page.addScriptToEvaluateOnNewDocument', {
  source: `(() => {
    window.__probe = { rafCount: 0, rafTimes: [], errors: [] };
    const orig = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = (cb) => {
      window.__probe.rafCount++;
      window.__probe.rafTimes.push(performance.now());
      return orig(cb);
    };
    window.addEventListener('error', (e) => window.__probe.errors.push(String(e.message || e)));
    window.addEventListener('unhandledrejection', (e) => window.__probe.errors.push('unhandled: ' + String(e.reason)));
  })();`,
});

const loaded = new Promise((resolve) => on('Page.loadEventFired', resolve));
await send('Page.navigate', { url: pageUrl });
await Promise.race([loaded, sleep(30000)]);

async function shot(name) {
  const { data } = await send('Page.captureScreenshot', { format: 'png' });
  const file = path.join(OUT, `${name}.png`);
  fs.writeFileSync(file, Buffer.from(data, 'base64'));
  return file;
}

async function evaluate(expression) {
  const res = await send('Runtime.evaluate', {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (res.exceptionDetails) {
    return { __error: String(res.exceptionDetails.text || 'eval error') };
  }
  return res.result.value;
}

const PROBE_JS = `(() => {
  const canvases = [...document.querySelectorAll('canvas')].map(c => ({
    w: c.width, h: c.height, cssW: c.clientWidth, cssH: c.clientHeight
  }));
  let webgl = false;
  for (const c of document.querySelectorAll('canvas')) {
    try {
      if (c.getContext('webgl2') || c.getContext('webgl')) { webgl = true; break; }
    } catch (e) {}
  }
  const uiNodes = [...document.body.querySelectorAll('*')].filter(el => {
    const tag = el.tagName.toLowerCase();
    if (['script','style','canvas','svg','path','g','defs','use','symbol','circle','rect','line','polyline','polygon','text','tspan','head','meta','link','title'].includes(tag)) return false;
    const txt = (el.textContent || '').trim();
    if (!txt) return false;
    const style = getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden' && Number(style.opacity) > 0;
  }).slice(0, 20).map(el => ({
    tag: el.tagName.toLowerCase(),
    cls: (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className) || '',
    text: (el.textContent || '').trim().slice(0, 60)
  }));
  const bodyChildren = [...document.body.children].map(el => el.tagName.toLowerCase());
  const dateInputs = [...document.querySelectorAll('input[type=date]')].map(i => i.value);
  const svgs = [...document.querySelectorAll('svg')].map(s => {
    const r = s.getBoundingClientRect();
    return {
      w: s.clientWidth, h: s.clientHeight, x: Math.round(r.left), y: Math.round(r.top),
      viewBox: s.getAttribute('viewBox'),
      symbols: s.querySelectorAll('symbol').length,
      uses: s.querySelectorAll('use').length,
      texts: s.querySelectorAll('text').length
    };
  });
  return {
    title: document.title,
    readyState: document.readyState,
    canvasCount: canvases.length,
    canvases,
    webgl,
    uiNodeCount: uiNodes.length,
    uiNodes,
    bodyChildren,
    dateInputs,
    svgs,
    rafCount: window.__probe ? window.__probe.rafCount : null,
    pageErrors: window.__probe ? window.__probe.errors : [],
    scriptTags: document.querySelectorAll('script').length,
    externalScripts: [...document.querySelectorAll('script[src]')].map(s => s.getAttribute('src')),
  };
})()`;

// ---------------------------------------------------------------- screenshots
const t0 = Date.now();
for (const ms of SHOTS) {
  const wait = ms - (Date.now() - t0);
  if (wait > 0) await sleep(wait);
  const file = await shot(`shot_${String(ms).padStart(5, '0')}ms`);
  report.shots.push({ t: ms, file: path.basename(file) });
}
report.probes = await evaluate(PROBE_JS);

// ---------------------------------------------------------------- interactions
async function mouse(type, x, y, extra = {}) {
  await send('Input.dispatchMouseEvent', {
    type,
    x,
    y,
    button: 'left',
    buttons: type === 'mouseReleased' ? 0 : 1,
    clickCount: 1,
    ...extra,
  });
}

if (DO_DRAG) {
  const before = await shot('drag_before');
  const cx = WIDTH / 2;
  const cy = HEIGHT / 2;
  await mouse('mousePressed', cx, cy);
  for (let i = 1; i <= 12; i++) {
    await mouse('mouseMoved', cx + i * 18, cy + i * 3);
    await sleep(30);
  }
  await mouse('mouseReleased', cx + 216, cy + 36);
  await sleep(800);
  const after = await shot('drag_after');
  report.interactions.drag = { before: path.basename(before), after: path.basename(after) };
}

if (DO_WHEEL) {
  const before = await shot('wheel_before');
  await send('Input.dispatchMouseEvent', {
    type: 'mouseWheel',
    x: WIDTH / 2,
    y: HEIGHT / 2,
    deltaX: 0,
    deltaY: -480,
  });
  await sleep(900);
  const after = await shot('wheel_after');
  report.interactions.wheel = { before: path.basename(before), after: path.basename(after) };
}

if (DO_SETDATES) {
  const before = await shot('dates_before');
  const res = await evaluate(`(() => {
    const inputs = [...document.querySelectorAll('input[type=date]')];
    if (inputs.length < 2) return { ok: false, count: inputs.length };
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(inputs[0], '2026-10-05');
    inputs[0].dispatchEvent(new Event('input', { bubbles: true }));
    inputs[0].dispatchEvent(new Event('change', { bubbles: true }));
    setter.call(inputs[inputs.length - 1], '2026-10-15');
    inputs[inputs.length - 1].dispatchEvent(new Event('input', { bubbles: true }));
    inputs[inputs.length - 1].dispatchEvent(new Event('change', { bubbles: true }));
    return { ok: true, count: inputs.length };
  })()`);
  await sleep(1200);
  const after = await shot('dates_after');
  report.interactions.setdates = { result: res, before: path.basename(before), after: path.basename(after) };
}

if (DO_HOVER) {
  const before = await shot('hover_before');
  // hover real data elements rather than a fixed grid: tooltips usually only
  // appear on chart marks, so a blind grid misses them
  const targets = await evaluate(`(() => {
    const sels = ['svg circle','svg rect','svg path','svg polygon','svg polyline','svg line',
                  '[data-tip]','[title]','.point','.bar','.dot','.slice','.cell'];
    const seen = new Set();
    const out = [];
    for (const sel of sels) {
      for (const el of document.querySelectorAll(sel)) {
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2 || r.width > 500 || r.height > 500) continue;
        const x = Math.round(r.left + r.width / 2);
        const y = Math.round(r.top + r.height / 2);
        const key = x + ',' + y;
        if (seen.has(key)) continue;
        seen.add(key);
        out.push([x, y]);
      }
    }
    return out.slice(0, 60);
  })()`);
  let points = Array.isArray(targets) ? targets : [];
  if (points.length === 0) {
    for (const fx of [0.2, 0.35, 0.5, 0.65, 0.8]) {
      for (const fy of [0.3, 0.5, 0.7]) {
        points.push([Math.round(WIDTH * fx), Math.round(HEIGHT * fy)]);
      }
    }
  }
  let tooltipDetected = false;
  let tooltipText = '';
  let detectedAt = null;
  for (const [x, y] of points) {
    if (x < 0 || y < 0 || x >= WIDTH || y >= HEIGHT) continue;
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, buttons: 0 });
    await sleep(120);
    if (tooltipDetected) continue;
    const vis = await evaluate(`(() => {
      const cands = [...document.querySelectorAll('[role=tooltip], #tip, #tooltip, .tooltip, .tip, [class*="tooltip"], [class*="tip"]')];
      for (const el of cands) {
        const st = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        const txt = (el.textContent || '').trim();
        if (st.display !== 'none' && st.visibility !== 'hidden' && Number(st.opacity) > 0.05 && r.width > 0 && txt) {
          return txt.slice(0, 80);
        }
      }
      return '';
    })()`);
    if (typeof vis === 'string' && vis) {
      tooltipDetected = true;
      tooltipText = vis;
      detectedAt = [x, y];
      await shot('hover_tooltip');
    }
  }
  const after = await shot('hover_after');
  report.interactions.hover = {
    before: path.basename(before),
    after: path.basename(after),
    points: points.length,
    tooltipDetected,
    tooltipText,
    detectedAt,
  };
}

report.probesAfter = await evaluate(PROBE_JS);
report.rafTimes = await evaluate('window.__probe ? window.__probe.rafTimes.slice(-5) : []');
report.finishedAt = new Date().toISOString();

clearTimeout(globalTimeout);
await cleanup();
finish(0);
