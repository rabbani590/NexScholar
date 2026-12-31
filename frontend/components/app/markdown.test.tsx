// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "./markdown";

describe("Markdown from a model or a document", () => {
  it("never becomes markup", () => {
    const { container } = render(<Markdown text={'<img src=x onerror="alert(1)"> <script>alert(2)</script>'} />);
    expect(container.querySelector("img, script")).toBeNull();
    expect(container.textContent).toContain("<script>");
  });

  it("links only to web addresses", () => {
    render(<Markdown text={"[good](https://doi.org/10.1/x) [bad](javascript:alert(1)) [data](data:text/html,x)"} />);
    const links = screen.getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["https://doi.org/10.1/x"]);
    expect(links[0].getAttribute("rel")).toContain("noopener");
  });

  it("loads no picture from outside, which could tell a stranger that the text was opened", () => {
    const { container } = render(<Markdown text={"![x](https://evil.example/pixel.png)"} />);
    expect(container.querySelector("img")).toBeNull();
  });

  it("starts its headings at the level it is given", () => {
    render(<Markdown top={2} text={"# Report\n\n### Detail"} />);
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Report");
    expect(screen.getByRole("heading", { level: 3 }).textContent).toBe("Detail");
  });
});
