"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Laptop, Smartphone } from "lucide-react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { SettingGroup, SettingRow } from "@/components/shared/setting";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { useFormatDate } from "@/features/auth";
import {
  listSessionsOptions,
  listSessionsQueryKey,
  revokeOtherSessionsMutation,
  revokeSessionMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { SessionResponse } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { describeDevice } from "../utils/describe-device";

export function DeviceSettings() {
  const queryClient = useQueryClient();
  const sessions = useQuery(listSessionsOptions());
  const reload = () => queryClient.invalidateQueries({ queryKey: listSessionsQueryKey() });
  const revokeOthers = useMutation({
    ...revokeOtherSessionsMutation(),
    onSuccess: () => {
      toast.success("Logged out of all other devices");
      return reload();
    },
    onError: toastError,
  });
  const devices = sessions.data?.data;

  return (
    <SettingGroup title="Devices where you are logged in">
      {devices && devices.length > 1 && (
        <SettingRow
          label="Other devices"
          description="Do this if you lost a device or see one you do not know."
        >
          <ConfirmDialog
            title="Log out of all other devices?"
            description="You stay logged in here. The other devices need your password again."
            action="Log out other devices"
            onConfirm={() => revokeOthers.mutate({})}
          >
            <Button variant="outline" disabled={revokeOthers.isPending}>
              Log out of all others
            </Button>
          </ConfirmDialog>
        </SettingRow>
      )}
      {sessions.isPending && <Skeleton className="h-12" />}
      {sessions.isError && !devices && <FieldError>{errorMessage(sessions.error)}</FieldError>}
      {devices && (
        <ul className="flex flex-col gap-1">
          {devices.map((device) => (
            <DeviceRow key={device.id} device={device} onRevoked={reload} />
          ))}
        </ul>
      )}
    </SettingGroup>
  );
}

function DeviceRow({
  device,
  onRevoked,
}: {
  device: SessionResponse;
  onRevoked: () => Promise<void>;
}) {
  const formatDate = useFormatDate({ dateStyle: "medium", timeStyle: "short" });
  const revoke = useMutation({
    ...revokeSessionMutation(),
    onSuccess: onRevoked,
    onError: toastError,
  });
  const { name, isMobile } = describeDevice(device.user_agent);
  const Icon = isMobile ? Smartphone : Laptop;
  const lastSeen = device.is_current
    ? "This device"
    : `Last active ${formatDate(device.last_seen_at)}`;

  return (
    <li className="flex items-center gap-3 py-2">
      <Icon aria-hidden className="size-5 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <p className="text-sm">{name}</p>
        <p className="truncate text-[0.8125rem] text-muted-foreground">
          {device.ip ? `${lastSeen}, IP address ${device.ip}` : lastSeen}
        </p>
      </div>
      {!device.is_current && (
        <Button
          variant="outline"
          size="sm"
          aria-label={`Log out ${name}`}
          disabled={revoke.isPending}
          onClick={() => revoke.mutate({ path: { session_id: device.id } })}
        >
          Log out
        </Button>
      )}
    </li>
  );
}
