import { XIcon } from "lucide-react";
import { loginErrorMessage, type LoginError } from "../session/loginError";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

interface Props {
  error: LoginError | null;
  onDismiss: () => void;
}

export function LoginErrorBanner({ error, onDismiss }: Props) {
  if (error === null) return null;
  return (
    <Alert variant="destructive" className="flex items-center justify-between rounded-none border-x-0 border-t-0">
      <span>{loginErrorMessage(error)}</span>
      <Button type="button" variant="ghost" size="icon" aria-label="Đóng" onClick={onDismiss}>
        <XIcon />
      </Button>
    </Alert>
  );
}
