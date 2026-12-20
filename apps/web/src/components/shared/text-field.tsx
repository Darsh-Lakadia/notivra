import { type ComponentProps, type ReactNode, useId } from "react";

import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

interface TextFieldProps extends ComponentProps<typeof Input> {
  label: string;
  /** A hint. An error takes its place, so it should say what is expected as well. */
  description?: string;
  error?: string | undefined;
  /** Shown inside the right edge of the input. */
  action?: ReactNode;
}

/** A labelled input whose hint and error are announced by screen readers. */
export function TextField({
  label,
  description,
  error,
  action,
  className,
  ...props
}: TextFieldProps) {
  const id = useId();
  const describedBy = error ? `${id}-error` : description && `${id}-hint`;

  return (
    <Field data-invalid={Boolean(error)}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <div className="relative text-foreground">
        <Input
          {...props}
          id={id}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          className={cn("h-11", action && "pr-16", className)}
        />
        {action && <div className="absolute inset-y-0 right-1 flex items-center">{action}</div>}
      </div>
      {description && !error && (
        <FieldDescription id={`${id}-hint`}>{description}</FieldDescription>
      )}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </Field>
  );
}
