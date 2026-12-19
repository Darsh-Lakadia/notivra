import type { ReactNode } from "react";

interface MessagePageProps {
  title: string;
  description: string;
  /** What the user can do next. */
  action: ReactNode;
}

/** Full-screen message for errors and missing pages. */
export function MessagePage({ title, description, action }: MessagePageProps) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-6 text-center">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="max-w-md text-muted-foreground">{description}</p>
      {action}
    </main>
  );
}
