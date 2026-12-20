import { FileText } from "lucide-react";

import { cn } from "@/lib/utils";

interface PageIconProps {
  icon: string | null;
  className?: string;
}

/** The chosen emoji, or a sheet of paper. */
export function PageIcon({ icon, className }: PageIconProps) {
  return (
    <span
      aria-hidden
      className={cn("grid size-5 shrink-0 place-items-center text-base leading-none", className)}
    >
      {icon ?? <FileText className="size-[1.1em] text-muted-foreground" />}
    </span>
  );
}
