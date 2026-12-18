// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { createMemoryHistory } from "@tanstack/react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { stubApi } from "../testSupport/mockApi";
import { App } from "../App";

afterEach(() => vi.unstubAllGlobals());

describe("data policy page", () => {
  it("is shown at /data-policy without a session or any request to the API", async () => {
    const fetchMock = stubApi({});
    const history = createMemoryHistory({ initialEntries: ["/data-policy"] });
    // Not renderApp: that waits for the chat box, which this page does not have.
    render(<App history={history} />);

    expect(await screen.findByRole("heading", { name: "Chính sách dữ liệu", level: 1 })).toBeVisible();
    expect(screen.getByText(/lưu và xử lý tại Trung Quốc/)).toBeVisible();
    expect(screen.getByText(/không có thời hạn cố định/)).toBeVisible();
    expect(screen.getByText(/không giữ đầu vào và đầu ra/)).toBeVisible();
    expect(screen.getByText(/Email, số điện thoại và số giấy tờ có nhãn được che/)).toBeVisible();
    expect(screen.getByText(/không phải tư vấn pháp lý/)).toBeVisible();
    expect(screen.getByText(/Nội dung file đính kèm bị xóa sau 24 giờ/)).toBeVisible();
    expect(screen.getByText(/Tên, loại và dung lượng file được giữ cùng tin nhắn/)).toBeVisible();
    expect(screen.getByText(/không ghi vào log và không gửi cho model/)).toBeVisible();
    expect(screen.getByText(/Đừng đặt tên người/)).toBeVisible();
    expect(screen.getByText(/bản sao lưu giữ hội thoại tối đa 3 ngày/)).toBeVisible();
    expect(screen.getByText(/bản chụp tạo trước mỗi lần nâng cấp hệ thống/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Quay lại trò chuyện" })).toHaveAttribute("href", "/");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
