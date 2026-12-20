import type { ReactNode } from "react";

export function AuthHeading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-8">
      <h1 className="text-3xl font-semibold tracking-tight text-balance">{title}</h1>
      {children && <p className="mt-3 text-pretty text-muted-foreground">{children}</p>}
    </div>
  );
}
