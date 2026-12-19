import type { ProblemDetails } from "./generated/types.gen";
import { zProblemDetails } from "./generated/zod.gen";

/** The API's error document, or null when the failure did not come from the API. */
export function getProblem(error: unknown): ProblemDetails | null {
  const result = zProblemDetails.safeParse(error);
  return result.success ? result.data : null;
}

/** What to tell the user about a failed request. */
export function errorMessage(error: unknown): string {
  const problem = getProblem(error);
  if (problem === null) {
    return "The server could not be reached. Check your connection and try again.";
  }
  if (problem.status >= 500) return "Something went wrong on the server. Try again in a moment.";
  return problem.detail ?? problem.title;
}
