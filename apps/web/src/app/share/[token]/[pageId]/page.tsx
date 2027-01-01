import type { Metadata } from "next";

import { SharedPageView } from "@/features/share";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default async function SharedSubpage({
  params,
}: {
  params: Promise<{ token: string; pageId: string }>;
}) {
  const { token, pageId } = await params;
  return <SharedPageView token={token} pageId={pageId} />;
}
