// Drive the app in headless Chrome through the DevTools protocol, with no dependency (Node 22+ has fetch and WebSocket).
//
//   node tools/browser_check.mjs <url> <outDir> '<steps json>'   (or @steps.json: PowerShell eats the quotes of inline JSON)
//
// steps: [{"wait": ms}, {"eval": "js expression, awaited"}, {"click": "css selector"}, {"shot": "name.png"},
//         {"text": "css selector"}  (prints the visible text), {"size": [w, h]}]
// Prints every console error / warning and uncaught exception the page raised (the plain --screenshot mode hides them).
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [url, outDir, stepsJson = "[]"] = process.argv.slice(2);
const steps = JSON.parse(stepsJson.startsWith("@") ? readFileSync(stepsJson.slice(1), "utf8").replace(/^\uFEFF/, "") : stepsJson); // "@file.json" avoids shell quoting
const CHROME = process.env.CHROME || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9300 + Math.floor(Math.random() * 500);
mkdirSync(outDir, { recursive: true });
const profile = mkdtempSync(join(tmpdir(), "qc-cdp-"));
const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Watchdog: a stuck page or protocol call must never hang the caller.
setTimeout(() => { console.log("TIMEOUT: the run took more than 150 s, giving up"); chrome.kill(); process.exit(2); }, 150000);
async function connect() {
  for (let i = 0; i < 60; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* not up yet */ }
    await sleep(250);
  }
  throw new Error("Chrome did not start");
}

const ws = new WebSocket(await connect());
await new Promise((r) => (ws.onopen = r));
let id = 0;
const pending = new Map();
const problems = [];
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); return; }
  if (msg.method === "Runtime.exceptionThrown") {
    const d = msg.params.exceptionDetails;
    problems.push(`EXCEPTION ${d.exception?.description?.split("\n")[0] || d.text} (${d.url?.split("/").slice(-2).join("/")}:${d.lineNumber + 1})`);
  } else if (msg.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(msg.params.type)) {
    problems.push(`console.${msg.params.type}: ${msg.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 300)}`);
  } else if (msg.method === "Network.responseReceived" && msg.params.response.status >= 400) {
    problems.push(`HTTP ${msg.params.response.status} ${msg.params.response.url.replace(/^https?:\/\/[^/]+\//, "")}`);
  } else if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") {
    problems.push(`log: ${msg.params.entry.text} ${msg.params.entry.url?.split("/").slice(-2).join("/") || ""}`);
  }
};
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const n = ++id;
  pending.set(n, (msg) => (msg.error ? reject(new Error(`${method}: ${msg.error.message}`)) : resolve(msg.result)));
  ws.send(JSON.stringify({ id: n, method, params }));
});
const evaluate = async (expression) => {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};

await send("Page.enable");
await send("Runtime.enable");
await send("Network.enable");
await send("Log.enable");
await send("Network.setCacheDisabled", { cacheDisabled: true });
await send("Page.navigate", { url });
await sleep(4000);
for (const s of steps) {
  try {
    if (s.wait) await sleep(s.wait);
    else if (s.size) await send("Emulation.setDeviceMetricsOverride", { width: s.size[0], height: s.size[1], deviceScaleFactor: 1, mobile: false });
    else if (s.eval) { const v = await evaluate(s.eval); if (v !== undefined) console.log("eval =>", JSON.stringify(v)?.slice(0, 600)); }
    else if (s.click) await evaluate(`(() => { const e = document.querySelector(${JSON.stringify(s.click)}); if (!e) throw new Error("no element " + ${JSON.stringify(s.click)}); e.click(); })()`);
    else if (s.text) console.log(`text[${s.text}] =>`, JSON.stringify(await evaluate(`document.querySelector(${JSON.stringify(s.text)})?.innerText ?? null`)).slice(0, 1500));
    else if (s.shot) {
      const r = await send("Page.captureScreenshot", { format: "png" });
      writeFileSync(join(outDir, s.shot), Buffer.from(r.data, "base64"));
      console.log("shot", s.shot);
    }
  } catch (e) { problems.push(`STEP ${JSON.stringify(s)} failed: ${e.message}`); }
}
console.log(problems.length ? `--- ${problems.length} problem(s):\n${[...new Set(problems)].join("\n")}` : "--- no console errors, warnings or failed requests");
ws.close();
chrome.kill();
await sleep(500);
try { rmSync(profile, { recursive: true, force: true }); } catch { /* profile still locked: harmless temp dir */ }
process.exit(0);
