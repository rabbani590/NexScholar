// @vitest-environment jsdom
import { useState } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { Card, Confirm, Input, Load, Modal, PageHeader, Pager, show, Table, Tabs } from "./kit";

const request = <T,>(q: Partial<{ data: T; error: ApiError; loading: boolean; reload: () => void }>) => ({
  data: undefined as T | undefined,
  error: null as ApiError | null,
  loading: false,
  reload: () => {},
  ...q,
});
const down = new ApiError(500, "internal", "The server is down.");
const page = { href: "/health", label: "Research Health" };

describe("Load", () => {
  it("keeps a heading and the way back while a page loads", () => {
    render(
      <Load page={page} q={request({ loading: true })}>
        {() => "content"}
      </Load>,
    );
    expect(screen.getByRole("heading", { level: 1 })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Research Health" }).getAttribute("href")).toBe("/health");
    expect(screen.getByRole("status", { name: "Loading" })).toBeTruthy();
  });

  it("says what failed and tries again", async () => {
    const reload = vi.fn();
    render(
      <Load page={page} q={request({ error: down, reload })}>
        {() => "content"}
      </Load>,
    );
    expect(screen.getByRole("alert").textContent).toContain("The server is down.");
    expect(screen.getByRole("link", { name: "Research Health" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(reload).toHaveBeenCalledOnce();
  });

  it("does not offer to repeat a request for something that is gone", () => {
    render(
      <Load page={page} q={request({ error: new ApiError(404, "not_found", "Not found.") })}>
        {() => "content"}
      </Load>,
    );
    expect(screen.getByRole("heading", { name: "Not found" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(screen.getByRole("link", { name: "Go back" })).toBeTruthy();
  });

  it("keeps what it has when a refresh fails, and says so", () => {
    render(<Load q={request({ data: "old text", error: down })}>{(d) => <p>{d}</p>}</Load>);
    expect(screen.getByText("old text")).toBeTruthy();
    expect(screen.getByText("This may be out of date")).toBeTruthy();
  });

  it.each([[[]], [{ items: [], total: 0 }]])("shows the empty text for %j", (data) => {
    render(
      <Load q={request<unknown>({ data })} empty="Nothing yet">
        {() => "content"}
      </Load>,
    );
    expect(screen.getByText("Nothing yet")).toBeTruthy();
  });
});

describe("Modal", () => {
  it("starts on the first field and not on Close", () => {
    render(
      <Modal open title="New project" onClose={() => {}}>
        <Input aria-label="Title" />
      </Modal>,
    );
    expect(document.activeElement).toBe(screen.getByLabelText("Title"));
  });
});

describe("Confirm", () => {
  const ask = (onConfirm: () => Promise<unknown>) =>
    render(<Confirm label="Delete" title="Delete this graph?" body="The papers are kept." onConfirm={onConfirm} />);

  it("asks first, and starts on the safe answer", async () => {
    const go = vi.fn(async () => {});
    ask(go);
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByText("The papers are kept.")).toBeTruthy();
    expect(document.activeElement?.textContent).toBe("Keep it");
    await userEvent.keyboard("{Enter}");
    expect(go).not.toHaveBeenCalled();
    expect(screen.queryByText("The papers are kept.")).toBeNull();
  });

  it("stays open and says why when the action fails", async () => {
    ask(() => Promise.reject(down));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Delete" }).at(-1)!);
    expect((await screen.findByRole("alert")).textContent).toContain("The server is down.");
    expect(screen.getByText("The papers are kept.")).toBeTruthy();
  });

  it("closes once the action is done", async () => {
    ask(async () => {});
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Delete" }).at(-1)!);
    await waitFor(() => expect(screen.queryByText("The papers are kept.")).toBeNull());
  });
});

describe("Tabs", () => {
  function Three() {
    const [tab, setTab] = useState("a");
    return <Tabs value={tab} onChange={setTab} tabs={["a", "b", "c"].map((id) => ({ id, label: `Tab ${id}` }))} />;
  }
  it("moves with the arrow keys, Home and End, and goes round at the ends", async () => {
    render(<Three />);
    const chosen = () => screen.getByRole("tab", { selected: true }).textContent;
    await userEvent.click(screen.getByRole("tab", { name: "Tab a" }));
    for (const [key, name] of [
      ["ArrowRight", "Tab b"],
      ["End", "Tab c"],
      ["ArrowRight", "Tab a"],
      ["ArrowLeft", "Tab c"],
      ["Home", "Tab a"],
    ]) {
      await userEvent.keyboard(`{${key}}`);
      expect(chosen()).toBe(name);
      expect(document.activeElement?.textContent).toBe(name);
    }
  });
});

describe("small parts", () => {
  it("names the browser tab after the page and its area", () => {
    render(<PageHeader title="Remote work" back={{ href: "/graph", label: "Research Knowledge Graph" }} />);
    expect(document.title).toBe("Remote work, Research Knowledge Graph | NexScholar");
  });

  it("gives a column of buttons a name for screen readers", () => {
    render(<Table columns={[{ key: "x", label: "" }]} rows={[{ id: "1", x: "Repeat" }]} />);
    expect(screen.getByRole("columnheader").textContent).toBe("Actions");
  });

  it("pages forward and back within the total", async () => {
    const go = vi.fn();
    render(<Pager total={45} limit={20} offset={20} onChange={go} />);
    expect(screen.getByText("21 to 40 of 45")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    await userEvent.click(screen.getByRole("button", { name: "Previous page" }));
    expect(go.mock.calls).toEqual([[40], [0]]);
  });

  it("marks a card whose content runs to the edge, so that messages in it keep their distance", () => {
    const { container } = render(<Card flush>rows</Card>);
    expect(container.querySelector("section")?.hasAttribute("data-flush")).toBe(true);
  });

  it.each([
    [null, "—"],
    [false, "No"],
    [0.0004, "4.00e-4"],
    [["a", "b"], "a, b"],
    [{ p: 0.03 }, "p: 0.03"],
  ])("shows %j as %s", (value, text) => {
    expect(show(value)).toBe(text);
  });
});
