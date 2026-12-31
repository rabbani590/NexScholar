// @vitest-environment jsdom
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { problem, serve } from "@/test/server";
import { AiOptions, ExportMenu, Figures, JobStatus, useAiChoice } from "./research";

afterEach(() => vi.useRealTimers());

function Choice() {
  const choice = useAiChoice();
  return (
    <>
      <AiOptions choice={choice} label="Let Claude read the papers" />
      <output>{choice.ready ? "ready" : "waits"}</output>
    </>
  );
}

it("sends nothing to Claude until the reader turns it on and agrees", async () => {
  render(<Choice />);
  const [on] = screen.getAllByRole("checkbox") as HTMLInputElement[];
  expect(on.checked).toBe(false);
  await userEvent.click(on);
  expect(screen.getByText("waits")).toBeTruthy();
  await userEvent.click(screen.getByLabelText(/I agree that the text needed/));
  expect(screen.getByText("ready")).toBeTruthy();
});

it("asks the reader to approve figures that a suggestion changes", async () => {
  const approve = vi.fn();
  render(
    <Figures changes={{ removed: ["41"], added: ["14"], reordered: false }} approved={false} onChange={approve} />,
  );
  expect(screen.getByText("No longer there: 41")).toBeTruthy();
  expect(screen.getByText("New: 14")).toBeTruthy();
  await userEvent.click(screen.getByRole("checkbox"));
  expect(approve).toHaveBeenCalledWith(true);
});

describe("ExportMenu", () => {
  const menu = (
    <ExportMenu
      path="/graphs/1/export"
      name="knowledge-graph"
      formats={[
        { value: "html", label: "Web page" },
        { value: "csv", label: "CSV" },
      ]}
    />
  );
  it("asks for the chosen format", async () => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const saved = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const calls = serve(() => ({ body: {} }));
    render(menu);
    await userEvent.click(screen.getByRole("button", { name: "Export" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "CSV" }));
    await vi.waitFor(() => expect(saved).toHaveBeenCalled());
    expect(calls[0].path).toBe("/graphs/1/export?format=csv");
    expect((saved.mock.contexts[0] as HTMLAnchorElement).download).toBe("knowledge-graph.zip");
    saved.mockRestore();
  });

  it("says why an export failed", async () => {
    serve(() => problem(500, "The report could not be made."));
    render(menu);
    await userEvent.click(screen.getByRole("button", { name: "Export" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Web page" }));
    expect((await screen.findByRole("alert")).textContent).toContain("The report could not be made.");
  });
});

describe("JobStatus", () => {
  const job = {
    id: "1",
    status: "running",
    done: 2,
    total: 6,
    step: "Reading.",
    cost_usd: 0.02,
    max_cost_usd: 5,
    error: null,
  };
  it("looks again while work runs, and stops when it is done", () => {
    vi.useFakeTimers();
    const reload = vi.fn();
    const { rerender } = render(<JobStatus job={job} reload={reload} />);
    expect(screen.getByText(/2 of 6/)).toBeTruthy();
    act(() => void vi.advanceTimersByTime(5000));
    expect(reload).toHaveBeenCalledTimes(2);
    rerender(<JobStatus job={{ ...job, status: "done" }} reload={reload} />);
    act(() => void vi.advanceTimersByTime(10_000));
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it("gives the reason when work fails", () => {
    render(
      <JobStatus
        job={{ ...job, status: "failed", error: { code: "cost", message: "The cost limit was reached." } }}
        reload={() => {}}
      />,
    );
    expect(screen.getByRole("alert").textContent).toContain("The cost limit was reached.");
  });
});
