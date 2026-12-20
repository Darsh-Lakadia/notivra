import { cn } from "@/lib/utils";

interface WorkspaceIconProps {
  workspace: { name: string; icon: string | null };
  className?: string;
}

/** The chosen emoji, or the first letter of the name. */
export function WorkspaceIcon({ workspace, className }: WorkspaceIconProps) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-5 shrink-0 place-items-center rounded-sm text-sm leading-none",
        !workspace.icon && "bg-foreground/10 text-[0.7em] font-medium text-foreground/80",
        className,
      )}
    >
      {workspace.icon ?? Array.from(workspace.name)[0]?.toUpperCase()}
    </span>
  );
}
