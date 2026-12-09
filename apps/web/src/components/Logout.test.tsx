// @vitest-environment jsdom
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "../testSupport/renderApp";
import { GUEST, jsonResponse, noContent, stubApi, USER } from "../testSupport/mockApi";

afterEach(() => vi.unstubAllGlobals());

describe("logout", () => {
  it("returns to a guest session and clears the typed text without reloading the page", async () => {
    let signedIn = true;
    stubApi({
      "GET /api/me": (...args) => jsonResponse(signedIn ? USER : GUEST)(...args),
      "POST /api/auth/logout": (...args) => {
        signedIn = false;
        return noContent(...args);
      },
    });
    await renderApp();
    await userEvent.type(await screen.findByRole("textbox"), "một câu hỏi dở dang");
    await userEvent.click(await screen.findByRole("button", { name: "Đăng xuất" }));

    expect(await screen.findByText(/Còn 5 lượt hỏi hôm nay/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Đăng xuất" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox")).toHaveValue("");
  });
});
