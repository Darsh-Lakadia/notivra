"use client";

import { SettingGroup, SettingRow } from "@/components/shared/setting";
import { useCurrentUser } from "@/features/auth";

import { ChangeEmailDialog } from "./change-email-dialog";
import { ChangePasswordDialog } from "./change-password-dialog";
import { DeleteAccountDialog } from "./delete-account-dialog";
import { ProfileForm } from "./profile-form";

export function AccountSettings() {
  const user = useCurrentUser();

  return (
    <>
      <SettingGroup title="Profile">
        <ProfileForm />
      </SettingGroup>
      <SettingGroup title="Login">
        <SettingRow label="Email" description={user.email}>
          <ChangeEmailDialog />
        </SettingRow>
        <SettingRow label="Password" description="You need it to log in and to change your email.">
          <ChangePasswordDialog />
        </SettingRow>
      </SettingGroup>
      <SettingGroup title="Delete account">
        <SettingRow
          label="Delete my account"
          description="Workspaces that other people use must be transferred or deleted first."
        >
          <DeleteAccountDialog />
        </SettingRow>
      </SettingGroup>
    </>
  );
}
