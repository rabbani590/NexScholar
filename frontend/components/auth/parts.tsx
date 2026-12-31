"use client";
import * as React from "react";
import { CircleAlert, CircleCheck, Eye, EyeOff, TriangleAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { API_BASE, ApiError } from "@/lib/api";
import { auth, type EmailResult, type Providers } from "@/lib/auth";

export const PASSWORD_MIN = 10;
export const linkClasses = "font-medium text-link underline underline-offset-4";

export function AuthHeading({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-8">
      <h1 className="font-heading text-3xl font-bold tracking-tight">{title}</h1>
      {children ? <p className="mt-2 text-muted-foreground">{children}</p> : null}
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  return message ? (
    <Alert variant="destructive">
      <CircleAlert aria-hidden />
      <AlertDescription className="text-foreground">{message}</AlertDescription>
    </Alert>
  ) : null;
}

export const messageOf = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

/** Runs one request at a time and keeps its error. Returns undefined when the request failed. */
export function useSubmit() {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [code, setCode] = React.useState<string | null>(null);
  async function run<T>(work: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    setCode(null);
    try {
      return await work();
    } catch (e) {
      setError(messageOf(e));
      setCode(e instanceof ApiError ? e.code : null);
      return undefined;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, code, run, setError };
}

export function PasswordInput(props: Omit<React.ComponentProps<typeof Input>, "type">) {
  const [shown, setShown] = React.useState(false);
  return (
    <div className="relative">
      <Input {...props} type={shown ? "text" : "password"} className="pr-11" />
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className="absolute top-1 right-1"
        aria-pressed={shown}
        aria-label="Show password"
        onClick={() => setShown(!shown)}
      >
        {shown ? <EyeOff /> : <Eye />}
      </Button>
    </div>
  );
}

/** Says truthfully whether a message went out. The wording never reveals whether an address has an account. */
export function EmailNotice({ result, email }: { result: EmailResult; email: string }) {
  if (result.email_delivery === "not_configured" || result.email_delivery === "failed") {
    return (
      <Alert variant="warning">
        <TriangleAlert aria-hidden />
        <AlertTitle>No email was sent</AlertTitle>
        <AlertDescription>
          {result.email_delivery === "failed"
            ? "The message could not be delivered to the mail service. Try again in a few minutes."
            : "This server has no email service set up yet. Ask its administrator for help."}
        </AlertDescription>
      </Alert>
    );
  }
  return (
    <Alert variant="success">
      <CircleCheck aria-hidden />
      <AlertTitle>Check your inbox</AlertTitle>
      <AlertDescription>
        {result.message} The address is <strong className="break-all text-foreground">{email}</strong>. Look in the spam
        folder too.
      </AlertDescription>
    </Alert>
  );
}

function GoogleIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path
        fill="#4285F4"
        d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5a5.5 5.5 0 0 1-2.4 3.6v3h3.9c2.2-2.1 3.5-5.2 3.5-8.8z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.200 0 6-1.100 8-2.900l-3.900-3c-1.100.7-2.500 1.200-4.100 1.200-3.100 0-5.800-2.100-6.700-5H1.300v3.100A12 12 0 0 0 12 24z"
      />
      <path fill="#FBBC05" d="M5.300 14.300a7.200 7.200 0 0 1 0-4.600V6.600H1.300a12 12 0 0 0 0 10.800l4-3.100z" />
      <path
        fill="#EA4335"
        d="M12 4.800c1.800 0 3.300.6 4.600 1.800l3.400-3.400A12 12 0 0 0 1.300 6.600l4 3.100c.9-2.900 3.600-4.900 6.700-4.900z"
      />
    </svg>
  );
}

/** Shows only the sign-in services that this server has been set up with. */
export function ProviderButtons() {
  const [providers, setProviders] = React.useState<Providers | null>(null);
  React.useEffect(() => {
    let active = true;
    auth.providers().then(
      (p) => active && setProviders(p),
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, []);
  if (!providers?.google && !providers?.claude) return null;
  return (
    <div className="mb-6 grid gap-3">
      {providers.google ? (
        <Button asChild variant="outline" size="lg">
          <a href={`${API_BASE}/auth/google/start`}>
            <GoogleIcon />
            Continue with Google
          </a>
        </Button>
      ) : null}
      {providers.claude ? (
        <>
          <Button asChild variant="outline" size="lg">
            <a href={`${API_BASE}/auth/claude/start`}>Continue with Claude</a>
          </Button>
          <p className="text-sm text-muted-foreground">
            This only confirms who you are. A Claude plan does not pay for NexScholar.
          </p>
        </>
      ) : null}
      <div className="mt-3 flex items-center gap-3 text-sm text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
        or use your email
      </div>
    </div>
  );
}
