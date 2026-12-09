import { useEffect, useState } from "react";
import {
  clearLoginErrorFromUrl,
  loginErrorMessage,
  readLoginError,
  type LoginError,
} from "../session/loginError";

export function LoginErrorBanner() {
  const [error, setError] = useState<LoginError | null>(() =>
    readLoginError(window.location.search),
  );
  useEffect(() => {
    // Strip the query after reading it, so a reload does not repeat the banner.
    clearLoginErrorFromUrl();
  }, []);
  if (error === null) return null;
  return (
    <div role="alert" className="banner banner-error">
      <span>{loginErrorMessage(error)}</span>
      <button type="button" onClick={() => setError(null)}>
        Đóng
      </button>
    </div>
  );
}
