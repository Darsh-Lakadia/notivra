"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";
import { FieldError, FieldGroup } from "@/components/ui/field";
import {
  resendVerificationMutation,
  verifyEmailMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage, getProblem } from "@/lib/api/problem";

import { resendSchema } from "../schemas";
import { showError } from "../utils/form-errors";

import { AuthHeading } from "./auth-heading";

function subscribeToHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** The token comes after the "#", which browsers never send to a server. Null while rendering. */
function useTokenFromHash(): string | null {
  return useSyncExternalStore(
    subscribeToHash,
    () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "",
    () => null,
  );
}

export function VerifyEmail() {
  const token = useTokenFromHash();
  const verify = useMutation(verifyEmailMutation());

  if (verify.isSuccess) {
    return (
      <>
        <AuthHeading title="Your email address is verified">You can log in now.</AuthHeading>
        <Button asChild className="h-11 w-full">
          <Link href="/login">Log in</Link>
        </Button>
      </>
    );
  }
  if (token === "" || getProblem(verify.error)?.code === "invalid_token") return <LinkExpired />;

  // A click, because mail scanners open links and would use up the token.
  return (
    <>
      <AuthHeading title="Verify your email address">
        One click and your account is ready.
      </AuthHeading>
      <Button
        className="h-11 w-full"
        disabled={!token || verify.isPending}
        onClick={() => token && verify.mutate({ body: { token } })}
      >
        Verify email address
      </Button>
      {verify.isError && <FieldError className="mt-4">{errorMessage(verify.error)}</FieldError>}
    </>
  );
}

function LinkExpired() {
  const [sentTo, setSentTo] = useState<string>();
  const form = useForm({ resolver: zodResolver(resendSchema), defaultValues: { email: "" } });
  const resend = useMutation({
    ...resendVerificationMutation(),
    onSuccess: (_, { body }) => setSentTo(body.email),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (sentTo) {
    return (
      <AuthHeading title="Check your inbox">
        If <strong className="text-foreground">{sentTo}</strong> is waiting to be verified, a new
        link is on its way.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="This link no longer works">
        It has expired or was already used. If you verified your address before, you can{" "}
        <Link href="/login" className="underline underline-offset-4 hover:text-foreground">
          log in
        </Link>
        . Otherwise, get a new link.
      </AuthHeading>
      <form noValidate onSubmit={form.handleSubmit((body) => resend.mutate({ body }))}>
        <FieldGroup>
          <TextField
            label="Email"
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...form.register("email")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <SubmitButton pending={resend.isPending}>Send a new link</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
