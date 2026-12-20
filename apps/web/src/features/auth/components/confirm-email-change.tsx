"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { confirmEmailChangeMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage, getProblem } from "@/lib/api/problem";

import { useTokenFromHash } from "../hooks/use-token-from-hash";

import { AuthHeading } from "./auth-heading";

export function ConfirmEmailChange() {
  const token = useTokenFromHash();
  const confirm = useMutation(confirmEmailChangeMutation());

  if (confirm.isSuccess) {
    return (
      <>
        <AuthHeading title="Your email address is changed">
          Use the new address the next time you log in.
        </AuthHeading>
        <Button asChild className="h-9 w-full">
          <Link href="/home">Continue</Link>
        </Button>
      </>
    );
  }
  if (token === "" || getProblem(confirm.error)?.code === "invalid_token") {
    return (
      <AuthHeading title="This link no longer works">
        It has expired, was already used, or the address belongs to another account now. You can
        request a new one in your account settings.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="Confirm your new email address">
        You will log in with it from now on.
      </AuthHeading>
      <Button
        className="h-9 w-full"
        disabled={!token || confirm.isPending}
        onClick={() => token && confirm.mutate({ body: { token } })}
      >
        Confirm email address
      </Button>
      {confirm.isError && <FieldError className="mt-4">{errorMessage(confirm.error)}</FieldError>}
    </>
  );
}
