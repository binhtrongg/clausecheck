import "./styles.css";
import { ChatProvider } from "./chat/ChatProvider";
import { ChatView } from "./components/ChatView";

export const DISCLAIMER = "Đây không phải tư vấn pháp lý.";

export function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>Trợ lý hỏi đáp luật lao động</h1>
      </header>
      <main className="app-main" id="main">
        <ChatProvider>
          <ChatView />
        </ChatProvider>
      </main>
      <footer className="app-footer">
        <p role="note">{DISCLAIMER}</p>
      </footer>
    </div>
  );
}
