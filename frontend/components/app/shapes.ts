export type UsageGroup = { key: string | null; requests: number; cost_usd: number };
export type UsageSummary = {
  month: string;
  resets_at: string;
  budget_usd: number;
  spent_usd: number;
  held_usd: number;
  remaining_usd: number;
  percent_used: number;
  requests: number;
  failed: number;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  by_model: UsageGroup[];
  by_skill: UsageGroup[];
  by_project: UsageGroup[];
};
/** Largest first, with ids replaced by names where they are known. */
export const costBars = (rows: UsageGroup[], names: Record<string, string> = {}, none = "General") =>
  [...rows]
    .sort((a, b) => b.cost_usd - a.cost_usd)
    .map((r) => ({ label: r.key ? (names[r.key] ?? r.key) : none, value: r.cost_usd }));
