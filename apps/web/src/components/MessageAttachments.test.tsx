// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { TurnAttachment } from "../chat/turns";
import { MessageAttachments } from "./MessageAttachments";

const IMAGE: TurnAttachment = {
  key: "a", filename: "anh.png", mimeType: "image/png", size: 2048, previewUrl: "blob:img",
};
const PDF: TurnAttachment = {
  key: "b", filename: "hop-dong.pdf", mimeType: "application/pdf", size: 1536, previewUrl: "blob:pdf",
};

describe("MessageAttachments", () => {
  it("shows nothing for a message without files", () => {
    const { container } = render(<MessageAttachments attachments={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows a PDF as a card with its name and size that opens in a new tab", () => {
    render(<MessageAttachments attachments={[PDF]} />);
    const link = screen.getByRole("link", { name: /hop-dong\.pdf/ });
    expect(link).toHaveAttribute("href", "blob:pdf");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveTextContent("1,5 KB");
  });

  it("shows an image and a PDF side by side in one list", () => {
    render(<MessageAttachments attachments={[IMAGE, PDF]} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Xem ảnh anh.png" })).toBeVisible();
    expect(screen.getByRole("link", { name: /hop-dong\.pdf/ })).toBeVisible();
  });

  it("wraps on a narrow screen instead of overflowing", () => {
    render(<MessageAttachments attachments={[IMAGE, PDF]} />);
    expect(screen.getByRole("list", { name: "Tệp đính kèm" })).toHaveClass("flex-wrap");
  });

  it("shows only an icon card and a note for a file that is no longer kept", () => {
    render(<MessageAttachments attachments={[{ ...PDF, previewUrl: null }]} />);
    expect(screen.getByText("hop-dong.pdf")).toBeVisible();
    expect(screen.getByText("file không còn lưu")).toBeVisible();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("opens an image in a lightbox, closes it with Esc and returns the focus", async () => {
    render(<MessageAttachments attachments={[IMAGE]} />);
    const trigger = screen.getByRole("button", { name: "Xem ảnh anh.png" });
    await userEvent.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "anh.png" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByRole("button", { name: "Đóng ảnh" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("keeps the focus inside the lightbox when Tab is pressed", async () => {
    render(<MessageAttachments attachments={[IMAGE]} />);
    await userEvent.click(screen.getByRole("button", { name: "Xem ảnh anh.png" }));
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "Đóng ảnh" })).toHaveFocus();
  });

  it("closes the lightbox with its close button", async () => {
    render(<MessageAttachments attachments={[IMAGE]} />);
    await userEvent.click(screen.getByRole("button", { name: "Xem ảnh anh.png" }));
    await userEvent.click(screen.getByRole("button", { name: "Đóng ảnh" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
