export const LOGIN_URL = "/api/auth/google/login";

/** A plain link: the server answers with a redirect to Google, so no fetch is involved. */
export function LoginLink({ children = "Đăng nhập với Google" }: { children?: string }) {
  return (
    <a className="font-medium text-primary hover:underline" href={LOGIN_URL}>
      {children}
    </a>
  );
}
