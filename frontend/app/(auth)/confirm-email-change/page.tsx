import type { Metadata } from "next";
import { ConfirmEmailChangeForm } from "@/components/auth/email-forms";

// The address holds a one-time token, so it must not be passed on in a Referer header.
export const metadata: Metadata = { title: "Confirm your new email", referrer: "no-referrer" };

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <ConfirmEmailChangeForm token={typeof token === "string" ? token : null} />;
}
