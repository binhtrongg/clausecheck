// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LoginErrorBanner } from "./LoginErrorBanner";

describe("LoginErrorBanner", () => {
  it("shows the session message", () => {
    render(<LoginErrorBanner error="state" onDismiss={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Phiên đăng nhập");
  });

  it("shows the provider message", () => {
    render(<LoginErrorBanner error="provider" onDismiss={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Google không cho phép");
  });

  it("renders nothing without an error", () => {
    const { container } = render(<LoginErrorBanner error={null} onDismiss={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
