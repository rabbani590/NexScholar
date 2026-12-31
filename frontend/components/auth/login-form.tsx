"use client";
import * as React from "react";
import Link from "next/link";
import {
  AuthHeading,
  EmailNotice,
  FormError,
  PasswordInput,
  ProviderButtons,
  linkClasses,
  useSubmit,
} from "@/components/auth/parts";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { auth, type EmailResult } from "@/lib/auth";

/** A full page load, so that nothing cached before the sign-in is reused. */
const go = (path: string) => window.location.assign(path);

export function LoginForm({ next, mfa, providerError }: { next: string; mfa: boolean; providerError: string | null }) {
  const [step, setStep] = React.useState<"password" | "code">(mfa ? "code" : "password");
  const [email, setEmail] = React.useState("");
  const [resent, setResent] = React.useState<EmailResult | null>(null);
  const { busy, error, code, run, setError } = useSubmit();

  async function signIn(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const password = String(new FormData(e.currentTarget).get("password"));
    setResent(null);
    const result = await run(() => auth.login({ email, password }));
    if (result?.status === "mfa_required") setStep("code");
    else if (result) go(next);
  }

  async function sendCode(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = String(new FormData(e.currentTarget).get("code"));
    if (await run(() => auth.verifyMfa(value))) go(next);
  }

  if (step === "code") {
    return (
      <>
        <AuthHeading title="Enter your code">
          Open your authenticator app and type the six-digit code. A recovery code works too.
        </AuthHeading>
        <form onSubmit={sendCode} className="grid gap-5">
          <FormError message={error} />
          <Field label="Code">
            <Input
              name="code"
              autoComplete="one-time-code"
              autoCapitalize="none"
              spellCheck={false}
              minLength={6}
              maxLength={20}
              required
              autoFocus
            />
          </Field>
          <Button type="submit" size="lg" loading={busy}>
            Sign in
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              setError(null);
              setStep("password");
            }}
          >
            Use another account
          </Button>
        </form>
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Sign in">
        New to NexScholar?{" "}
        <Link href={`/register?next=${encodeURIComponent(next)}`} className={linkClasses}>
          Create an account
        </Link>
      </AuthHeading>
      {providerError ? (
        <div className="mb-6">
          <FormError message={providerError} />
        </div>
      ) : null}
      <ProviderButtons />
      <form onSubmit={signIn} className="grid gap-5">
        <FormError message={error} />
        {code === "email_not_verified" ? (
          <Button
            type="button"
            variant="outline"
            loading={busy}
            onClick={async () => {
              const r = await run(() => auth.resendVerification(email));
              if (r) setResent(r);
            }}
          >
            Send the confirmation email again
          </Button>
        ) : null}
        {resent ? <EmailNotice result={resent} email={email} /> : null}
        <Field label="Email">
          <Input
            name="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password">
          <PasswordInput name="password" autoComplete="current-password" required />
        </Field>
        <Link href="/forgot-password" className={`${linkClasses} -mt-2 w-fit text-sm`}>
          Forgot your password?
        </Link>
        <Button type="submit" size="lg" loading={busy}>
          Sign in
        </Button>
      </form>
    </>
  );
}
