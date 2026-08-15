/**
 * Persist-check for MoneyPrinterTurbo Toonflow patches.
 * Exit 0 = ok, 1 = missing fixes (would break after restart).
 */
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const checks = [];

function read(rel) {
  const p = path.join(root, rel);
  if (!fs.existsSync(p)) return { ok: false, path: p, text: "" };
  return { ok: true, path: p, text: fs.readFileSync(p, "utf8") };
}

function must(rel, needles, label) {
  const f = read(rel);
  if (!f.ok) {
    checks.push({ ok: false, label, detail: `missing file ${rel}` });
    return;
  }
  const missing = needles.filter((n) => !f.text.includes(n));
  if (missing.length) {
    checks.push({ ok: false, label, detail: `missing: ${missing.join(" | ")}` });
  } else {
    checks.push({ ok: true, label, detail: "ok" });
  }
}

// 1) Source-only boot (broken bundle disabled)
must(
  "scripts/toonflow-app.bat",
  ["tsx.cmd", "src\\app.ts", "NODE_ENV='dev'", "only source start is allowed", "app.js.disabled"],
  "start-script source-only (no bundle)",
);
must(
  "scripts/toonflow-app.sh",
  ["only source start is allowed", "tsx src/app.ts", "app.js.disabled"],
  "start-script.sh source-only (no bundle)",
);

// 2) Grok video download must use Bearer
must(
  "vendor/toonflow-app/data/vendor/grok.ts",
  ['version: "1.7"', "urlToBase64(s, auth)", "带鉴权下载成功", "VIDEO_DURATION_MAP_BASE"],
  "runtime grok.ts auth + video param guards",
);

// 3) Packaged template must match (so reinstall still has fix)
try {
  const vpath = path.join(root, "vendor/toonflow-app/src/lib/vendor.json");
  const vendor = JSON.parse(fs.readFileSync(vpath, "utf8"));
  const g = vendor["grok.ts"] || "";
  const need = ['version: "1.7"', "urlToBase64(s, auth)", "带鉴权下载成功", "VIDEO_DURATION_MAP_BASE"];
  const missing = need.filter((n) => !g.includes(n));
  checks.push({
    ok: missing.length === 0,
    label: "vendor.json grok template",
    detail: missing.length ? `missing: ${missing.join(" | ")}` : "ok",
  });
} catch (e) {
  checks.push({ ok: false, label: "vendor.json grok template", detail: String(e.message || e) });
}

// 4) fixDB must not force-overwrite every boot
must(
  "vendor/toonflow-app/src/lib/fixDB.ts",
  [  "带鉴权下载成功", "urlToBase64(s, auth)", "grokVer < 1.7"],
  "fixDB never clobber grok",
);

// 5) Same-origin oss URLs for iframe playback
must(
  "vendor/toonflow-app/src/utils/oss.ts",
  ["Same-origin path", "return `/${prefix}/${rel}`"],
  "oss same-origin urls",
);

// 6) Video static Range support
must(
  "vendor/toonflow-app/src/app.ts",
  ["acceptRanges: true", "mp4|webm|mov"],
  "oss acceptRanges for video",
);

// 7) Download helpers use auth + no system proxy
must("vendor/toonflow-app/src/utils/vm.ts", ["proxy: false"], "vm urlToBase64 no proxy");
must("vendor/toonflow-app/src/utils/ai.ts", ["Authorization", "proxy: false"], "ai video auth download");

// 8) Empty file not marked success
must(
  "vendor/toonflow-app/src/routes/production/workbench/batchGenerateVideo.ts",
  ["视频文件无效", "buf.length < 1024"],
  "batchGenerateVideo empty guard",
);

let failed = 0;
for (const c of checks) {
  const mark = c.ok ? "OK " : "FAIL";
  console.log(`[${mark}] ${c.label}: ${c.detail}`);
  if (!c.ok) failed++;
}
console.log(failed ? `\n${failed} check(s) failed` : "\nAll Toonflow persistence checks passed");
process.exit(failed ? 1 : 0);
