import { toast } from "sonner";

import { errorMessage } from "@/lib/api/problem";

/** For failures that belong to no form field. */
export function toastError(error: unknown): void {
  toast.error(errorMessage(error));
}
