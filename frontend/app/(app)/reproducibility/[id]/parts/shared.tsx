/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { Trash2 } from "lucide-react";
import { api } from "@/components/app/client";
import { Confirm } from "@/components/app/kit";

export const ORIGIN: Record<string, string> = {
  measured: "Measured here",
  stated: "As stated",
  imported: "From the plugin",
};
export const VERDICT: Record<string, { text: string; tone: "good" | "bad" | "neutral" }> = {
  matched_exactly: { text: "Same values", tone: "good" },
  matched_within_tolerance: { text: "Agrees within tolerance", tone: "good" },
  did_not_match: { text: "Different", tone: "bad" },
};
export type P = { base: string; d: any; edits: boolean; reload: () => void; project: string };
export const of = (d: any, kind: string) => d.records.filter((r: any) => r.kind === kind) as any[];
export const named = (rows: any[]) => rows.map((r) => ({ value: r.label, label: `${r.label}. ${r.title}` }));
export const Remove = ({ base, r, reload }: { base: string; r: any; reload: () => void }) => (
  <Confirm
    iconOnly
    icon={Trash2}
    label={`Delete ${r.label}`}
    title={`Delete ${r.label}?`}
    body="The entry leaves the record. The files that it names are not touched."
    onConfirm={async () => {
      await api.del(`${base}/records/${r.id}`);
      reload();
    }}
  />
);
