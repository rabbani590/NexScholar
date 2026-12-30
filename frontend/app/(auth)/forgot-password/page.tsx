import type { Metadata } from "next";
import { ForgotPasswordForm } from "@/components/auth/email-forms";

export const metadata: Metadata = { title: "Reset your password" };

export default function Page() {
  return <ForgotPasswordForm />;
}
