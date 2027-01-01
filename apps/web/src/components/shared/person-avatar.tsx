import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

// Each works with white text.
const COLORS = ["#9065b0", "#448361", "#b45f1a", "#337ea9", "#c14c8a", "#a8552f", "#5f6b7a"];

/** The color of a person, the same everywhere: in avatars and for their cursor. */
// The end of an ID is random. The beginning is a timestamp.
export const personColor = (id: string) => COLORS[parseInt(id.slice(-4), 16) % COLORS.length]!;

interface PersonAvatarProps {
  person: { id: string; display_name: string; avatar_id?: string | null };
  className?: string;
}

/** The person's picture, or their initials on a color that stays the same for them. */
export function PersonAvatar({ person, className }: PersonAvatarProps) {
  const words = person.display_name.split(/\s+/);
  const initials = [words[0], words.length > 1 ? words.at(-1) : ""]
    .map((word) => Array.from(word ?? "")[0] ?? "")
    .join("");
  const color = personColor(person.id);

  return (
    <Avatar className={cn("size-7", className)} aria-hidden>
      {person.avatar_id && (
        <AvatarImage src={`/api/v1/users/${person.id}/avatar/${person.avatar_id}`} alt="" />
      )}
      <AvatarFallback className="text-[0.7em] text-white" style={{ backgroundColor: color }}>
        {initials.toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
