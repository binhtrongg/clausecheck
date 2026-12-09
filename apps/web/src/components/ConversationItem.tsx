import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { DropdownMenu } from "radix-ui";
import { MoreHorizontalIcon, XIcon } from "lucide-react";
import type { ConversationSummary } from "../api/types";
import { useChat } from "../chat/chatContext";
import { describeRenameFailure } from "../chat/failureMessages";
import { checkTitle, MAX_TITLE_CHARS } from "../conversations/titles";
import { Input } from "@/components/ui/input";
import { SidebarMenuAction, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";

const PREVIEW_FALLBACK = "(không có nội dung)";
const EMPTY_MESSAGE = "Tên không được để trống.";

interface ItemProps {
  item: ConversationSummary;
  active: boolean;
  onOpen: () => void;
  onRemove: () => void;
  rename: (id: string, title: string) => Promise<void>;
  /** Shows a message above the list; null clears it. */
  onProblem: (message: string | null) => void;
}

/** Plain text, cut by CSS; the full name is in the title attribute. It fades in when it changes. */
function TitleText({ text }: { text: string }) {
  const [shown, setShown] = useState(text);
  const [changed, setChanged] = useState(false);
  if (shown !== text) {
    setShown(text);
    setChanged(true);
  }
  // The key restarts the fade only for a change, not when the list first appears.
  return (
    <span
      key={text}
      title={text}
      className={changed ? "motion-safe:animate-in motion-safe:fade-in" : undefined}
    >
      {text}
    </span>
  );
}

interface RenameInputProps {
  initial: string;
  onCommit: (title: string) => void;
  onCancel: () => void;
}

function RenameInput({ initial, onCommit, onCancel }: RenameInputProps) {
  const [draft, setDraft] = useState(initial);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  // Enter or Escape unmounts the field, and a blur may follow: only the first ending counts.
  const ended = useRef(false);

  useEffect(() => field.current?.select(), []);

  const end = (action: () => void) => {
    ended.current = true;
    action();
  };

  const commit = (fromBlur: boolean) => {
    if (ended.current) return;
    const checked = checkTitle(draft);
    if (!checked.ok) {
      // Leaving the field with nothing valid in it keeps the old name; Enter explains why.
      if (fromBlur) end(onCancel);
      else setProblem(checked.reason === "empty" ? EMPTY_MESSAGE : `Tên tối đa ${MAX_TITLE_CHARS} ký tự.`);
      return;
    }
    end(checked.title === initial ? onCancel : () => onCommit(checked.title));
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    // Enter that confirms an input-method composition (Vietnamese Telex) is not a save.
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter") {
      event.preventDefault();
      commit(false);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (!ended.current) end(onCancel);
    }
  };

  return (
    <div className="px-1">
      <Input
        ref={field}
        value={draft}
        maxLength={MAX_TITLE_CHARS}
        aria-label="Tên hội thoại"
        aria-invalid={problem !== null}
        aria-describedby={problem === null ? undefined : "rename-problem"}
        className="h-8 text-sm"
        onChange={(event) => {
          setDraft(event.target.value);
          setProblem(null);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => commit(true)}
      />
      {problem !== null && (
        <p id="rename-problem" role="alert" className="pt-1 text-sm text-destructive">
          {problem}
        </p>
      )}
    </div>
  );
}

function RenameMenu({ label, onRename }: { label: string; onRename: () => void }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <SidebarMenuAction
          showOnHover
          className="right-7 data-[state=open]:opacity-100"
          aria-label={`Tùy chọn hội thoại: ${label}`}
        >
          <MoreHorizontalIcon />
        </SidebarMenuAction>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="start"
          // The field takes focus itself; returning it to the trigger would blur the field.
          onCloseAutoFocus={(event) => event.preventDefault()}
          className="z-50 min-w-32 rounded-md border bg-popover p-1 text-popover-foreground shadow-md"
        >
          <DropdownMenu.Item
            onSelect={onRename}
            className="flex cursor-default items-center rounded-sm px-2 py-1.5 text-sm outline-hidden data-[highlighted]:bg-accent data-[highlighted]:text-accent-foreground"
          >
            Đổi tên
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

export function ConversationItem({ item, active, onOpen, onRemove, rename, onProblem }: ItemProps) {
  const { setTitleEditing } = useChat();
  const [editing, setEditing] = useState(false);
  const label = item.title || item.preview || PREVIEW_FALLBACK;

  const finish = () => {
    setTitleEditing(null);
    setEditing(false);
  };
  const begin = () => {
    onProblem(null);
    setTitleEditing(item.id);
    setEditing(true);
  };
  const save = (title: string) => {
    finish();
    rename(item.id, title).catch((error: unknown) => {
      onProblem(describeRenameFailure(error instanceof Error ? error : new Error()));
    });
  };

  if (editing) {
    return (
      <SidebarMenuItem>
        <RenameInput initial={label} onCommit={save} onCancel={finish} />
      </SidebarMenuItem>
    );
  }
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        isActive={active}
        aria-current={active ? "true" : undefined}
        className="pr-14"
        onClick={onOpen}
      >
        <TitleText text={label} />
      </SidebarMenuButton>
      <RenameMenu label={label} onRename={begin} />
      <SidebarMenuAction
        showOnHover
        aria-label={`Xóa hội thoại: ${label}`}
        onClick={onRemove}
      >
        <XIcon />
      </SidebarMenuAction>
    </SidebarMenuItem>
  );
}
