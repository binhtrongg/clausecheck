// @vitest-environment jsdom
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Me } from "../api/types";
import { renderApp } from "../testSupport/renderApp";
import {
  chatStream,
  GUEST,
  jsonResponse,
  NOTICE,
  noContent,
  requestsTo,
  stubApi,
} from "../testSupport/mockApi";

const asked = (version: string): Me => ({
  ...GUEST,
  consent: { notice: { ...NOTICE, version }, accepted: false },
});
const agreed: Me = { ...GUEST, consent: { notice: NOTICE, accepted: true } };

/** /api/me answers with whatever `state.me` is at that moment. */
function stubConsent(first: Me) {
  const state = { me: first };
  const fetchMock = stubApi({
    "GET /api/me": (init, url) => jsonResponse(state.me)(init, url),
    "POST /api/consent": (init, url) => {
      state.me = agreed;
      return noContent(init, url);
    },
    "POST /api/chat": chatStream("answer"),
  });
  return { state, fetchMock };
}

const composer = () => screen.getByLabelText("Câu hỏi về luật lao động");
const sendButton = () => screen.getByRole("button", { name: "Gửi" });

describe("data consent", () => {
  it("shows the notice with its policy link and sends the shown version", async () => {
    const { fetchMock } = stubConsent(asked("v1"));
    const user = userEvent.setup();
    await renderApp();

    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(NOTICE.text);
    expect(screen.getByRole("link", { name: "Chính sách dữ liệu" })).toHaveAttribute(
      "href",
      NOTICE.policy_url,
    );
    await user.click(screen.getByRole("button", { name: "Đồng ý" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    const [[, init]] = requestsTo(fetchMock, "POST /api/consent");
    expect(init?.body).toBe(JSON.stringify({ notice_version: "v1" }));
  });

  it("leaves a caller who declines able to read but not to send", async () => {
    const { fetchMock } = stubConsent(asked("v1"));
    const user = userEvent.setup();
    await renderApp();

    await user.click(await screen.findByRole("button", { name: "Không đồng ý" }));
    await user.type(composer(), "Thử việc bao lâu?{Enter}");

    expect(screen.getByText(/chế độ chỉ xem/)).toBeVisible();
    expect(sendButton()).toBeDisabled();
    expect(requestsTo(fetchMock, "POST /api/chat")).toHaveLength(0);
    expect(requestsTo(fetchMock, "POST /api/consent")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Xem lại thông báo" }));
    expect(screen.getByRole("alertdialog")).toBeVisible();
  });

  it("asks again when the server refuses a send for a newer notice", async () => {
    const { state } = stubConsent(agreed);
    stubApi({
      "GET /api/me": (init, url) => jsonResponse(state.me)(init, url),
      "POST /api/chat": () => {
        state.me = asked("v2");
        return Response.json({ code: "consent_required", request_id: "r" }, { status: 403 });
      },
    });
    const user = userEvent.setup();
    await renderApp();

    await user.type(composer(), "Thử việc bao lâu?");
    await waitFor(() => expect(sendButton()).toBeEnabled());
    await user.click(sendButton());

    expect(await screen.findByRole("alertdialog")).toBeVisible();
  });
});
