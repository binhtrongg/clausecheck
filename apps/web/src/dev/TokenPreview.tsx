import "@fontsource-variable/noto-sans";
import "./token-preview.css";

const colors = ["background", "foreground", "card", "popover", "primary", "secondary", "muted", "accent", "destructive", "border", "border-strong", "input", "ring", "citation", "step-running", "step-done", "success", "warning", "user-bubble", "assistant-surface", "mascot-accent"];

function Sample({ dark }: { dark: boolean }) {
  return <section className={`token-sample${dark ? " dark" : ""}`}>
    <header><span>ĐAM / DESIGN SYSTEM</span><h1>{dark ? "Giao diện tối" : "Giao diện sáng"}</h1><p>Không gian đọc cho những câu hỏi pháp lý.</p></header>
    <h2>Bảng màu</h2><div className="swatches">{colors.map((color) => <div key={color}><div className="swatch" style={{ background: `var(--${color})` }} /><code>{color}</code></div>)}</div>
    <h2>Chữ và nội dung</h2><h3>Tra cứu luật lao động, rõ ràng hơn.</h3><p className="sample-reading">Khi tìm hiểu một vấn đề pháp lý, điều quan trọng là xem xét quy định trong bối cảnh cụ thể. Bạn có thể mở từng điều luật được trích dẫn để đọc nguyên văn và đối chiếu với câu trả lời.</p>
    <p><button className="sample-citation">Điều 36, khoản 2 ↗</button></p>
    <h2>Trạng thái</h2><div className="sample-status sample-running">● Đang tìm điều luật</div><div className="sample-status" style={{background:"var(--step-done)", color:"var(--step-done-foreground)"}}>✓ Đã kiểm tra câu hỏi</div><div className="sample-status sample-warning">⚠ Bạn sắp hết lượt hỏi hôm nay.</div>
    <h2>Điều khiển</h2><div className="sample-controls"><button className="sample-primary">Gửi câu hỏi</button><button>Đọc điều luật</button><button className="sample-destructive">Xóa hội thoại</button><button disabled>Đang xử lý</button><label>Nhập câu hỏi<input placeholder="Bạn muốn tìm hiểu điều gì?" /></label><label>Không khả dụng<input disabled value="Đang xử lý" readOnly /></label></div>
    <h2>Bo góc</h2><div className="sample-scale">{["radius-sm", "radius", "radius-lg"].map((token) => <div key={token}><div className="radius-sample" style={{borderRadius:`var(--${token})`}} /><code>{token}</code></div>)}</div>
    <h2>Khoảng cách</h2><div className="sample-scale">{["space-1", "space-2", "space-3", "space-4", "space-6", "space-8"].map((token) => <div key={token}><div className="space-sample" style={{width:`var(--${token})`}} /><code>{token}</code></div>)}</div>
    <h2>Thang chữ</h2><div className="type-scale">{["text-xl", "text-lg", "text-base", "text-sm"].map((token) => <p key={token} style={{fontSize:`var(--${token})`}}>Đam giúp bạn tra cứu <code>{token}</code></p>)}</div>
    <h2>Chuyển động</h2><p>Di chuột hoặc đặt tiêu điểm vào mẫu để xem chuyển động. Chế độ giảm chuyển động sẽ hiển thị trạng thái tĩnh.</p><div className="motion-samples"><button className="motion-sample fast">120 ms <span>→</span></button><button className="motion-sample normal">220 ms <span>→</span></button></div><code>cubic-bezier(0.2, 0, 0, 1)</code>
  </section>;
}
export function TokenPreview() { return <main className="token-preview"><Sample dark={false}/><Sample dark /></main>; }
