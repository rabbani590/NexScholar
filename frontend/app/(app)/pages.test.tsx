// @vitest-environment jsdom
import { act, render, screen } from "@testing-library/react";
import { Suspense } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { problem, serve } from "@/test/server";
import { SessionContext, type Me } from "@/components/app/session";

vi.mock("next/navigation", () => {
  const router = { push: vi.fn(), replace: vi.fn(), refresh: vi.fn(), back: vi.fn() };
  const search = new URLSearchParams();
  return {
    useRouter: () => router,
    usePathname: () => "/",
    useSearchParams: () => search,
    useParams: () => ({ id: "7", projectId: "7" }),
    redirect: vi.fn(),
  };
});

const me: Me = {
  id: "1",
  email: "asha@example.org",
  name: "Asha Student",
  role: "admin",
  is_super_admin: true,
  email_verified: true,
  mfa_enabled: true,
  institution_id: null,
  affiliation: null,
  preferences: {},
  created_at: "2026-01-01T00:00:00Z",
  has_password: true,
  premium: true,
  supervised_projects: 0,
  pending_supervisor_invitations: 0,
};
type Page = React.ComponentType<{ params: Promise<Record<string, string>> }>;
const pages = import.meta.glob<{ default: Page }>("./**/page.tsx");
const names = Object.keys(pages).sort();

async function open(name: string) {
  const { default: View } = await pages[name]();
  await act(async () => {
    render(
      <SessionContext.Provider value={{ me, reload: () => {} }}>
        <Suspense fallback="waiting">
          <View params={Promise.resolve({ id: "7", projectId: "7" })} />
        </Suspense>
      </SessionContext.Provider>,
    );
  });
}

// A page that throws fails its test, because nothing here catches it.
describe("every workspace page", () => {
  beforeEach(() => {
    document.title = "";
  });

  it("is in this test", () => expect(names.length).toBeGreaterThan(40));

  it.each(names)("%s keeps its heading and says so when the server fails", async (name) => {
    const calls = serve(() => problem(500, "The server is down."));
    await open(name);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(document.title).toMatch(/^.+ \| NexScholar$/);
    // The literature search asks only for the names of projects before a search, so there it has nothing to report.
    if (calls.length && !name.includes("literature"))
      expect(screen.getAllByText("The server is down.").length).toBeGreaterThan(0);
  });

  it.each(names)("%s has a heading while it waits", async (name) => {
    serve(() => null);
    await open(name);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });
});
