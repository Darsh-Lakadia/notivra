"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FieldError, FieldGroup } from "@/components/ui/field";
import {
  createWorkspaceMutation,
  listWorkspacesQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

import { workspaceNameSchema } from "../schemas";

interface CreateWorkspaceDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateWorkspaceDialog({ open, onOpenChange }: CreateWorkspaceDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create a workspace</DialogTitle>
          <DialogDescription>A separate place for a team, a project or a group.</DialogDescription>
        </DialogHeader>
        <CreateWorkspaceForm onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

function CreateWorkspaceForm({ onDone }: { onDone: () => void }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const form = useForm({
    resolver: zodResolver(workspaceNameSchema),
    defaultValues: { name: "" },
  });
  const create = useMutation({
    ...createWorkspaceMutation(),
    onSuccess: ({ id }) => {
      router.push(`/w/${id}`);
      onDone();
      return queryClient.invalidateQueries({ queryKey: listWorkspacesQueryKey() });
    },
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  return (
    <form noValidate onSubmit={form.handleSubmit((body) => create.mutate({ body }))}>
      <FieldGroup>
        <TextField
          label="Name"
          placeholder="Acme"
          autoComplete="organization"
          error={errors.name?.message}
          {...form.register("name")}
        />
        <FieldError>{errors.root?.message}</FieldError>
        <SubmitButton pending={create.isPending}>Create workspace</SubmitButton>
      </FieldGroup>
    </form>
  );
}
