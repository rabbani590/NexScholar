import type { Metadata } from "next";
import { ResetPasswordForm } from "@/components/auth/email-forms";

// The address holds a one-time token, so it must not be passed on in a Referer header.
export const metadata: Metadata = { title: "Choose a new password", referrer: "no-referrer" };

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <ResetPasswordForm token={typeof token === "string" ? token : null} />;
}
