"use client";

import type { ComponentProps } from "react";

import { Button } from "@/components/ui/button";
import { useHydrated } from "@/hooks/use-hydrated";
import { cn } from "@/lib/utils";

interface SubmitButtonProps extends ComponentProps<typeof Button> {
  pending: boolean;
}

/**
 * Disabled until React runs the form. Before that, the browser itself would submit it and put
 * every field, including passwords, into the address bar.
 */
export function SubmitButton({ pending, disabled, className, ...props }: SubmitButtonProps) {
  const hydrated = useHydrated();

  return (
    <Button
      {...props}
      type="submit"
      className={cn("h-9 w-full", className)}
      disabled={!hydrated || pending || disabled}
    />
  );
}
