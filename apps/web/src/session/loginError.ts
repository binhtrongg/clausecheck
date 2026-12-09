export type LoginError = "state" | "provider";

const MESSAGES: Record<LoginError, string> = {
  state: "Phiên đăng nhập đã hết hạn hoặc không hợp lệ. Vui lòng thử đăng nhập lại.",
  provider: "Google không cho phép đăng nhập. Vui lòng thử lại hoặc dùng tài khoản khác.",
};

export function loginErrorMessage(error: LoginError): string {
  return MESSAGES[error];
}

/** Reads ?login_error from the callback redirect; unknown values are ignored. */
export function readLoginError(search: string): LoginError | null {
  const value = new URLSearchParams(search).get("login_error");
  return value === "state" || value === "provider" ? value : null;
}

/**
 * Reads the callback error and strips it from the URL, so a reload does not show the banner
 * again. Called once at startup, outside React, so it never runs twice under StrictMode.
 */
export function consumeLoginError(): LoginError | null {
  const error = readLoginError(window.location.search);
  if (error === null) return null;
  const url = new URL(window.location.href);
  url.searchParams.delete("login_error");
  window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  return error;
}
