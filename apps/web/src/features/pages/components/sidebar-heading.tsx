import type { ReactNode } from "react";

interface SidebarHeadingProps {
  children: string;
  /** A button on the right. */
  action?: ReactNode;
}

export function SidebarHeading({ children, action }: SidebarHeadingProps) {
  return (
    <div className="flex h-7 items-center justify-between pr-1 pl-2">
      <h2 className="text-xs font-medium text-muted-foreground">{children}</h2>
      {action}
    </div>
  );
}
