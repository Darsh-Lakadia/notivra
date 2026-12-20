"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  inviteMemberMutation,
  listInvitationsInfiniteQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { InviteRequest } from "@/lib/api/generated/types.gen";
import { showError } from "@/lib/form-errors";

import { useWorkspace } from "../hooks/use-workspace";
import { inviteSchema } from "../schemas";
import { invitableRoles, ROLES } from "../utils/permissions";

export function InviteForm() {
  const workspace = useWorkspace();
  const queryClient = useQueryClient();
  const path = { workspace_id: workspace.id };
  const form = useForm<InviteRequest>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { email: "", role: "member" },
  });
  const invite = useMutation({
    ...inviteMemberMutation(),
    onSuccess: ({ email }) => {
      toast.success(`Invitation sent to ${email}`);
      form.resetField("email");
      return queryClient.invalidateQueries({
        queryKey: listInvitationsInfiniteQueryKey({ path }),
      });
    },
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  return (
    <form
      noValidate
      className="flex flex-wrap items-start gap-2"
      onSubmit={form.handleSubmit((body) => invite.mutate({ path, body }))}
    >
      <div className="min-w-52 flex-1">
        <TextField
          label="Invite by email"
          type="email"
          placeholder="name@example.com"
          autoComplete="off"
          error={errors.email?.message ?? errors.root?.message}
          {...form.register("email")}
        />
      </div>
      <Controller
        control={form.control}
        name="role"
        render={({ field }) => (
          <Select value={field.value} onValueChange={field.onChange}>
            <SelectTrigger aria-label="Role" className="mt-7 w-28 data-[size=default]:h-9">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {invitableRoles(workspace.role).map((role) => (
                <SelectItem key={role} value={role}>
                  {ROLES[role].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      />
      <SubmitButton pending={invite.isPending} className="mt-7 w-auto px-3">
        Invite
      </SubmitButton>
    </form>
  );
}
