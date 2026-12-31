import { FileText, Table2 } from "lucide-react";

import { fileUrl } from "@/features/files";
import { cn } from "@/lib/utils";

interface PageIconProps {
  icon: string | null;
  /** An uploaded image, used instead of an emoji. */
  fileId?: string | null;
  /** Without an icon, a database looks like a table. */
  kind?: "page" | "database" | "row";
  className?: string;
}

/** The chosen emoji or image, or a sheet of paper. */
export function PageIcon({ icon, fileId, kind, className }: PageIconProps) {
  const Fallback = kind === "database" ? Table2 : FileText;
  return (
    <span
      aria-hidden
      className={cn("grid size-5 shrink-0 place-items-center text-base leading-none", className)}
    >
      {fileId ? (
        // Small, and the size is set here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={fileUrl(fileId)} alt="" className="size-[1.1em] rounded-[0.15em] object-cover" />
      ) : (
        (icon ?? <Fallback className="size-[1.1em] text-muted-foreground" />)
      )}
    </span>
  );
}
