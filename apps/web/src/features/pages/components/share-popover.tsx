"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Globe, Link2, Lock, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useWorkspace } from "@/features/workspaces";
import {
  getSharingOptions,
  getSharingQueryKey,
  listMembersOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import {
  createShareLink,
  removePermission,
  revokeShareLink,
  setInheritance,
  setPermission,
} from "@/lib/api/generated/sdk.gen";
import type {
  AccessLevel,
  NewShareLink,
  PermissionEntry,
  SharingResponse,
} from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { refreshPages } from "../cache";
import { titleOf } from "../utils/page";

type Level = PermissionEntry["access_level"];

const LEVELS: { value: Level; label: string; description: string }[] = [
  { value: "full_access", label: "Full access", description: "Edit, share and delete" },
  { value: "can_edit", label: "Can edit", description: "Change the content" },
  { value: "can_comment", label: "Can comment", description: "Read and comment" },
  { value: "can_view", label: "Can view", description: "Only read" },
];
const REMOVE = "remove";
const labelOf = (level: AccessLevel) =>
  LEVELS.find((item) => item.value === level)?.label ?? "No access";

const EXPIRY: { value: string; label: string; days: number | null }[] = [
  { value: "never", label: "Never expires", days: null },
  { value: "1", label: "Expires in a day", days: 1 },
  { value: "7", label: "Expires in a week", days: 7 },
  { value: "30", label: "Expires in 30 days", days: 30 },
];

interface SharePopoverProps {
  pageId: string;
  /** Whether the user can change who has access. */
  canManage: boolean;
}

/** Who can open the page, and links that anyone can read it with. */
export function SharePopover({ pageId, canManage }: SharePopoverProps) {
  const [open, setOpen] = useState(false);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="sm" className="h-7 px-2 font-normal">
          Share
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[26rem] p-0" aria-label="Share">
        {open && <ShareContent pageId={pageId} canManage={canManage} />}
      </PopoverContent>
    </Popover>
  );
}

function ShareContent({ pageId, canManage }: SharePopoverProps) {
  const workspace = useWorkspace();
  const queryClient = useQueryClient();
  const sharingKey = getSharingQueryKey({ path: { page_id: pageId } });
  const sharing = useQuery({ ...getSharingOptions({ path: { page_id: pageId } }), staleTime: 0 });

  const changed = async (next?: SharingResponse) => {
    if (next) queryClient.setQueryData(sharingKey, next);
    else await queryClient.invalidateQueries({ queryKey: sharingKey });
    // What the user may do, and the sidebar, can change with it.
    await refreshPages(queryClient, workspace.id);
  };
  const share = useMutation({
    mutationFn: (body: { user_id: string | null; access_level: Level }) =>
      setPermission({ path: { page_id: pageId }, body, throwOnError: true }),
    onSuccess: ({ data }) => changed(data),
    onError: toastError,
  });
  const unshare = useMutation({
    mutationFn: (permissionId: string) =>
      removePermission({
        path: { page_id: pageId, permission_id: permissionId },
        throwOnError: true,
      }),
    onSuccess: () => changed(),
    onError: toastError,
  });
  const inherit = useMutation({
    mutationFn: (inheritPermissions: boolean) =>
      setInheritance({
        path: { page_id: pageId },
        body: { inherit_permissions: inheritPermissions },
        throwOnError: true,
      }),
    onSuccess: ({ data }) => changed(data),
    onError: toastError,
  });

  if (sharing.isPending) return <p className="p-4 text-sm text-muted-foreground">Loading…</p>;
  if (sharing.isError)
    return (
      <p role="alert" className="p-4 text-sm text-destructive">
        {errorMessage(sharing.error)}
      </p>
    );
  const data = sharing.data;
  const everyone = data.entries.find((entry) => entry.user === null);
  const people = data.entries.filter((entry) => entry.user !== null);
  const restricted = !data.inherit_permissions || data.restricted_by !== null;
  const membersAccess: AccessLevel = everyone
    ? everyone.access_level
    : restricted
      ? "none"
      : data.member_default_access;

  return (
    <div className="flex flex-col">
      <section aria-label="People" className="flex flex-col gap-3 p-4">
        {canManage && (
          <InvitePerson
            exclude={people.map((entry) => entry.user!.id)}
            onInvite={(userId, level) => share.mutate({ user_id: userId, access_level: level })}
          />
        )}
        <ul className="flex flex-col gap-1">
          <li className="flex items-center gap-2.5">
            <span className="grid size-7 place-items-center rounded-full bg-muted">
              <Users aria-hidden className="size-4 text-muted-foreground" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm">Everyone at {workspace.name}</span>
              <span className="block truncate text-xs text-muted-foreground">
                {restricted && !everyone
                  ? "Only the people invited can open it"
                  : everyone?.inherited_from
                    ? `From ${titleOf(everyone.inherited_from)}`
                    : "Members, not guests"}
              </span>
            </span>
            <LevelPicker
              label={`Access for everyone at ${workspace.name}`}
              value={membersAccess}
              disabled={!canManage || Boolean(everyone?.inherited_from)}
              canRemove={Boolean(everyone && !everyone.inherited_from)}
              onChange={(level) => share.mutate({ user_id: null, access_level: level })}
              onRemove={() => everyone && unshare.mutate(everyone.id)}
            />
          </li>
          {people.map((entry) => (
            <li key={entry.id} className="flex items-center gap-2.5">
              <PersonAvatar person={entry.user!} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm">{entry.user!.display_name}</span>
                <span className="block truncate text-xs text-muted-foreground">
                  {entry.inherited_from
                    ? `From ${titleOf(entry.inherited_from)}`
                    : entry.user!.email}
                </span>
              </span>
              <LevelPicker
                label={`Access for ${entry.user!.display_name}`}
                value={entry.access_level}
                disabled={!canManage || Boolean(entry.inherited_from)}
                canRemove={!entry.inherited_from}
                onChange={(level) => share.mutate({ user_id: entry.user!.id, access_level: level })}
                onRemove={() => unshare.mutate(entry.id)}
              />
            </li>
          ))}
        </ul>
        {canManage && (
          <label className="flex items-start gap-3 rounded-md bg-muted/60 p-2.5 text-sm">
            <Lock aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
            <span className="flex-1">
              <span className="block">Only people invited</span>
              <span className="block text-xs text-muted-foreground">
                {data.restricted_by && data.inherit_permissions
                  ? `Already limited by ${titleOf(data.restricted_by)}, above this page.`
                  : "Access from the pages above stops here. You keep full access."}
              </span>
            </span>
            <Switch
              checked={!data.inherit_permissions}
              disabled={inherit.isPending}
              onCheckedChange={(checked) => inherit.mutate(!checked)}
              aria-label="Only people invited"
            />
          </label>
        )}
      </section>
      {data.links && <PublicLinks pageId={pageId} links={data.links} onChange={() => changed()} />}
      <footer className="flex items-center gap-2 border-t px-4 py-2.5">
        <span className="flex-1 text-xs text-muted-foreground">
          The page&apos;s address works for everyone who has access.
        </span>
        <CopyButton label="Copy link" text={() => window.location.href.split(/[?#]/)[0]!} />
      </footer>
    </div>
  );
}

function InvitePerson({
  exclude,
  onInvite,
}: {
  exclude: string[];
  onInvite: (userId: string, level: Level) => void;
}) {
  const workspace = useWorkspace();
  const [person, setPerson] = useState("");
  const [level, setLevel] = useState<Level>("can_edit");
  const members = useQuery(listMembersOptions({ path: { workspace_id: workspace.id } }));
  const choices = (members.data?.data ?? []).filter(({ user }) => !exclude.includes(user.id));

  return (
    <form
      className="flex gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (!person) return;
        onInvite(person, level);
        setPerson("");
      }}
    >
      <Select value={person} onValueChange={setPerson}>
        <SelectTrigger aria-label="Person to invite" className="min-w-0 flex-1">
          <SelectValue placeholder="Add a person…" />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          {choices.length === 0 && (
            <p className="px-2 py-1.5 text-sm text-muted-foreground">
              Everyone in the workspace has access already. Invite people in Settings.
            </p>
          )}
          {choices.map(({ user, role }) => (
            <SelectItem key={user.id} value={user.id}>
              {user.display_name}
              <span className="text-xs text-muted-foreground">
                {role === "guest" ? "Guest" : user.email}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select value={level} onValueChange={(next) => setLevel(next as Level)}>
        <SelectTrigger aria-label="Access to give" className="w-32">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="end">
          {LEVELS.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Button type="submit" size="sm" className="h-8" disabled={!person}>
        Invite
      </Button>
    </form>
  );
}

interface LevelPickerProps {
  label: string;
  value: AccessLevel;
  disabled: boolean;
  canRemove: boolean;
  onChange: (level: Level) => void;
  onRemove: () => void;
}

function LevelPicker({ label, value, disabled, canRemove, onChange, onRemove }: LevelPickerProps) {
  if (disabled) {
    return <span className="shrink-0 px-2 text-xs text-muted-foreground">{labelOf(value)}</span>;
  }
  return (
    <Select
      value={value === "none" ? "" : value}
      onValueChange={(next) => (next === REMOVE ? onRemove() : onChange(next as Level))}
    >
      <SelectTrigger
        size="sm"
        aria-label={label}
        className="shrink-0 border-none text-xs text-muted-foreground shadow-none"
      >
        <SelectValue placeholder="No access" />
      </SelectTrigger>
      <SelectContent position="popper" align="end" className="w-60">
        {LEVELS.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            <span className="flex flex-col">
              <span>{item.label}</span>
              <span className="text-xs text-muted-foreground">{item.description}</span>
            </span>
          </SelectItem>
        ))}
        {canRemove && (
          <>
            <SelectSeparator />
            <SelectItem value={REMOVE} className="text-destructive">
              Remove
            </SelectItem>
          </>
        )}
      </SelectContent>
    </Select>
  );
}

interface PublicLinksProps {
  pageId: string;
  links: NonNullable<SharingResponse["links"]>;
  onChange: () => Promise<void>;
}

function PublicLinks({ pageId, links, onChange }: PublicLinksProps) {
  const [subpages, setSubpages] = useState(true);
  const [expiry, setExpiry] = useState("never");
  const [created, setCreated] = useState<NewShareLink | null>(null);
  const create = useMutation({
    mutationFn: () => {
      const days = EXPIRY.find((item) => item.value === expiry)?.days ?? null;
      return createShareLink({
        path: { page_id: pageId },
        body: {
          include_subpages: subpages,
          expires_at: days ? new Date(Date.now() + days * 24 * 3600 * 1000).toISOString() : null,
        },
        throwOnError: true,
      });
    },
    onSuccess: async ({ data }) => {
      setCreated(data);
      await onChange();
    },
    onError: toastError,
  });
  const revoke = useMutation({
    mutationFn: (linkId: string) =>
      revokeShareLink({ path: { link_id: linkId }, throwOnError: true }),
    onSuccess: async (_, linkId) => {
      if (created?.id === linkId) setCreated(null);
      toast("The link no longer works");
      await onChange();
    },
    onError: toastError,
  });

  return (
    <section aria-label="Publish to the web" className="flex flex-col gap-3 border-t p-4">
      <div className="flex items-center gap-2">
        <Globe aria-hidden className="size-4 text-muted-foreground" />
        <h3 className="text-sm font-medium">Publish to the web</h3>
      </div>
      <p className="text-xs text-muted-foreground">
        Anyone with a link can read the page without an account. Pages that are only for people
        invited are never shown.
      </p>
      {created && <CreatedLink link={created} />}
      {links.length > 0 && (
        <ul className="flex flex-col gap-1" aria-label="Links">
          {links.map((link) => (
            <li key={link.id} className="flex items-center gap-2 text-sm">
              <Link2 aria-hidden className="size-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 truncate">
                {link.include_subpages ? "With the pages inside" : "This page only"}
                <span className="text-xs text-muted-foreground">
                  {" "}
                  ·{" "}
                  {link.expires_at
                    ? `until ${new Date(link.expires_at).toLocaleDateString()}`
                    : "no end date"}
                </span>
              </span>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Stop this link"
                title="Stop this link"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate(link.id)}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={subpages} onCheckedChange={setSubpages} size="sm" />
          Include the pages inside
        </label>
        <Select value={expiry} onValueChange={setExpiry}>
          <SelectTrigger size="sm" aria-label="When the link expires" className="ml-auto">
            <SelectValue />
          </SelectTrigger>
          <SelectContent position="popper" align="end">
            {EXPIRY.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Button size="sm" disabled={create.isPending} onClick={() => create.mutate()}>
        Create a link
      </Button>
    </section>
  );
}

function CopyButton({ label, text }: { label: string; text: () => string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      size="sm"
      variant="outline"
      className="h-7"
      onClick={async () => {
        await navigator.clipboard.writeText(text());
        setCopied(true);
      }}
    >
      {copied ? <Check /> : <Copy />}
      {copied ? "Copied" : label}
    </Button>
  );
}

function CreatedLink({ link }: { link: NewShareLink }) {
  const url = `${window.location.origin}/share/${link.token}`;

  return (
    <div className="flex flex-col gap-1.5 rounded-md border bg-muted/40 p-2">
      <div className="flex items-center gap-2">
        <input
          readOnly
          value={url}
          aria-label="The new link"
          onFocus={(event) => event.target.select()}
          className="min-w-0 flex-1 bg-transparent text-xs outline-none"
        />
        <CopyButton label="Copy" text={() => url} />
      </div>
      <p className="text-xs text-muted-foreground">
        Copy it now. It is shown only once, so that nobody can read it from here later.
      </p>
    </div>
  );
}
