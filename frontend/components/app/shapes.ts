import type { Shape } from "@/lib/routes";

type UsageGroup = Pick<Shape<"UsageSummary">["by_skill"][number], "key" | "cost_usd">;
/** Largest first, with ids replaced by names where they are known. */
export const costBars = (rows: UsageGroup[], names: Record<string, string> = {}, none = "General") =>
  [...rows]
    .sort((a, b) => b.cost_usd - a.cost_usd)
    .map((r) => ({ label: r.key ? (names[r.key] ?? r.key) : none, value: r.cost_usd }));
