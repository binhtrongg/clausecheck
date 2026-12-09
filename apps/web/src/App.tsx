import { useState } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider, type RouterHistory } from "@tanstack/react-router";
import { MenuIcon, PlusIcon } from "lucide-react";
import { ChatProvider } from "./chat/ChatProvider";
import { useChat } from "./chat/chatContext";
import { AppSidebar } from "./components/Sidebar";
import { ChatView } from "./components/ChatView";
import { createQueryClient } from "./api/queries";
import { createAppRouter } from "./router";
import { LoginErrorBanner } from "./components/LoginErrorBanner";
import type { LoginError } from "./session/loginError";
import { SessionProvider } from "./session/SessionProvider";
import { useSession } from "./session/sessionContext";
import { Button } from "@/components/ui/button";
import { SidebarInset, SidebarProvider, useSidebar } from "@/components/ui/sidebar";

/** Phone-only top bar: the conversation list lives in a drawer. */
function MobileHeader() {
  const { toggleSidebar, isMobile } = useSidebar();
  const { state, newConversation } = useChat();
  if (!isMobile) return null;
  return (
    <header className="flex h-14 flex-none items-center justify-between border-b px-1">
      <Button variant="ghost" size="icon-lg" aria-label="Mở danh sách hội thoại" onClick={toggleSidebar}>
        <MenuIcon />
      </Button>
      <span className="text-[17px] font-semibold">Đam</span>
      <Button
        variant="ghost"
        size="icon-lg"
        aria-label="Hội thoại mới"
        disabled={state.busy}
        onClick={newConversation}
      >
        <PlusIcon />
      </Button>
    </header>
  );
}

function Shell({ loginError }: { loginError: LoginError | null }) {
  const { sessionId } = useSession();
  // Held above the keyed subtree so a logout does not bring a dismissed banner back.
  const [shownError, setShownError] = useState(loginError);
  return (
    <ChatProvider key={sessionId}>
      <SidebarProvider>
        <a
          className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-background focus:p-2"
          href="#main"
        >
          Bỏ qua tới nội dung chính
        </a>
        <AppSidebar />
        <SidebarInset id="main" className="h-dvh">
          <MobileHeader />
          <LoginErrorBanner error={shownError} onDismiss={() => setShownError(null)} />
          <ChatView />
        </SidebarInset>
      </SidebarProvider>
    </ChatProvider>
  );
}

export interface AppProps {
  loginError?: LoginError | null;
  /** Browser history in the app, memory history (the default) in tests. */
  history?: RouterHistory;
}

export function App({ loginError = null, history }: AppProps) {
  const [queryClient] = useState(createQueryClient);
  const [router] = useState(() =>
    createAppRouter(history ?? createMemoryHistory({ initialEntries: ["/"] }), () => (
      <SessionProvider>
        <Shell loginError={loginError} />
      </SessionProvider>
    )),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
