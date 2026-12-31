// @vitest-environment jsdom
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { problem, serve } from "@/test/server";
import { Shell } from "./shell";

const nav = vi.hoisted(() => ({ path: "/dashboard", replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path, useRouter: () => nav }));

const me = { id: "1", name: "Asha Student", email: "asha@example.org", role: "researcher", premium: true };
const page = (text: string) => (
  <Shell>
    <h1>{text}</h1>
  </Shell>
);
beforeEach(() => {
  nav.path = "/dashboard";
  vi.clearAllMocks();
});

describe("Shell", () => {
  it("survives moving from page to page", async () => {
    // An effect that returned what scrollIntoView returns once crashed here: React called the promise as a cleanup.
    serve(() => ({ body: me }));
    const { rerender, unmount } = render(page("Dashboard"));
    await screen.findByText("Asha Student");
    for (const path of ["/projects", "/graph", "/health/1"]) {
      nav.path = path;
      rerender(page(path));
      expect(screen.getByRole("heading", { name: path })).toBeTruthy();
    }
    expect(document.querySelector("nav [aria-current=page]")?.textContent).toBe("Research Health");
    unmount();
  });

  it.each([
    ["researcher", false],
    ["supervisor", false],
    ["admin", true],
  ])("shows Administration to the role %s: %s", async (role, seen) => {
    serve(() => ({ body: { ...me, role } }));
    render(page("Dashboard"));
    await screen.findByText("Asha Student");
    expect(!!screen.queryByRole("link", { name: "Administration" })).toBe(seen);
  });

  it("sends a signed-out reader to sign in, and back afterwards", async () => {
    nav.path = "/thesis/7";
    serve(() => problem(401, "Please sign in.", "not_authenticated"));
    render(page("Secret"));
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/login?next=%2Fthesis%2F7"));
    expect(screen.queryByText("Secret")).toBeNull();
  });

  it("offers another try when the account cannot be read", async () => {
    serve(() => problem(503, "The service is starting."));
    render(page("Dashboard"));
    expect((await screen.findByRole("alert")).textContent).toContain("The service is starting.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
    expect(nav.replace).not.toHaveBeenCalled();
  });
});
