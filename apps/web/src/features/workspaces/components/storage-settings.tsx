"use client";

import { useQuery } from "@tanstack/react-query";

import { SettingGroup } from "@/components/shared/setting";
import { Skeleton } from "@/components/ui/skeleton";
import { formatSize } from "@/features/files";
import { getStorageUsageOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { StorageKind } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { useWorkspace } from "../hooks/use-workspace";

const KINDS: Record<StorageKind["kind"], { label: string; color: string }> = {
  image: { label: "Images", color: "bg-sky-500" },
  video: { label: "Videos", color: "bg-violet-500" },
  audio: { label: "Audio", color: "bg-amber-500" },
  pdf: { label: "PDFs", color: "bg-rose-500" },
  other: { label: "Other files", color: "bg-zinc-400" },
};

/** What the files of the workspace take up. For owners and admins. */
export function StorageSettings() {
  const workspace = useWorkspace();
  const usage = useQuery({
    ...getStorageUsageOptions({ path: { workspace_id: workspace.id } }),
    staleTime: 0,
  });

  if (usage.isPending) return <Skeleton className="h-40 w-full" />;
  if (usage.isError)
    return (
      <p role="alert" className="text-sm text-destructive">
        {errorMessage(usage.error)}
      </p>
    );
  const { size_bytes: total, count, by_kind: kinds, largest } = usage.data;

  return (
    <>
      <SettingGroup title="Storage">
        <div>
          <p className="text-2xl font-semibold tracking-tight">{formatSize(total)}</p>
          <p className="text-[0.8125rem] text-muted-foreground">
            {count === 0
              ? "No files uploaded yet."
              : `In ${count.toLocaleString()} ${count === 1 ? "file" : "files"} on the pages of ${workspace.name}. Files that no page shows any more are deleted after a week.`}
          </p>
        </div>
        {total > 0 && (
          <>
            <div
              className="flex h-2 w-full overflow-hidden rounded-full bg-muted"
              role="img"
              aria-label={kinds
                .map((kind) => `${KINDS[kind.kind].label}: ${formatSize(kind.size_bytes)}`)
                .join(", ")}
            >
              {kinds.map((kind) => (
                <div
                  key={kind.kind}
                  className={KINDS[kind.kind].color}
                  style={{ width: `${(kind.size_bytes / total) * 100}%` }}
                />
              ))}
            </div>
            <ul className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
              {kinds.map((kind) => (
                <li key={kind.kind} className="flex items-center gap-2">
                  <span aria-hidden className={`size-2.5 rounded-full ${KINDS[kind.kind].color}`} />
                  <span>{KINDS[kind.kind].label}</span>
                  <span className="ml-auto text-muted-foreground tabular-nums">
                    {formatSize(kind.size_bytes)}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </SettingGroup>
      {largest.length > 0 && (
        <SettingGroup title="Largest files">
          <ul className="-mt-2 flex flex-col text-sm">
            {largest.map((file) => (
              <li key={file.id} className="flex items-center gap-3 border-b py-2 last:border-b-0">
                <span className="min-w-0 flex-1 truncate">{file.name}</span>
                <span className="shrink-0 text-muted-foreground tabular-nums">
                  {formatSize(file.size_bytes)}
                </span>
              </li>
            ))}
          </ul>
        </SettingGroup>
      )}
    </>
  );
}
