import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(path.resolve("app/tokens.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const [light, dark] = css
  .split(".dark {")
  .map((block) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()])));
const themes: Record<string, Record<string, string>> = { light, dark: { ...light, ...dark } };

const hex = (t: Record<string, string>, name: string): string => {
  const ref = t[name].match(/^var\(--([\w-]+)\)$/);
  return ref ? hex(t, ref[1]) : t[name];
};
const luminance = (c: string) => {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(c.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};

/** Text needs 4.5:1 and the outline of a control 3:1 (WCAG 2.2 AA, 1.4.3 and 1.4.11). */
const TEXT = [
  ["foreground", "background"],
  ["foreground", "card"],
  ["heading", "background"],
  ["muted-foreground", "background"],
  ["muted-foreground", "card"],
  ["muted-foreground", "muted"],
  ["muted-foreground", "secondary"],
  ["muted-foreground", "accent"],
  ["primary-foreground", "primary"],
  ["primary-foreground", "primary-hover"],
  ["secondary-foreground", "secondary"],
  ["accent-foreground", "accent"],
  ["link", "background"],
  ["link", "card"],
  ["destructive-foreground", "destructive"],
  ["destructive-text", "card"],
  ["success-text", "card"],
  ["warning-text", "card"],
  ["gold-foreground", "gold"],
  ["gold-text", "card"],
  ["gold-text", "gold-soft"],
  ["gold", "navy"],
  ["navy-foreground", "navy"],
  ["navy-muted", "navy"],
  ["navy-muted", "navy-raised"],
  ["sidebar-foreground", "sidebar"],
  ["sidebar-primary-foreground", "sidebar-primary"],
  ["sidebar-accent-foreground", "sidebar-accent"],
];
const OUTLINE = [
  ["input", "card"],
  ["input", "background"],
  ["ring", "background"],
  ["ring", "card"],
  ["chart-1", "card"],
  ["chart-2", "card"],
  ["chart-3", "card"],
  ["chart-4", "card"],
  ["chart-5", "card"],
];

describe.each(["light", "dark"])("%s theme", (name) => {
  const t = themes[name];
  it.each(TEXT)("%s can be read on %s", (a, b) => expect(contrast(hex(t, a), hex(t, b))).toBeGreaterThanOrEqual(4.5));
  it.each(OUTLINE)("%s stands out on %s", (a, b) => expect(contrast(hex(t, a), hex(t, b))).toBeGreaterThanOrEqual(3));
});

it("keeps the exact brand palette", () => {
  expect(
    [
      "midnight",
      "deep",
      "royal",
      "electric",
      "gold",
      "gold-soft",
      "white",
      "cloud",
      "slate",
      "text",
      "border",
      "success",
      "warning",
      "error",
    ].map((n) => light[`brand-${n}`]),
  ).toEqual([
    "#101d35",
    "#172b4d",
    "#2463eb",
    "#4f83ff",
    "#e6c77a",
    "#f5ebd0",
    "#ffffff",
    "#f7f9fc",
    "#64748b",
    "#1e293b",
    "#e2e8f0",
    "#16a34a",
    "#f59e0b",
    "#dc2626",
  ]);
});
