"use client";
import { createContext, useContext } from "react";
import { type AnswerOf, items, useApi } from "./client";

export type Me = AnswerOf<"/me">;
type Ctx = { me: Me; reload: () => void };
export const SessionContext = createContext<Ctx | null>(null);
export function useMe() {
  const c = useContext(SessionContext);
  if (!c) throw new Error("useMe must be used inside the signed-in layout");
  return c;
}
/** Projects for pickers. */
export function useProjects() {
  const q = useApi("/projects?limit=100");
  const list = items(q.data);
  return { ...q, list, options: list.map((p) => ({ value: p.id, label: p.title })) };
}
