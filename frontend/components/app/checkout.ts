"use client";
import { type AnswerOf, api, ApiError, type BodyOf } from "./client";

declare global {
  interface Window {
    Cashfree?: (o: { mode: string }) => {
      subscriptionsCheckout: (o: {
        subsSessionId: string;
        redirectTarget: "_self";
      }) => Promise<{ error?: { message?: string } } | undefined>;
    };
    Razorpay?: new (o: Record<string, unknown>) => { open: () => void; on: (e: string, f: () => void) => void };
  }
}

const SCRIPTS = {
  Cashfree: "https://sdk.cashfree.com/js/v3/cashfree.js",
  Razorpay: "https://checkout.razorpay.com/v1/checkout.js",
};

function load(name: keyof typeof SCRIPTS): Promise<void> {
  if (window[name]) return Promise.resolve();
  return new Promise((ok, fail) => {
    const s = Object.assign(document.createElement("script"), {
      src: SCRIPTS[name],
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

export type Provider = NonNullable<BodyOf<"/billing/checkout", "post">["provider"]>;
export type SubscriptionState = AnswerOf<"/billing/subscription">;
type Paid = { razorpay_payment_id: string; razorpay_signature: string };

/** Starts a payment. The server sets the price and asks the provider whether it was paid; the browser never decides that. */
export async function checkout(
  planCode: string,
  provider: string | undefined,
  me: { name: string; email: string },
  phone?: string,
): Promise<SubscriptionState | "closed" | "redirect"> {
  const c = await api.post("/billing/checkout", {
    plan_code: planCode,
    provider: (provider || null) as Provider | null,
    phone: provider === "cashfree" ? (phone ?? "").replace(/[\s()-]/g, "") : null,
  });
  if (typeof c.checkout.redirect_url === "string") {
    window.location.assign(c.checkout.redirect_url);
    return "redirect";
  }
  const session = c.checkout.cashfree_session_id;
  if (typeof session === "string") {
    await load("Cashfree");
    const done = await window.Cashfree!({ mode: String(c.checkout.mode) }).subscriptionsCheckout({
      subsSessionId: session,
      redirectTarget: "_self",
    });
    if (done?.error)
      throw new ApiError(0, "checkout", done.error.message || "Cashfree could not open the payment page.");
    return "redirect"; // Cashfree sends the person to /billing/return afterwards
  }
  await load("Razorpay");
  return new Promise((resolve, reject) => {
    new window.Razorpay!({
      name: "NexScholar",
      prefill: { name: me.name, email: me.email },
      theme: { color: getComputedStyle(document.documentElement).getPropertyValue("--primary").trim() },
      ...c.checkout,
      modal: { ondismiss: () => resolve("closed") },
      handler: (p: Paid) => {
        api
          .post("/billing/verify", {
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
    s = await api.get("/billing/subscription");
  }
  return s;
}
