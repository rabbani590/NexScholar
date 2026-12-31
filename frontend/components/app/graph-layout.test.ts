import { describe, expect, it } from "vitest";
import { fit, readable, short } from "./graph-layout";

const cloud = [
  ...Array.from({ length: 20 }, (_, i) => ({
    id: `in${i}`,
    x: Math.cos(i) * (1 + i / 20),
    y: Math.sin(i) * (1 + i / 20),
  })),
  { id: "far", x: 60, y: -40 },
];

describe("fit", () => {
  it.each([
    [1000, 620],
    [320, 500],
  ])("keeps every node inside a frame of %i by %i", (w, h) => {
    for (const p of fit(cloud, w, h).values()) {
      expect(p.x).toBeGreaterThanOrEqual(0);
      expect(p.x).toBeLessThanOrEqual(w);
      expect(p.y).toBeGreaterThanOrEqual(0);
      expect(p.y).toBeLessThanOrEqual(h);
    }
  });

  it("opens up the busy middle when one node lies far out", () => {
    const at = fit(cloud, 1000, 620);
    const xs = cloud.slice(0, 20).map((n) => at.get(n.id)!.x);
    // A plain fit would give the 20 inner nodes under 5% of the width.
    expect(Math.max(...xs) - Math.min(...xs)).toBeGreaterThan(120);
  });

  it("copes with no node and with one", () => {
    expect(fit([], 100, 100).size).toBe(0);
    expect(fit([{ id: "a", x: 3, y: 3 }], 100, 100).get("a")).toBeTruthy();
  });
});

describe("readable", () => {
  const name = (id: string, x: number, y: number) => ({ id, text: "A name of some length", x, y, r: 6 });
  it("leaves out a name that would cover an earlier one", () => {
    expect([...readable([name("a", 50, 50), name("b", 60, 55), name("c", 50, 90)], 1000).keys()]).toEqual(["a", "c"]);
  });
  it("puts a name on the left where the right side has no room", () => {
    const side = readable([name("a", 50, 50), name("b", 960, 50)], 1000);
    expect([side.get("a"), side.get("b")]).toEqual(["right", "left"]);
  });
  it("shortens long names", () => {
    expect(short("x".repeat(60))).toHaveLength(37);
  });
});
