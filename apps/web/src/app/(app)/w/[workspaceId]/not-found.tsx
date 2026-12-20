import Link from "next/link";

import { Button } from "@/components/ui/button";
import { ShellHeader } from "@/features/shell";

/** For pages inside a workspace. The sidebar stays. */
export default function PageNotFound() {
  return (
    <>
      <ShellHeader />
      <main className="flex flex-1 flex-col items-center justify-center gap-4 px-6 pb-24 text-center">
        <h1 className="text-2xl font-semibold">Page not found</h1>
        <p className="max-w-md text-muted-foreground">
          This page was deleted, or you do not have access to it.
        </p>
        <Button asChild>
          <Link href="/home">Go to the home page</Link>
        </Button>
      </main>
    </>
  );
}
