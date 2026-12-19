import type { Metadata } from "next";
import Link from "next/link";

import { MessagePage } from "@/components/shared/message-page";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <MessagePage
      title="Page not found"
      description="It may have been moved or deleted, or you may not have access to it."
      action={
        <Button asChild>
          <Link href="/">Go home</Link>
        </Button>
      }
    />
  );
}
