import Link from "next/link";
import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/shared/theme-toggle";
import { env } from "@/lib/env";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-14 items-center justify-between px-4 sm:px-6">
        <Link href="/" className="font-semibold">
          {env.NEXT_PUBLIC_APP_NAME}
        </Link>
        <ThemeToggle />
      </header>
      <main className="mx-auto w-full max-w-84 flex-1 px-4 pt-[10vh] pb-16 sm:px-0">
        {children}
      </main>
    </div>
  );
}
