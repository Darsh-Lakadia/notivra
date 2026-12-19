import Link from "next/link";
import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/shared/theme-toggle";
import { env } from "@/lib/env";

/** Laid out like a notebook page: everything hangs from the line that marks the margin. */
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col pl-5 sm:pl-[12vw] lg:pl-[24vw]">
      <div className="flex flex-1 flex-col border-l border-margin-rule pl-5 sm:pl-10">
        <header className="flex h-16 items-center justify-between pr-5">
          <Link href="/" className="font-semibold">
            {env.NEXT_PUBLIC_APP_NAME}
          </Link>
          <ThemeToggle />
        </header>
        <main className="w-full max-w-sm flex-1 py-12 pr-5 sm:py-[14vh] sm:pr-0">{children}</main>
      </div>
    </div>
  );
}
