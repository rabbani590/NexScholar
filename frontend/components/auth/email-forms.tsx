"use client";
import * as React from "react";
import Link from "next/link";
import {
  AuthHeading,
  EmailNotice,
  FormError,
  PASSWORD_MIN,
  PasswordInput,
  linkClasses,
  useSubmit,
} from "@/components/auth/parts";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { auth, type EmailResult } from "@/lib/auth";

/** One email field, used to ask for a reset link or a new confirmation link. */
function EmailRequest({ label, send }: { label: string; send: (email: string) => Promise<EmailResult> }) {
  const [email, setEmail] = React.useState("");
  const [result, setResult] = React.useState<{ to: string; value: EmailResult } | null>(null);
  const { busy, error, run } = useSubmit();
  return (
    <form
      className="grid gap-5"
      onSubmit={async (e) => {
        e.preventDefault();
        setResult(null);
        const value = await run(() => send(email));
        if (value) setResult({ to: email, value });
      }}
    >
      <FormError message={error} />
      {result ? <EmailNotice result={result.value} email={result.to} /> : null}
      <Field label="Email">
        <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Button type="submit" size="lg" loading={busy}>
        {label}
      </Button>
      <Link href="/login" className={`${linkClasses} text-sm`}>
        Back to sign in
      </Link>
    </form>
  );
}

export function ForgotPasswordForm() {
  return (
    <>
      <AuthHeading title="Reset your password">
        Enter the email address of your account. We will send a link to choose a new password.
      </AuthHeading>
      <EmailRequest label="Send reset link" send={auth.forgotPassword} />
    </>
  );
}

export function ResetPasswordForm({ token }: { token: string | null }) {
  const [done, setDone] = React.useState(false);
  const { busy, error, run } = useSubmit();
  if (!token) {
    return (
      <>
        <AuthHeading title="This link is not complete">
          Open the whole link from your email, or ask for a new one.
        </AuthHeading>
        <Button asChild size="lg">
          <Link href="/forgot-password">Send a new link</Link>
        </Button>
      </>
    );
  }
  if (done) {
    return (
      <>
        <AuthHeading title="Your password is changed">
          All devices are signed out. Sign in with the new password.
        </AuthHeading>
        <Button asChild size="lg">
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  return (
    <>
      <AuthHeading title="Choose a new password" />
      <form
        className="grid gap-5"
        onSubmit={async (e) => {
          e.preventDefault();
          const password = String(new FormData(e.currentTarget).get("password"));
          if (await run(() => auth.resetPassword(token, password))) setDone(true);
        }}
      >
        <FormError message={error} />
        <Field label="New password" hint={`At least ${PASSWORD_MIN} characters.`}>
          <PasswordInput
            name="password"
            autoComplete="new-password"
            minLength={PASSWORD_MIN}
            maxLength={128}
            required
          />
        </Field>
        <Button type="submit" size="lg" loading={busy}>
          Save new password
        </Button>
        <Link href="/forgot-password" className={`${linkClasses} text-sm`}>
          Send a new link instead
        </Link>
      </form>
    </>
  );
}

export function VerifyEmailForm({ token }: { token: string | null }) {
  const [done, setDone] = React.useState(false);
  const { busy, error, run } = useSubmit();
  if (done) {
    return (
      <>
        <AuthHeading title="Your email is confirmed">You can sign in now.</AuthHeading>
        <Button asChild size="lg">
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  if (!token || error) {
    return (
      <>
        <AuthHeading title="Get a new confirmation link">
          Links work once and expire. Enter your email address and we will send another.
        </AuthHeading>
        {error ? (
          <div className="mb-5">
            <FormError message={error} />
          </div>
        ) : null}
        <EmailRequest label="Send confirmation link" send={auth.resendVerification} />
      </>
    );
  }
  // A button, not an automatic request: mail scanners that open links would use up the token.
  return (
    <>
      <AuthHeading title="Confirm your email">One click finishes creating your account.</AuthHeading>
      <Button
        size="lg"
        loading={busy}
        onClick={async () => {
          if (await run(() => auth.verifyEmail(token))) setDone(true);
        }}
      >
        Confirm my email
      </Button>
    </>
  );
}

export function ConfirmEmailChangeForm({ token }: { token: string | null }) {
  const [done, setDone] = React.useState(false);
  const { busy, error, code, run } = useSubmit();
  if (done) {
    return (
      <>
        <AuthHeading title="Your email address is changed">
          All devices are signed out. Sign in with the new address.
        </AuthHeading>
        <Button asChild size="lg">
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  if (!token || code === "invalid_token") {
    return (
      <>
        <AuthHeading title="This link does not work">
          It is incomplete, has expired or was used before. Your account keeps its present address. Ask for a new link
          in your account settings.
        </AuthHeading>
        <Button asChild size="lg">
          <Link href="/account">Open account settings</Link>
        </Button>
      </>
    );
  }
  return (
    <>
      <AuthHeading title="Confirm your new email">
        This makes it the address you sign in with. All devices will be signed out.
      </AuthHeading>
      <div className="grid gap-5">
        <FormError message={error} />
        <Button
          size="lg"
          loading={busy}
          onClick={async () => {
            if (await run(() => auth.confirmEmailChange(token))) setDone(true);
          }}
        >
          Confirm new email
        </Button>
      </div>
    </>
  );
}
