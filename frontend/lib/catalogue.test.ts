import { describe, expect, it } from "vitest";
import { categories, disciplines, skills, skillsByNumber, skillsIn } from "@/lib/catalogue";

describe("catalogue", () => {
  it("lists all 34 skills once, in order, and each in a known category", () => {
    expect(skills.map((s) => s.number)).toEqual(Array.from({ length: 34 }, (_, i) => i + 1));
    expect(categories.flatMap((c) => skillsIn(c.id))).toHaveLength(34);
    for (const s of skills) expect(s.id.startsWith(String(s.number).padStart(2, "0"))).toBe(true);
  });
  it("lists eight disciplines", () => expect(disciplines).toHaveLength(8));
  it("looks skills up by number", () => expect(skillsByNumber(5)[0].id).toBe("05-statistical-analysis"));
});
