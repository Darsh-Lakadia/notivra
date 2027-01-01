"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { changeEmailSchema, PasswordField } from "@/features/auth";
import { changeEmailMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

export function ChangeEmailDialog() {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline">Change email</Button>
      </DialogTrigger>
      <DialogContent>
        <ChangeEmailForm />
      </DialogContent>
    </Dialog>
  );
}

function ChangeEmailForm() {
  const form = useForm({
    resolver: zodResolver(changeEmailSchema),
    defaultValues: { email: "", password: "" },
  });
  const change = useMutation({
    ...changeEmailMutation(),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (change.isSuccess) {
    return (
      <>
        <DialogHeader>
          <DialogTitle>Check your inbox</DialogTitle>
          <DialogDescription>
            Open the link we sent to{" "}
            <strong className="text-foreground">{change.variables.body.email}</strong>. Your address
            changes when you confirm it there.
          </DialogDescription>
        </DialogHeader>
        <DialogClose asChild>
          <Button className="h-9">Done</Button>
        </DialogClose>
      </>
    );
  }
  return (
    <>
      <DialogHeader>
        <DialogTitle>Change email</DialogTitle>
        <DialogDescription>We send a link to the new address to confirm it.</DialogDescription>
      </DialogHeader>
      <form
        method="post"
        noValidate
        onSubmit={form.handleSubmit((body) => change.mutate({ body }))}
      >
        <FieldGroup>
          <TextField
            label="New email"
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...form.register("email")}
          />
          <PasswordField
            autoComplete="current-password"
            error={errors.password?.message}
            {...form.register("password")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <SubmitButton pending={change.isPending}>Send link</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
