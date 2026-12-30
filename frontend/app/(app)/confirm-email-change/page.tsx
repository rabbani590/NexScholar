"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { api, useAction } from "@/components/app/client";
import { Button, Card, ErrorNote, LinkButton, Notice, PageHeader, Skeleton } from "@/components/app/kit";

/** Opened from the link in the email. A click is needed, so that a mail scanner opening the link changes nothing. */
function ConfirmChange() {
  const token = useSearchParams().get("token");
  const go = useAction(async () => { await api.post("/auth/confirm-email-change", { token }); window.location.replace("/login"); });
  return <><PageHeader title="Change your email address" /><div className="max-w-xl">{token ? <Card><p className="mb-5 text-sm leading-relaxed">Confirm to use this address from now on. You are then signed out everywhere, and you sign in again with the new address.</p><ErrorNote error={go.error} /><Button className="mt-4" pending={go.pending} onClick={() => go.run()}>Confirm new address</Button></Card> : <Notice tone="warn" title="This link is incomplete" action={<LinkButton href="/account" size="sm">Account settings</LinkButton>}>Open the whole link from the email, or ask for a new one.</Notice>}</div></>;
}
export default function Page() { return <Suspense fallback={<Skeleton />}><ConfirmChange /></Suspense>; }
