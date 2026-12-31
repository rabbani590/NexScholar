// Opens every signed-in page in a real browser, walks the menu, and reports script errors, failed API calls and
// pages wider than the screen. Run tests/e2e/acceptance.py --state state.json first, then:
//   node tests/e2e/pages.mjs state.json [screenshot folder]
import { createRequire } from "node:module";
import { createHmac } from "node:crypto";
import { mkdirSync, readFileSync } from "node:fs";
let chromium;
try { ({ chromium } = await import("playwright")); } catch { ({ chromium } = createRequire("/")("playwright")); }

const s = JSON.parse(readFileSync(process.argv[2], "utf8"));
const shots = process.argv[3];
const base = process.env.BASE_URL ?? "http://localhost:8080";
if (shots) mkdirSync(shots, { recursive: true });
let failed = 0;
const say = (ok, name, note = "") => { if (!ok) failed++; console.log(ok ? "PASS" : "FAIL", name, note); };

function totp(secret) {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g).map((x) => parseInt(x, 2)));
  const count = Buffer.alloc(8);
  count.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac("sha1", key).update(count).digest();
  return String((h.readUInt32BE(h[19] & 15) & 0x7fffffff) % 1e6).padStart(6, "0");
}

const browser = await chromium.launch();

async function signIn(email, code) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.problems = [];
  page.on("pageerror", (e) => page.problems.push("script: " + e.message.slice(0, 300)));
  page.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && page.problems.push("console: " + m.text().slice(0, 300)));
  page.on("response", (r) => r.status() >= 400 && page.problems.push(`${r.status()} ${r.request().method()} ${r.url().replace(base, "")}`));
  await page.goto(base + "/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(s.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  if (code) {
    await page.getByLabel("Code").fill(totp(s.totp));
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
  }
  await page.waitForURL(/\/(dashboard|admin|supervisor)/);
  page.problems.length = 0;
  return page;
}

async function open(page, path) {
  page.problems.length = 0;
  await page.setViewportSize({ width: 1280, height: 860 });
  await page.goto(base + path, { waitUntil: "load" });
  await page.waitForTimeout(1200);
  if (shots) await page.screenshot({ path: `${shots}/${path.replace(/[^a-z0-9]+/gi, "_").slice(0, 40)}.png` });
  await page.setViewportSize({ width: 375, height: 800 });
  await page.waitForTimeout(150);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  if (wide > 1) page.problems.push(`${wide}px wider than a phone`);
  const text = await page.locator("main").first().innerText();
  if (text.trim().length < 20) page.problems.push("page is empty");
  say(!page.problems.length, path, [...new Set(page.problems)].join("; "));
}

// A fresh load hides what goes wrong when one page gives way to the next, so walk the menu as well.
async function walk(page) {
  page.problems.length = 0;
  await page.setViewportSize({ width: 1280, height: 860 });
  await page.goto(base + "/dashboard", { waitUntil: "load" });
  const links = page.getByRole("navigation", { name: "Workspace" }).getByRole("link");
  await links.first().waitFor();
  const paths = await links.evaluateAll((list) => list.map((a) => a.getAttribute("href")));
  for (const path of [...paths.slice(1), paths[0]]) {
    await page.locator(`nav[aria-label=Workspace] a[href="${path}"]`).click();
    await page.waitForURL(base + path);
    await page.locator("main h1").first().waitFor().catch(() => page.problems.push(`${path} shows no heading`));
    await page.waitForTimeout(500);
  }
  say(paths.length > 5 && !page.problems.length, `menu, ${paths.length} pages in one visit`, [...new Set(page.problems)].join("; "));
}

const only = (list) => list.filter(Boolean);
const ann = await signIn(s.ann);
for (const path of only(["/dashboard", "/projects", `/projects/${s.project}`, "/assistant", `/assistant?c=${s.chat}`, "/skills",
  "/skills/05-statistical-analysis", "/documents", `/documents/${s.paper}`, "/literature", "/statistics", "/thesis",
  `/thesis/${s.project}`, "/usage", "/subscription", "/account", "/institution", "/supervisor",
  "/research", "/analysis", "/graph", "/gaps", "/team", "/alerts", "/proposals", "/journals", "/viva", "/planner", `/planner/${s.project}`,
  "/collaboration", "/evidence", `/evidence/${s.project}`, "/reproducibility", `/reproducibility/${s.project}`, "/health", `/health/${s.project}`])) await open(ann, path);
await walk(ann);
const sup = await signIn(s.sup);
for (const path of ["/dashboard", "/supervisor"]) await open(sup, path);
const admin = await signIn(s.admin, true);
await open(admin, "/admin");
await browser.close();
console.log(failed ? `${failed} checks have problems` : "every page opened cleanly");
process.exit(failed ? 1 : 0);
