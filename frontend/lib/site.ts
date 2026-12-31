export const site = {
  name: "NexScholar",
  tagline: "Research Beyond Limits.",
  support: "Your Intelligent Research Partner.",
  description:
    "Discover research gaps, analyse academic literature, design methodologies, interpret data and develop your thesis with an integrated AI-powered research intelligence platform.",
  url: process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000",
  contactEmail: process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "",
  // Payment companies ask for these two on the contact page.
  contactPhone: process.env.NEXT_PUBLIC_CONTACT_PHONE ?? "",
  legalName: process.env.NEXT_PUBLIC_LEGAL_NAME ?? "",
  premiumPriceUsd: 150,
} as const;
