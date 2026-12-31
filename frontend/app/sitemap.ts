import type { MetadataRoute } from "next";
import { footerGroups } from "@/components/marketing/nav";
import { skills } from "@/lib/catalogue";
import { site } from "@/lib/site";

export default function sitemap(): MetadataRoute.Sitemap {
  const paths = new Set([
    "/",
    ...footerGroups.flatMap((g) => g.links.map((l) => l.href)),
    ...skills.map((s) => `/research-skills/${s.id}`),
  ]);
  return [...paths].map((path) => ({ url: new URL(path, site.url).toString() }));
}
