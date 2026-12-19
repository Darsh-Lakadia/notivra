import type { Metadata } from "next";

import { VerifyEmail } from "@/features/auth";

export const metadata: Metadata = { title: "Verify your email address" };

export default function VerifyEmailPage() {
  return <VerifyEmail />;
}
