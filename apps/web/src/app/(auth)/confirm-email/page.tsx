import type { Metadata } from "next";

import { ConfirmEmailChange } from "@/features/auth";

export const metadata: Metadata = { title: "Confirm your new email address" };

export default function ConfirmEmailPage() {
  return <ConfirmEmailChange />;
}
