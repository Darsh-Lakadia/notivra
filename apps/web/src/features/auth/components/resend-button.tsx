"use client";

import { useMutation } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { resendVerificationMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage } from "@/lib/api/problem";

/** Sends the verification email again and says what happened. */
export function ResendButton({ email }: { email: string }) {
  const resend = useMutation(resendVerificationMutation());

  return (
    <div className="flex flex-col items-start gap-3">
      <Button
        variant="outline"
        className="h-11 px-4"
        disabled={resend.isPending}
        onClick={() => resend.mutate({ body: { email } })}
      >
        Send the email again
      </Button>
      <p role="status" className="text-sm text-muted-foreground">
        {resend.isSuccess && "Sent. It can take a minute to arrive."}
        {resend.isError && errorMessage(resend.error)}
      </p>
    </div>
  );
}
