import "./styles.css";

export const DISCLAIMER = "Đây không phải tư vấn pháp lý.";

export function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>Trợ lý hỏi đáp luật lao động</h1>
      </header>
      <main className="app-main" id="main">
        <p>Giao diện chat sẽ có ở giai đoạn sau.</p>
      </main>
      <footer className="app-footer">
        <p role="note">{DISCLAIMER}</p>
      </footer>
    </div>
  );
}
