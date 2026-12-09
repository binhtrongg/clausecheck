import "./styles.css";
import { ChatProvider } from "./chat/ChatProvider";
import { ChatView } from "./components/ChatView";
import { Header } from "./components/Header";
import { LoginErrorBanner } from "./components/LoginErrorBanner";
import { Sidebar } from "./components/Sidebar";
import { SessionProvider } from "./session/SessionProvider";
import { brand } from "./brand";

export const DISCLAIMER = brand.disclaimer;

export function App() {
  return (
    <SessionProvider>
      <ChatProvider>
        <div className="app">
          <a className="skip-link" href="#main">
            Bỏ qua tới nội dung chính
          </a>
          <Header />
          <LoginErrorBanner />
          <div className="app-body">
            <Sidebar />
            <main className="app-main" id="main">
              <ChatView />
            </main>
          </div>
          <footer className="app-footer">
            <p role="note">{DISCLAIMER}</p>
          </footer>
        </div>
      </ChatProvider>
    </SessionProvider>
  );
}
