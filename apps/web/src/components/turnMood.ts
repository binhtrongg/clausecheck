import { currentStep, stepGroup } from "../chat/steps";
import type { Turn } from "../chat/turns";
import type { MascotState } from "./Mascot";
import { problemMood } from "./TurnProblem";

export interface MoodInput {
  turn: Turn;
  hasText: boolean;
  waiting: boolean;
  celebrating: boolean;
}

/** One face for the whole turn: the problem first, then what the run is doing. */
export function moodOf({ turn, hasText, waiting, celebrating }: MoodInput): MascotState {
  const problem = problemMood(turn);
  if (problem !== null) return problem;
  if (waiting) return "thinking";
  if (turn.run.status === "running" && !hasText) {
    // Searching while a search step runs; weighing, planning and the rest look like thinking.
    const step = currentStep(turn.run);
    return step !== null && stepGroup(step) === "search" ? "searching" : "thinking";
  }
  return celebrating ? "done" : "idle";
}
