import { api } from "@/lib/api";
import type { User } from "@/lib/types";

/** What happened to the email the server tried to send. */
export type EmailDelivery = "sent" | "queued" | "failed" | "not_configured";
export type EmailResult = { message: string; email_delivery: EmailDelivery };
export type LoginResult = { status: "ok" | "mfa_required"; user: User | null };
export type Providers = { google: boolean; claude: boolean; email: boolean };

export const auth = {
  me: () => api.get<User>("/me"),
  providers: () => api.get<Providers>("/auth/providers"),
  register: (body: {
    name: string;
    email: string;
    password: string;
    role: "researcher" | "supervisor";
    accept_terms: true;
  }) => api.post<EmailResult>("/auth/register", body),
  resendVerification: (email: string) => api.post<EmailResult>("/auth/resend-verification", { email }),
  verifyEmail: (token: string) => api.post<{ message: string }>("/auth/verify-email", { token }),
  /** The server sends a link to the new address. The old one stays in use until that link is opened. */
  changeEmail: (new_email: string, password: string | null) =>
    api.post<EmailResult>("/auth/change-email", { new_email, password }),
  /** Ends every session, so the person has to sign in again. */
  confirmEmailChange: (token: string) => api.post<{ message: string }>("/auth/confirm-email-change", { token }),
  login: (body: { email: string; password: string }) => api.post<LoginResult>("/auth/login", body),
  /** Second step of a sign-in, or the end of two-step setup. Recovery codes come back after setup only. */
  verifyMfa: (code: string) => api.post<{ user: User; recovery_codes?: string[] }>("/auth/mfa/verify", { code }),
  forgotPassword: (email: string) => api.post<EmailResult>("/auth/forgot-password", { email }),
  resetPassword: (token: string, password: string) =>
    api.post<{ message: string }>("/auth/reset-password", { token, password }),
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
