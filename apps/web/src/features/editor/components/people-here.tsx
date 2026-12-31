"use client";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { useCurrentUser } from "@/features/auth";

import { usePeopleHere } from "../hooks/use-people-here";

import { useDocumentSession } from "./document-session";

const SHOWN = 3;

/** The avatars of the others who have the page open. */
export function PeopleHere() {
  const { connection } = useDocumentSession();
  const user = useCurrentUser();
  const people = usePeopleHere(connection, user.id);
  if (people.length === 0) return null;
  const names = people.map(({ name }) => name).join(", ");

  return (
    <div
      role="group"
      aria-label={`Also here: ${names}`}
      title={names}
      className="mr-1 flex -space-x-1.5"
    >
      {people.slice(0, SHOWN).map((person) => (
        <PersonAvatar
          key={person.id}
          person={{ id: person.id, display_name: person.name }}
          className="size-6 ring-2 ring-background"
        />
      ))}
      {people.length > SHOWN && (
        <span className="grid size-6 place-items-center rounded-full bg-muted text-[0.65rem] font-medium text-muted-foreground ring-2 ring-background">
          +{people.length - SHOWN}
        </span>
      )}
    </div>
  );
}
