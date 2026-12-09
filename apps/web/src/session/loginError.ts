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

/** Removes the query so a reload does not show the same banner again. */
export function clearLoginErrorFromUrl(): void {
  const url = new URL(window.location.href);
  url.searchParams.delete("login_error");
  window.history.replaceState(null, "", url.pathname + url.search + url.hash);
}
