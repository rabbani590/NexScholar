import { api } from "@/lib/api";
import type { User } from "@/lib/types";

export type LoginResult = { mfa_required?: boolean } & Partial<User>;

export const auth = {
  me: () => api.get<User>("/me"),
  register: (body: { name: string; email: string; password: string }) => api.post("/auth/register", body),
  login: (body: { email: string; password: string }) => api.post<LoginResult>("/auth/login", body),
  verifyMfa: (code: string) => api.post("/auth/mfa/verify", { code }),
  verifyEmail: (token: string) => api.post("/auth/verify-email", { token }),
  forgotPassword: (email: string) => api.post("/auth/forgot-password", { email }),
  resetPassword: (token: string, password: string) => api.post("/auth/reset-password", { token, password }),
  logout: () => api.post("/auth/logout"),
};

/** Accepts only a path on this site, so ?next= can never send someone to another one. */
export function safeNext(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/")) return fallback;
  try {
    const url = new URL(next, "http://internal.invalid");
    const local = url.origin === "http://internal.invalid" && !url.pathname.startsWith("//");
    return local ? url.pathname + url.search + url.hash : fallback;
  } catch {
    return fallback;
  }
}
