// Render an aligned Teryx scan with the virtual model's wireframe on top, to
// check and tune build_teryx.py against the real thing.
//
//   node tools/scan/render.mjs /path/to/teryx_scan.glb out_dir [model.glb]
//
// Writes side/front/rear/top orthographic views with a 10 cm grid (yellow
// every 50 cm, red line = ground) plus a cab view. Uses the pre-installed
// Playwright. The scan comes from tools/scan/align.py.
import { createRequire } from "node:module";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execSync } from "node:child_process";

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require("playwright")); } catch {
  ({ chromium } = require(path.join(execSync("npm root -g").toString().trim(), "playwright")));
}
const [scan, outDir, model] = process.argv.slice(2);
if (!scan || !outDir) { console.error("usage: render.mjs scan.glb out_dir [model.glb]"); process.exit(1); }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const modelPath = model || path.join(repo, "teryx/web/virtual/teryx.glb");
const files = { "/scan.glb": path.resolve(scan), "/model.glb": path.resolve(modelPath) };
const type = p => p.endsWith(".js") ? "text/javascript" : p.endsWith(".html") ? "text/html" : "application/octet-stream";
const srv = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split("?")[0]);
  const p = files[u] || path.join(repo, path.normalize(u));
  if (!p.startsWith(repo) && !Object.values(files).includes(p)) { res.statusCode = 403; return res.end(); }
  fs.readFile(p, (e, d) => { if (e) { res.statusCode = 404; return res.end(); } res.setHeader("Content-Type", type(p)); res.end(d); });
}).listen(0);
const port = srv.address().port;
fs.mkdirSync(outDir, { recursive: true });
const b = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const pg = await b.newPage({ viewport: { width: 1400, height: 900 } });
pg.on("pageerror", e => console.log("page error:", e.message));
await pg.goto(`http://localhost:${port}/tools/scan/view.html?scan=/scan.glb&model=/model.glb`);
await pg.waitForFunction("window.ready", null, { timeout: 240000 });
const shots = [
  ["side", "view", ["side", [0, 1, 0], 1.1]],
  ["front", "view", ["front", [0, 1, 0], 1.1]],
  ["rear", "view", ["rear", [0, 1, 0], 1.1]],
  ["top", "view", ["top", [0, 0, 0], 1.1]],
  ["clip", "clip", [0.15]],
  ["dash", "view", ["rear", [0.4, 0.95, 0], 0.45]],
  ["dash-side", "view", ["side", [0.5, 0.95, 0], 0.4]],
];
for (const [name, fn, args] of shots) {
  await pg.evaluate(([f, a]) => window[f](...a), [fn, args]);
  if (fn === "clip") continue;
  await pg.locator("canvas").screenshot({ path: path.join(outDir, `${name}.png`) });
  console.log("wrote", path.join(outDir, `${name}.png`));
}
await b.close(); srv.close();
