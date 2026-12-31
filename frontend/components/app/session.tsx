/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { createContext, useContext } from "react";
import { useApi } from "./client";

export type Me = {
  id: string;
  email: string;
  name: string;
  role: "researcher" | "supervisor" | "institution_admin" | "admin";
  is_super_admin?: boolean;
  email_verified: boolean;
  mfa_enabled: boolean;
  institution_id: string | null;
  affiliation: string | null;
  has_password: boolean;
  premium: boolean;
  supervised_projects: number;
  pending_supervisor_invitations: number;
};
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
  const list: any[] = Array.isArray(q.data) ? q.data : (q.data?.items ?? []);
  return { ...q, list, options: list.map((p) => ({ value: p.id as string, label: p.title as string })) };
}
