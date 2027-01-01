import type { Metadata } from "next";

import { SharedPageView } from "@/features/share";

// A shared page is for whoever has the link, not for search engines.
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default async function SharedPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <SharedPageView token={token} />;
}
