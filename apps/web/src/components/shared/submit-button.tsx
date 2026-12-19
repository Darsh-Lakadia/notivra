"use client";

import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { useHydrated } from "@/hooks/use-hydrated";

interface SubmitButtonProps {
  pending: boolean;
  children: ReactNode;
}

/**
 * Disabled until React runs the form. Before that, the browser itself would submit it and put
 * every field, including passwords, into the address bar.
 */
export function SubmitButton({ pending, children }: SubmitButtonProps) {
  const hydrated = useHydrated();

  return (
    <Button type="submit" className="h-11 w-full" disabled={!hydrated || pending}>
      {children}
    </Button>
  );
}
