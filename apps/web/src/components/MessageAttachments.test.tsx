// @vitest-environment jsdom
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { TurnAttachment } from "../chat/turns";
import { MessageAttachments } from "./MessageAttachments";

const IMAGE: TurnAttachment = {
  key: "a", filename: "anh.png", kind: "image", size: 2048, previewUrl: "blob:img", expired: false,
};
const PDF: TurnAttachment = {
  key: "b", filename: "hop-dong.pdf", kind: "pdf", size: 1536, previewUrl: "blob:pdf", expired: false,
};
/** What a message loaded from the API gives: no blob. */
const STORED: TurnAttachment = { ...PDF, key: "c", previewUrl: null };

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

  it("shows a stored file that is still available as icon, name and size, with no note", () => {
    render(<MessageAttachments attachments={[STORED]} />);
    expect(screen.getByText("hop-dong.pdf")).toBeVisible();
    expect(screen.getByText("1,5 KB")).toBeVisible();
    expect(screen.queryByText("file không còn lưu")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows an expired file as icon, name and the note, without its size", () => {
    render(<MessageAttachments attachments={[{ ...STORED, expired: true }]} />);
    expect(screen.getByText("hop-dong.pdf")).toBeVisible();
    expect(screen.getByText("file không còn lưu")).toBeVisible();
    expect(screen.queryByText("1,5 KB")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("shows a generic card when the name, kind and size are unknown", () => {
    const unknown = { ...STORED, filename: null, kind: null, size: null };
    render(<MessageAttachments attachments={[unknown]} />);
    expect(screen.getByText("Tệp đính kèm")).toBeVisible();
    expect(screen.queryByText(/KB|MB/)).not.toBeInTheDocument();
  });

  it("shows an expired file with an unknown name as the generic card plus the note", () => {
    const unknown = { ...STORED, filename: null, kind: null, size: null, expired: true };
    render(<MessageAttachments attachments={[unknown]} />);
    expect(screen.getByText("Tệp đính kèm")).toBeVisible();
    expect(screen.getByText("file không còn lưu")).toBeVisible();
  });

  it("shows several stored files in one list, each by its own state", () => {
    const gone = { ...STORED, key: "d", filename: "cu.pdf", expired: true };
    render(<MessageAttachments attachments={[STORED, gone]} />);
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).queryByText("file không còn lưu")).not.toBeInTheDocument();
    expect(within(items[1]).getByText("file không còn lưu")).toBeVisible();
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
