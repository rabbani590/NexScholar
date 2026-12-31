// Opens every page, public and signed-in, in a real browser, in light and dark, at desktop and phone width, and walks
// the menu. Reports script errors, failed API calls, pages wider than the screen, missing headings, and
// what axe finds under the rules of WCAG 2.2 AA. Run acceptance.py --state state.json first, then:
//   (cd tests/e2e && npm ci && npx playwright install chromium)
//   node tests/e2e/pages.mjs state.json [screenshot folder]
import { createRequire } from "node:module";
import { createHmac } from "node:crypto";
import { mkdirSync, readFileSync } from "node:fs";
import { chromium } from "playwright";

const axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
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

function listen(page) {
  page.on("pageerror", (e) => page.problems.push("script: " + e.message.slice(0, 300)));
  page.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && page.problems.push("console: " + m.text().slice(0, 300)));
  page.on("response", (r) => r.status() >= 400 && page.problems.push(`${r.status()} ${r.request().method()} ${r.url().replace(base, "")}`));
}

async function signIn(email, code) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.problems = [];
  listen(page);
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

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
async function look(page, view) {
  const found = await page.evaluate(async (rules) => {
    const r = await window.axe.run(document, { runOnly: rules, resultTypes: ["violations"] });
    return {
      wide: document.documentElement.scrollWidth - innerWidth,
      heads: document.querySelectorAll("h1").length,
      rules: r.violations.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].html.slice(0, 140)}`),
    };
  }, RULES);
  if (found.wide > 1) page.problems.push(`${view}: ${found.wide}px wider than the screen`);
  if (found.heads !== 1) page.problems.push(`${view}: ${found.heads} main headings`);
  for (const r of found.rules) page.problems.push(`${view}: ${r}`);
}

async function open(page, path) {
  page.problems.length = 0;
  await page.setViewportSize({ width: 1280, height: 860 });
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.goto(base + path, { waitUntil: "load" });
  await page.locator("main h1").first().waitFor().catch(() => {});
  await page.waitForLoadState("networkidle");
  await page.evaluate(axe);
  if (shots) await page.screenshot({ path: `${shots}/${path.replace(/[^a-z0-9]+/gi, "_").slice(0, 40)}.png` });
  for (const colorScheme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 860 });
      await page.waitForTimeout(150);
      await look(page, `${colorScheme} ${width}`);
    }
  }
  const text = await page.locator("main").first().innerText();
  if (text.trim().length < 20) page.problems.push("page is empty");
  if (!/^(?!Loading).*NexScholar/.test(await page.title())) page.problems.push(`title: ${await page.title()}`);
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
const visitor = await (await browser.newContext()).newPage();
visitor.problems = [];
listen(visitor);
for (const path of ["/", "/pricing", "/features", "/faq", "/about", "/contact", "/for-universities", "/research-skills", "/research-disciplines",
  "/ai-assistant", "/literature-review", "/research-methodology", "/statistical-analysis", "/thesis-workspace", "/privacy", "/terms",
  "/login", "/register", "/forgot-password"]) await open(visitor, path);
const ann = await signIn(s.ann);
for (const path of only(["/dashboard", "/projects", `/projects/${s.project}`, "/assistant", `/assistant?c=${s.chat}`, "/skills",
  "/skills/05-statistical-analysis", "/documents", `/documents/${s.paper}`, "/literature", "/statistics", "/thesis",
  `/thesis/${s.project}`, "/usage", "/subscription", "/account", "/institution", "/supervisor",
  "/research", "/analysis", "/graph", "/gaps", "/team", "/alerts", "/proposals", "/journals", "/viva", "/planner", `/planner/${s.project}`,
  "/collaboration", "/evidence", `/evidence/${s.project}`, "/reproducibility", `/reproducibility/${s.project}`, "/health", `/health/${s.project}`, `/collaboration/${s.project}`, `/thesis/${s.project}/review`, ...s.more])) await open(ann, path);
await walk(ann);
const sup = await signIn(s.sup);
for (const path of ["/dashboard", "/supervisor"]) await open(sup, path);
const admin = await signIn(s.admin, true);
await open(admin, "/admin");
await browser.close();
console.log(failed ? `${failed} checks have problems` : "every page opened cleanly");
process.exit(failed ? 1 : 0);
