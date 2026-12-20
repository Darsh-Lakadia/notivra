import type { FieldValues, Path, UseFormReturn } from "react-hook-form";

import { errorMessage, getProblem } from "@/lib/api/problem";

/** Show a failed request in the form: next to the fields it names, otherwise above the button. */
export function showError<T extends FieldValues>(form: UseFormReturn<T>, error: unknown): void {
  let shown = false;
  for (const { pointer, message } of getProblem(error)?.errors ?? []) {
    const field = pointer.replace(/^\/body\//, "");
    if (field in form.getValues()) {
      form.setError(field as Path<T>, { message }, { shouldFocus: !shown });
      shown = true;
    }
  }
  if (!shown) form.setError("root", { message: errorMessage(error) });
}
