import { useEffect, useState } from "react";
import { ApiError } from "../api/errors";
import { useChat } from "../chat/chatContext";
import { describeHttpFailure } from "../chat/failureMessages";
import { useConversationList } from "../conversations/useConversationList";

const PREVIEW_FALLBACK = "(không có nội dung)";

export function Sidebar() {
  const { state, openConversation, newConversation } = useChat();
  const list = useConversationList();
  const [problem, setProblem] = useState<string | null>(null);
  const { busy, conversationId } = state;
  const { reload } = list;

  // A finished turn may have created or updated a conversation.
  useEffect(() => {
    if (!busy) reload();
  }, [busy, conversationId, reload]);

  const report = (error: unknown) => {
    setProblem(error instanceof Error ? describeHttpFailure(error) : "Đã có lỗi xảy ra.");
  };

  const open = (id: string) => {
    setProblem(null);
    openConversation(id).catch(report);
  };

  const remove = (id: string) => {
    setProblem(null);
    list.remove(id).then(
      () => {
        if (id === conversationId) newConversation();
      },
      (error: unknown) => {
        // 409: the conversation is running; deleting is refused until the turn ends.
        if (error instanceof ApiError && error.code === "conversation_busy") {
          setProblem("Hội thoại đang chạy, hãy chờ câu trả lời xong rồi xóa.");
        } else report(error);
      },
    );
  };

  return (
    <nav className="sidebar" aria-label="Lịch sử hội thoại">
      <button type="button" onClick={newConversation} disabled={busy}>
        + Hội thoại mới
      </button>
      {problem !== null && <p role="alert" className="turn-error">{problem}</p>}
      <ul>
        {list.items.map((item) => (
          <li key={item.id} data-active={item.id === conversationId}>
            <button
              type="button"
              className="sidebar-open"
              onClick={() => open(item.id)}
              aria-current={item.id === conversationId ? "true" : undefined}
            >
              {item.preview || PREVIEW_FALLBACK}
            </button>
            <button
              type="button"
              className="sidebar-delete"
              onClick={() => remove(item.id)}
              aria-label={`Xóa hội thoại: ${item.preview || PREVIEW_FALLBACK}`}
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
      {list.loadFailed && <p role="alert">Không tải được lịch sử.</p>}
      {list.hasMore && (
        <button type="button" onClick={list.loadMore} disabled={list.loading}>
          Xem thêm
        </button>
      )}
    </nav>
  );
}
