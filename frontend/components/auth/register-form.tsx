"use client";
import * as React from "react";
import Link from "next/link";
import {
  AuthHeading,
  EmailNotice,
  FormError,
  PASSWORD_MIN,
  PasswordInput,
  ProviderButtons,
  linkClasses,
  useSubmit,
} from "@/components/auth/parts";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { auth, type EmailResult } from "@/lib/auth";

export function RegisterForm({ next }: { next: string }) {
  const [email, setEmail] = React.useState("");
  const [role, setRole] = React.useState<"researcher" | "supervisor">("researcher");
  const [result, setResult] = React.useState<EmailResult | null>(null);
  const { busy, error, run } = useSubmit();
  const signInHref = `/login?next=${encodeURIComponent(next)}`;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const r = await run(() =>
      auth.register({
        name: String(data.get("name")),
        email,
        password: String(data.get("password")),
        role,
        accept_terms: true,
      }),
    );
    if (r) setResult(r);
  }

  if (result) {
    return (
      <>
        <AuthHeading title="Confirm your email">
          Open the link in the message to finish creating your account.
        </AuthHeading>
        <div className="grid gap-5">
          <FormError message={error} />
          <EmailNotice result={result} email={email} />
          <Button
            variant="outline"
            loading={busy}
            onClick={async () => {
              const r = await run(() => auth.resendVerification(email));
              if (r) setResult(r);
            }}
          >
            Send it again
          </Button>
          <Button asChild variant="ghost">
            <Link href={signInHref}>Go to sign in</Link>
          </Button>
        </div>
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Create your account">
        Already registered?{" "}
        <Link href={signInHref} className={linkClasses}>
          Sign in
        </Link>
      </AuthHeading>
      <ProviderButtons />
      <form onSubmit={submit} className="grid gap-5">
        <FormError message={error} />
        <Field label="Full name">
          <Input name="name" autoComplete="name" maxLength={200} required />
        </Field>
        <Field label="Email" hint="Your university address is a good choice.">
          <Input
            name="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password" hint={`At least ${PASSWORD_MIN} characters.`}>
          <PasswordInput
            name="password"
            autoComplete="new-password"
            minLength={PASSWORD_MIN}
            maxLength={128}
            required
          />
        </Field>
        <fieldset className="grid gap-3">
          <legend className="mb-3 text-sm font-medium">I am a</legend>
          <RadioGroup
            value={role}
            onValueChange={(v) => setRole(v as typeof role)}
            className="grid-cols-2"
            aria-label="I am a"
          >
            {(
              [
                ["researcher", "Researcher"],
                ["supervisor", "Supervisor"],
              ] as const
            ).map(([value, label]) => (
              <Label
                key={value}
                className="h-12 rounded-md border border-input bg-card px-3 has-data-[state=checked]:border-primary has-data-[state=checked]:bg-accent"
              >
                <RadioGroupItem value={value} />
                {label}
              </Label>
            ))}
          </RadioGroup>
        </fieldset>
        <div className="flex items-start gap-3">
          <Checkbox id="terms" name="terms" required className="mt-0.5" />
          <label htmlFor="terms" className="text-sm">
            I accept the{" "}
            <Link href="/terms" target="_blank" className={linkClasses}>
              Terms and Conditions
            </Link>{" "}
            and have read the{" "}
            <Link href="/privacy" target="_blank" className={linkClasses}>
              Privacy Policy
            </Link>
            .
          </label>
        </div>
        <Button type="submit" size="lg" loading={busy}>
          Create account
        </Button>
      </form>
    </>
  );
}
