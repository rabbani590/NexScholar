"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/components/app/client";
import { ErrorNote, LinkButton, Notice, PageHeader, Skeleton } from "@/components/app/kit";
import { useMe } from "@/components/app/session";
import { waitForPremium, type SubscriptionState } from "@/components/app/checkout";

function Return() {
  const sp = useSearchParams(),
    { reload } = useMe(),
    once = useRef(false);
  const [state, setState] = useState<"checking" | "paid" | "waiting">("checking"),
    [err, setErr] = useState<ApiError | null>(null);
  const sub = sp.get("subscription_id"),
    sid = sp.get("session_id");
  useEffect(() => {
    if (once.current || !sub || !sid) return;
    once.current = true;
    api
      .post<SubscriptionState>("/billing/verify", { subscription_id: sub, session_id: sid })
      .then(waitForPremium)
      .then((s) => {
        setState(s.premium ? "paid" : "waiting");
        reload();
      }, setErr);
  }, [sub, sid, reload]);
  return (
    <>
      <PageHeader title="Payment" />
      <div className="max-w-xl space-y-5">
        {!sub || !sid ? (
          <Notice tone="warn">
            This page is missing its payment details. Your subscription page shows whether a payment went through.
          </Notice>
        ) : err ? (
          <ErrorNote error={err} />
        ) : state === "checking" ? (
          <Notice>Confirming your payment with the provider. Keep this page open.</Notice>
        ) : state === "paid" ? (
          <Notice tone="good" title="Payment confirmed">
            Premium is active on your account.
          </Notice>
        ) : (
          <Notice tone="warn" title="Not confirmed yet">
            The provider has not confirmed this payment. It can take a few minutes, and Premium turns on by itself once
            it does.
          </Notice>
        )}
        <div className="flex gap-2">
          {state === "paid" && <LinkButton href="/dashboard">Go to your dashboard</LinkButton>}
          <LinkButton href="/subscription" variant="outline">
            View subscription
          </LinkButton>
        </div>
      </div>
    </>
  );
}
export default function Page() {
  return (
    <Suspense fallback={<Skeleton />}>
      <Return />
    </Suspense>
  );
}
