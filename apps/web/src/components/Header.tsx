import { useSession } from "../session/sessionContext";
import { LoginLink } from "./LoginLink";
import { brand } from "../brand";

export function Header() {
  const { me, logout } = useSession();
  return (
    <header className="app-header">
      <h1>{brand.product}</h1>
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
