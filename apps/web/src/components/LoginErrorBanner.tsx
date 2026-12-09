import { useEffect, useState } from "react";
import { XIcon } from "lucide-react";
import {
  clearLoginErrorFromUrl,
  loginErrorMessage,
  readLoginError,
  type LoginError,
} from "../session/loginError";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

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
    <Alert variant="destructive" className="flex items-center justify-between rounded-none border-x-0 border-t-0">
      <span>{loginErrorMessage(error)}</span>
      <Button type="button" variant="ghost" size="icon" aria-label="Đóng" onClick={() => setError(null)}>
        <XIcon />
      </Button>
    </Alert>
  );
}
