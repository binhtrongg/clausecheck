import { useSession } from "../session/sessionContext";
import { LoginLink } from "./LoginLink";

export function Header() {
  const { me, logout } = useSession();
  return (
    <header className="app-header">
      <h1>Trợ lý hỏi đáp luật lao động</h1>
      <div className="session">
        {me !== null && (
          <span className="quota" role="status">
            Còn {me.quota.questions_remaining} lượt hỏi hôm nay
          </span>
        )}
        {me?.kind === "guest" && <LoginLink />}
        {me?.kind === "user" && (
          <>
            <span className="user-name">{me.name ?? me.email}</span>
            <button type="button" onClick={() => void logout()}>
              Đăng xuất
            </button>
          </>
        )}
      </div>
    </header>
  );
}
