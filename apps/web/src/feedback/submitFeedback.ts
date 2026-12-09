import { sendFeedback } from "../api/client";
import { ApiError } from "../api/errors";
import type { FeedbackRequest } from "../api/types";

export const MAX_NOTE_LENGTH = 500;
const RETRY_DELAY_MS = 1000;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Right after a run ends the server may not have recorded its owner yet, so a 404 is
 * retried once after about a second. Any other failure, or a second 404, is thrown.
 */
export async function submitFeedback(
  request: FeedbackRequest,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<void> {
  try {
    await sendFeedback(request);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 404) throw error;
    await wait(RETRY_DELAY_MS);
    await sendFeedback(request);
  }
}
