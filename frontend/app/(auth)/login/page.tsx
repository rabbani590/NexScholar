import type { Metadata } from "next";
import { LoginForm } from "@/components/auth/login-form";
import { safeNext } from "@/lib/auth";

export const metadata: Metadata = { title: "Sign in" };

const providerErrors: Record<string, string> = {
  account_suspended: "This account is suspended. Contact support.",
  not_configured: "That sign-in method is not set up on this server. Use your email instead.",
};

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { next, mfa, error } = await searchParams;
  const code = typeof error === "string" ? error : null;
  return (
    <LoginForm
      next={safeNext(typeof next === "string" ? next : null)}
      mfa={mfa === "1"}
      providerError={
        code ? (providerErrors[code] ?? "That sign-in did not finish. Try again, or use your email.") : null
      }
    />
  );
}
