"use client";

import { MessagePage } from "@/components/shared/message-page";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <MessagePage
      title="Something went wrong"
      description="This page could not be displayed. Try again, or reload the page if that does not help."
      action={<Button onClick={reset}>Try again</Button>}
    />
  );
}
