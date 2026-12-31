import type { MetadataRoute } from "next";
import { site } from "@/lib/site";

const signedIn = [
  "/dashboard",
  "/assistant",
  "/skills",
  "/projects",
  "/documents",
  "/literature$",
  "/literature/",
  "/statistics",
  "/thesis$",
  "/thesis/",
  "/supervisor",
  "/account",
  "/subscription",
  "/usage",
  "/institution",
  "/admin",
  "/api/",
];

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: signedIn },
    sitemap: new URL("/sitemap.xml", site.url).toString(),
  };
}
