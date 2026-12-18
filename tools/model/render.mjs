// Screenshots of the parts model, for checking it by eye and in CI.
//
//   node tools/model/render.mjs model.glb out_dir [view[:anim:t][:hide=a,b][:only=a][:xray]] ...
//
// Views: iso side front rear top under bay baytop corner. With no views it does a standard set.
// Prints the GLB's animations and tagged nodes as JSON. Uses the pre-installed Playwright.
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
const [glb, outDir, ...specs] = process.argv.slice(2);
if (!glb || !outDir) { console.error("usage: render.mjs model.glb out_dir [views...]"); process.exit(1); }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const srv = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split("?")[0]);
  const p = u === "/model.glb" ? path.resolve(glb) : path.join(repo, path.normalize(u));
  if (u !== "/model.glb" && !p.startsWith(repo)) { res.statusCode = 403; return res.end(); }
  fs.readFile(p, (e, d) => {
    if (e) { res.statusCode = 404; return res.end(); }
    res.setHeader("Content-Type", p.endsWith(".js") ? "text/javascript" : p.endsWith(".html") ? "text/html" : "application/octet-stream");
    res.end(d);
  });
}).listen(0);
const port = srv.address().port;
fs.mkdirSync(outDir, { recursive: true });
const b = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const list = specs.length ? specs : ["iso", "iso:::xray", "side::::xray", "bay:::hide=body", "baytop:::hide=body", "corner:Articulate:0.25:hide=body", "front:Steer:0.25:hide=body"];
let errors = 0;
for (const spec of list) {
  const [view, anim, t, ...rest] = spec.split(":");
  const qs = new URLSearchParams({ glb: "/model.glb", view });
  if (anim) { qs.set("anim", anim); qs.set("t", t || "0"); }
  for (const r of rest) { if (!r) continue; const [k, v] = r.split("="); qs.set(k, v || "1"); }
  const pg = await b.newPage({ viewport: { width: 1200, height: 800 } });
  pg.on("pageerror", e => { errors++; console.log("page error:", e.message); });
  await pg.goto(`http://localhost:${port}/tools/model/view.html?${qs}`);
  await pg.waitForFunction("window.ready", null, { timeout: 240000 });
  const name = spec.replace(/[^a-z0-9.=,]+/gi, "_").replace(/_+$/, "");
  await pg.screenshot({ path: path.join(outDir, `${name}.png`) });
  if (spec === list[0]) console.log(JSON.stringify(await pg.evaluate("window.info")));
  await pg.close();
}
await b.close(); srv.close();
process.exit(errors ? 1 : 0);
