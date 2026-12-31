// Renders the PNG and ICO brand files from public/brand/*.svg. Needs Playwright with Chromium.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const { chromium } = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch();

async function render(svg, width, height) {
  const page = await browser.newPage({ viewport: { width, height } });
  const data = readFileSync(join(root, "public/brand", svg)).toString("base64");
  await page.setContent(
    `<body style="margin:0"><img src="data:image/svg+xml;base64,${data}" style="display:block;width:${width}px;height:${height}px">`,
  );
  await page.waitForFunction(() => document.images[0].complete);
  const png = await page.screenshot({ omitBackground: true });
  await page.close();
  return png;
}

writeFileSync(join(root, "public/brand/icon-192.png"), await render("app-icon.svg", 192, 192));
writeFileSync(join(root, "public/brand/icon-512.png"), await render("app-icon.svg", 512, 512));
writeFileSync(join(root, "public/brand/icon-maskable-512.png"), await render("app-icon-square.svg", 512, 512));
writeFileSync(join(root, "app/apple-icon.png"), await render("app-icon-square.svg", 180, 180));
writeFileSync(join(root, "app/opengraph-image.png"), await render("social-card.svg", 1200, 630));

// favicon.ico: one 32 px PNG inside an ICO header, for browsers that ignore SVG icons.
const png = await render("app-icon.svg", 32, 32);
const header = Buffer.alloc(22);
header.writeUInt16LE(1, 2);
header.writeUInt16LE(1, 4);
header.writeUInt8(32, 6);
header.writeUInt8(32, 7);
header.writeUInt16LE(1, 10);
header.writeUInt16LE(32, 12);
header.writeUInt32LE(png.length, 14);
header.writeUInt32LE(22, 18);
writeFileSync(join(root, "app/favicon.ico"), Buffer.concat([header, png]));
await browser.close();
