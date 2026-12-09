import { useSession } from "../session/sessionContext";
import { LoginLink } from "./LoginLink";
import { brand } from "../brand";
import { useEffect, useState } from "react";

export function Header() {
  const { me, logout } = useSession();
  const [dark, setDark] = useState(() => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false);
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); }, [dark]);
  return (
    <header className="app-header">
      <h1>{brand.product}</h1>
      <div className="session">
        <button type="button" onClick={() => setDark((value) => !value)} aria-label={dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}>
          {dark ? "☀ Sáng" : "☾ Tối"}
        </button>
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
