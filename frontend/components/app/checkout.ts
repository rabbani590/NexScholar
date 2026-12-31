/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { api, ApiError } from "./client";

declare global {
  interface Window {
    Razorpay?: new (o: Record<string, unknown>) => { open: () => void; on: (e: string, f: (r: any) => void) => void };
  }
}

function loadRazorpay(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((ok, fail) => {
    const s = Object.assign(document.createElement("script"), {
      src: "https://checkout.razorpay.com/v1/checkout.js",
      async: true,
    });
    s.onload = () => ok();
    s.onerror = () => {
      s.remove();
      fail(
        new ApiError(
          0,
          "checkout",
          "The payment window could not load. Check your connection or ad blocker, then try again.",
        ),
      );
    };
    document.head.append(s);
  });
}

export type SubscriptionState = {
  premium: boolean;
  source: "personal" | "institution" | null;
  subscription: any | null;
  plan: any | null;
  ai_budget_usd: number;
};

/** Starts a payment. The server sets the price and asks the provider whether it was paid; the browser never decides that. */
export async function checkout(
  planCode: string,
  provider: string | undefined,
  me: { name: string; email: string },
): Promise<SubscriptionState | "closed" | "redirect"> {
  const c = await api.post("/billing/checkout", { plan_code: planCode, provider: provider || null });
  if (c.checkout.redirect_url) {
    window.location.assign(c.checkout.redirect_url);
    return "redirect";
  }
  await loadRazorpay();
  return new Promise((resolve, reject) => {
    new window.Razorpay!({
      name: "NexScholar",
      prefill: { name: me.name, email: me.email },
      theme: { color: getComputedStyle(document.documentElement).getPropertyValue("--primary").trim() },
      ...c.checkout,
      modal: { ondismiss: () => resolve("closed") },
      handler: (p: any) => {
        api
          .post<SubscriptionState>("/billing/verify", {
            subscription_id: c.subscription_id,
            razorpay_payment_id: p.razorpay_payment_id,
            razorpay_signature: p.razorpay_signature,
          })
          .then(resolve, reject);
      },
    }).open();
  });
}

/** A payment can take a moment to be confirmed, so ask for up to a minute. */
export async function waitForPremium(first: SubscriptionState): Promise<SubscriptionState> {
  let s = first;
  for (let i = 0; i < 12 && !s.premium; i++) {
    await new Promise((r) => setTimeout(r, 5000));
    s = await api.get<SubscriptionState>("/billing/subscription");
  }
  return s;
}
