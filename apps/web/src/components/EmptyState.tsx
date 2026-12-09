import { ChevronRightIcon } from "lucide-react";
import { brand } from "../brand";
import { Mascot } from "./Mascot";
import { Suggestion } from "./ai-elements/suggestion";

const SUGGESTIONS = [
  "Thời gian thử việc tối đa là bao lâu?",
  "Khi nào người lao động được nghỉ phép năm?",
  "Tôi cần báo trước bao lâu khi nghỉ việc?",
];

interface Props {
  disabled: boolean;
  onPick: (question: string) => void;
}

/** First screen of a new conversation: who Đam is and a few questions to start with. */
export function EmptyState({ disabled, onPick }: Props) {
  return (
    <div className="my-auto flex flex-col gap-7">
      <div className="flex flex-col gap-2">
        <Mascot size={112} className="-ml-1.5" />
        <h2 className="text-3xl leading-tight font-semibold">{brand.greeting}</h2>
        <p className="text-muted-foreground">{brand.intro}</p>
      </div>
      <div className="flex flex-col border-t" aria-label="Câu hỏi gợi ý" role="group">
        {SUGGESTIONS.map((question) => (
          <Suggestion
            key={question}
            suggestion={question}
            disabled={disabled}
            onClick={onPick}
            className="h-13 justify-between rounded-none border-b px-1 text-base font-normal"
          >
            {question}
            <ChevronRightIcon className="text-muted-foreground" />
          </Suggestion>
        ))}
      </div>
    </div>
  );
}
