// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Spinner } from "./spinner";

// The stylesheet is not loaded here; what matters is which utility classes are applied. The
// real animation, with and without "reduce motion", is checked in e2e/spinner.spec.ts.
describe("Spinner", () => {
  it("turns the ring with the spin animation unless motion is reduced", () => {
    const { container } = render(<Spinner />);
    const ring = container.querySelector("[data-spinner] svg");
    expect(ring).toHaveClass("animate-spin", "motion-reduce:animate-none", "motion-reduce:hidden");
  });

  it("has three still dots that only show when motion is reduced", () => {
    const { container } = render(<Spinner />);
    const dots = container.querySelector("[data-spinner-still]");
    expect(dots).toHaveClass("hidden", "motion-reduce:inline-flex");
    expect(dots?.children).toHaveLength(3);
  });

  it("is hidden from assistive technology: the text beside it says what is happening", () => {
    const { container } = render(<Spinner />);
    expect(container.querySelector("[data-spinner]")).toHaveAttribute("aria-hidden", "true");
  });
});
