import type { Metadata } from "next";

import { ThemeToggle } from "@/components/shared/theme-toggle";
import { LogoutButton } from "@/features/auth";
import { requireUser } from "@/features/auth/server";
import { env } from "@/lib/env";

export const metadata: Metadata = { title: "Home" };

export default async function HomePage() {
  const user = await requireUser();

  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-6">
      <header className="flex h-16 items-center justify-between">
        <span className="font-semibold">{env.NEXT_PUBLIC_APP_NAME}</span>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <LogoutButton />
        </div>
      </header>
      <main className="py-16">
        <h1 className="text-3xl font-semibold tracking-tight break-words">
          Welcome, {user.display_name}
        </h1>
        <p className="mt-3 text-muted-foreground">
          You are logged in as {user.email}. Workspaces and pages will appear here.
        </p>
      </main>
    </div>
  );
}
