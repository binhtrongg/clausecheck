// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LoginErrorBanner } from "./LoginErrorBanner";

afterEach(() => window.history.replaceState(null, "", "/"));

describe("LoginErrorBanner", () => {
  it("shows the message for ?login_error=state and removes it from the URL", () => {
    window.history.replaceState(null, "", "/?login_error=state");
    render(<LoginErrorBanner />);
    expect(screen.getByRole("alert")).toHaveTextContent("Phiên đăng nhập");
    expect(window.location.search).toBe("");
  });

  it("shows the provider message", () => {
    window.history.replaceState(null, "", "/?login_error=provider");
    render(<LoginErrorBanner />);
    expect(screen.getByRole("alert")).toHaveTextContent("Google không cho phép");
  });

  it("renders nothing without the parameter", () => {
    const { container } = render(<LoginErrorBanner />);
    expect(container).toBeEmptyDOMElement();
  });
});
