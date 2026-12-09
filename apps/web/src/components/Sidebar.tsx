import { useEffect, useState } from "react";
import { PlusIcon, XIcon } from "lucide-react";
import { ApiError } from "../api/errors";
import { useChat } from "../chat/chatContext";
import { describeHttpFailure } from "../chat/failureMessages";
import { useConversationList } from "../conversations/useConversationList";
import { Mascot } from "./Mascot";
import { SessionStatus } from "./SessionStatus";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";

type ConversationList = ReturnType<typeof useConversationList>;

const PREVIEW_FALLBACK = "(không có nội dung)";

function useHistoryActions(list: ConversationList) {
  const { state, openConversation, newConversation } = useChat();
  const { setOpenMobile } = useSidebar();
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
    setOpenMobile(false);
    openConversation(id).catch(report);
  };

  const startNew = () => {
    setOpenMobile(false);
    newConversation();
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

  return { busy, conversationId, problem, open, startNew, remove };
}

type Actions = ReturnType<typeof useHistoryActions>;

function HistoryGroup({ list, actions }: { list: ConversationList; actions: Actions }) {
  return (
    <SidebarGroup>
      <SidebarGroupLabel>Gần đây</SidebarGroupLabel>
      <SidebarGroupContent>
        {actions.problem !== null && (
          <p role="alert" className="px-2 pb-2 text-sm text-destructive">
            {actions.problem}
          </p>
        )}
        <SidebarMenu>
          {list.items.map((item) => {
            const preview = item.preview || PREVIEW_FALLBACK;
            const active = item.id === actions.conversationId;
            return (
              <SidebarMenuItem key={item.id}>
                <SidebarMenuButton
                  isActive={active}
                  aria-current={active ? "true" : undefined}
                  onClick={() => actions.open(item.id)}
                >
                  <span>{preview}</span>
                </SidebarMenuButton>
                <SidebarMenuAction
                  showOnHover
                  aria-label={`Xóa hội thoại: ${preview}`}
                  onClick={() => actions.remove(item.id)}
                >
                  <XIcon />
                </SidebarMenuAction>
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
        {list.loadFailed && (
          <p role="alert" className="px-2 text-sm text-destructive">
            Không tải được lịch sử.
          </p>
        )}
        {list.hasMore && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="w-full"
            onClick={list.loadMore}
            disabled={list.loading}
          >
            Xem thêm
          </Button>
        )}
      </SidebarGroupContent>
    </SidebarGroup>
  );
}

export function AppSidebar() {
  const list = useConversationList();
  const actions = useHistoryActions(list);
  return (
    <Sidebar className="w-65">
      <SidebarHeader className="gap-4 p-4 pb-0">
        <div className="flex items-center gap-2 px-2 text-lg font-semibold">
          <Mascot size={32} decorative />
          Đam
        </div>
        <Button type="button" variant="outline" onClick={actions.startNew} disabled={actions.busy}>
          <PlusIcon />
          Hội thoại mới
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <nav aria-label="Lịch sử hội thoại">
          <HistoryGroup list={list} actions={actions} />
        </nav>
      </SidebarContent>
      <SidebarFooter className="border-t p-4">
        <SessionStatus />
      </SidebarFooter>
    </Sidebar>
  );
}
