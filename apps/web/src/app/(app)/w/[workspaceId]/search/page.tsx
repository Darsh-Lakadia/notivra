import type { Metadata } from "next";
import { Suspense } from "react";

import { SearchResults } from "@/features/search";
import { ShellHeader } from "@/features/shell";

export const metadata: Metadata = { title: "Search" };

export default function SearchPage() {
  return (
    <>
      <ShellHeader />
      <main className="flex-1 overflow-y-auto">
        {/* The filters are read from the address, which is known only in the browser. */}
        <Suspense>
          <SearchResults />
        </Suspense>
      </main>
    </>
  );
}
