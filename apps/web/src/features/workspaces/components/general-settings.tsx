"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmojiPicker } from "@/components/shared/emoji-picker";
import { SettingGroup, SettingRow } from "@/components/shared/setting";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useCurrentUser } from "@/features/auth";
import {
  deleteWorkspaceMutation,
  removeMemberMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { UpdateWorkspaceRequest } from "@/lib/api/generated/types.gen";
import { showError } from "@/lib/form-errors";
import { toastError } from "@/lib/toast-error";

import { useUpdateWorkspace } from "../hooks/use-update-workspace";
import { useWorkspace } from "../hooks/use-workspace";
import { workspaceNameSchema } from "../schemas";
import { isManager } from "../utils/permissions";

import { WorkspaceIcon } from "./workspace-icon";

type DefaultAccess = NonNullable<UpdateWorkspaceRequest["member_default_access"]>;

const ACCESS: { value: DefaultAccess; label: string }[] = [
  { value: "full_access", label: "Edit and share" },
  { value: "can_edit", label: "Edit" },
  { value: "can_comment", label: "Comment" },
  { value: "can_view", label: "View" },
];

// Loads the page again, so that nothing from the workspace stays in memory.
const goHome = () => window.location.replace("/home");

export function GeneralSettings() {
  const workspace = useWorkspace();
  const update = useUpdateWorkspace();
  const path = { workspace_id: workspace.id };
  const change = (body: UpdateWorkspaceRequest) =>
    update.mutate({ path, body }, { onError: toastError });

  if (!isManager(workspace.role)) {
    return (
      <>
        <SettingGroup title="Workspace">
          <SettingRow label={workspace.name} description="Only admins can change these settings." />
        </SettingGroup>
        <LeaveWorkspace />
      </>
    );
  }
  return (
    <>
      <SettingGroup title="Workspace">
        <div className="flex items-start gap-4">
          <EmojiPicker
            onSelect={(icon) => change({ icon })}
            onRemove={workspace.icon ? () => change({ icon: null }) : undefined}
          >
            <Button
              variant="outline"
              className="mt-1 size-14 text-3xl"
              aria-label="Change workspace icon"
            >
              <WorkspaceIcon workspace={workspace} className="size-9 text-3xl" />
            </Button>
          </EmojiPicker>
          <NameForm />
        </div>
      </SettingGroup>
      {!workspace.is_personal && (
        <SettingGroup title="Members">
          <SettingRow
            label="Access to shared pages"
            htmlFor="default-access"
            description="What members can do with pages that are shared with the whole workspace."
          >
            <Select
              value={workspace.member_default_access}
              onValueChange={(value) => change({ member_default_access: value as DefaultAccess })}
            >
              <SelectTrigger id="default-access" className="w-44">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {ACCESS.map(({ value, label }) => (
                  <SelectItem key={value} value={value}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </SettingRow>
          <SettingRow
            label="Members can invite people"
            htmlFor="members-can-invite"
            description="When this is off, only admins can."
          >
            <Switch
              id="members-can-invite"
              checked={workspace.members_can_invite}
              onCheckedChange={(checked) => change({ members_can_invite: checked })}
            />
          </SettingRow>
        </SettingGroup>
      )}
      {workspace.role === "owner" ? <DeleteWorkspace /> : <LeaveWorkspace />}
    </>
  );
}

function NameForm() {
  const workspace = useWorkspace();
  const update = useUpdateWorkspace();
  const form = useForm({
    resolver: zodResolver(workspaceNameSchema),
    values: { name: workspace.name },
  });
  const { errors, isDirty } = form.formState;

  return (
    <form
      noValidate
      className="flex flex-1 items-start gap-4"
      onSubmit={form.handleSubmit((body) =>
        update.mutate(
          { path: { workspace_id: workspace.id }, body },
          {
            onSuccess: () => toast.success("Name saved"),
            onError: (error) => showError(form, error),
          },
        ),
      )}
    >
      <div className="max-w-64 flex-1">
        <TextField
          label="Name"
          autoComplete="off"
          error={errors.name?.message ?? errors.root?.message}
          {...form.register("name")}
        />
      </div>
      {isDirty && (
        <SubmitButton pending={update.isPending} className="mt-7 w-auto px-3">
          Save
        </SubmitButton>
      )}
    </form>
  );
}

function LeaveWorkspace() {
  const workspace = useWorkspace();
  const user = useCurrentUser();
  const leave = useMutation({
    ...removeMemberMutation(),
    onSuccess: goHome,
    onError: toastError,
  });

  return (
    <SettingGroup title="Leave workspace">
      <SettingRow label="Leave this workspace" description="Someone must invite you to come back.">
        <ConfirmDialog
          title={`Leave ${workspace.name}?`}
          description="You lose access to its pages until someone invites you again."
          action="Leave workspace"
          onConfirm={() => leave.mutate({ path: { workspace_id: workspace.id, user_id: user.id } })}
        >
          <Button variant="destructive" disabled={leave.isPending}>
            Leave workspace
          </Button>
        </ConfirmDialog>
      </SettingRow>
    </SettingGroup>
  );
}

function DeleteWorkspace() {
  const workspace = useWorkspace();
  const remove = useMutation({
    ...deleteWorkspaceMutation(),
    onSuccess: goHome,
    onError: toastError,
  });

  if (workspace.is_personal) {
    return (
      <p className="text-[0.8125rem] text-muted-foreground">
        This is your personal workspace. It is deleted together with your account.
      </p>
    );
  }
  return (
    <SettingGroup title="Delete workspace">
      <SettingRow
        label="Delete this workspace"
        description="Nobody can open it anymore. You can restore it for 30 days."
      >
        <ConfirmDialog
          title={`Delete ${workspace.name}?`}
          description="All members lose access now. After 30 days everything in it is deleted for good."
          action="Delete workspace"
          onConfirm={() => remove.mutate({ path: { workspace_id: workspace.id } })}
        >
          <Button variant="destructive" disabled={remove.isPending}>
            Delete workspace
          </Button>
        </ConfirmDialog>
      </SettingRow>
    </SettingGroup>
  );
}
