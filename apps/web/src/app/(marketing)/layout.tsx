import Link from "next/link";
import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/shared/theme-toggle";
import { Button } from "@/components/ui/button";
import { env } from "@/lib/env";

export default function MarketingLayout({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-6">
      <header className="flex h-16 items-center justify-between">
        <Link href="/" className="font-semibold">
          {env.NEXT_PUBLIC_APP_NAME}
        </Link>
        <nav className="flex items-center gap-2">
          <ThemeToggle />
          <Button asChild variant="ghost">
            <Link href="/login">Log in</Link>
          </Button>
          <Button asChild>
            <Link href="/register">Sign up</Link>
          </Button>
        </nav>
      </header>
      <main className="flex flex-1 flex-col justify-center py-16">{children}</main>
      <footer className="flex h-16 items-center text-sm text-muted-foreground">
        <Link href="/status" className="underline underline-offset-4 hover:text-foreground">
          System status
        </Link>
      </footer>
    </div>
  );
}
