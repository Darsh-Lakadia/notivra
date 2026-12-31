"use client";

import { ImageIcon, MoveVertical, Trash2, Upload } from "lucide-react";
import { type PointerEvent as ReactPointerEvent, type ReactNode, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { fileUrl } from "@/features/files";
import type { PageCover as Cover, PageResponse } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { useUpdatePage } from "../hooks/use-update-page";
import { useUploadImage } from "../hooks/use-upload-image";

type CoverPreset = NonNullable<Cover["preset"]>;

/** The app's own covers: calm colors that suit text in both themes. */
export const COVER_PRESETS: Record<CoverPreset, string> = {
  stone: "linear-gradient(135deg, #d6d3cd, #a8a39a)",
  sky: "linear-gradient(135deg, #a9d2f3, #5d9bd5)",
  sage: "linear-gradient(135deg, #c8dcc4, #7fa47a)",
  sand: "linear-gradient(135deg, #f2dfb8, #d9ad68)",
  rose: "linear-gradient(135deg, #f4c9d3, #d77a92)",
  dusk: "linear-gradient(135deg, #f6b38e, #8f6bb3)",
  meadow: "linear-gradient(135deg, #d9eea1, #4fa37a)",
  ocean: "linear-gradient(135deg, #7fd3d6, #2f5f9e)",
  ember: "linear-gradient(135deg, #f8cf6b, #d4552f)",
  night: "linear-gradient(135deg, #3a4a6b, #12172b)",
};
const PRESETS = Object.keys(COVER_PRESETS) as CoverPreset[];

export const randomPreset = (): CoverPreset =>
  PRESETS[Math.floor(Math.random() * PRESETS.length)] ?? "stone";

interface PageCoverProps {
  page: PageResponse;
  editable: boolean;
}

export function PageCover({ page, editable }: PageCoverProps) {
  const { mutate } = useUpdatePage(page.id);
  const { upload, preview } = useUploadImage(page.id);
  const [draft, setDraft] = useState<number | null>(null);
  const frame = useRef<HTMLDivElement>(null);
  const cover = page.cover;
  if (!cover && !preview) return null;

  const change = (next: Cover | null) =>
    mutate({ path: { page_id: page.id }, body: { cover: next } });
  const uploadCover = async () => {
    const fileId = await upload();
    if (fileId) change({ file_id: fileId, preset: null, position: 50 });
  };
  const position = draft ?? cover?.position ?? 50;
  const isRepositioning = draft !== null;

  const drag = (event: ReactPointerEvent) => {
    const box = frame.current?.getBoundingClientRect();
    if (!isRepositioning || !box) return;
    event.preventDefault();
    const startY = event.clientY;
    const start = position;
    const move = (moved: PointerEvent) => {
      // Moving the image down shows more of its top.
      const shift = ((moved.clientY - startY) / box.height) * 100;
      setDraft(Math.round(Math.min(100, Math.max(0, start - shift))));
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
  };

  return (
    <div
      ref={frame}
      className={cn(
        "group/cover relative h-[30vh] max-h-72 min-h-36 w-full overflow-hidden bg-muted",
        isRepositioning && "cursor-grab active:cursor-grabbing",
      )}
      style={cover?.preset ? { background: COVER_PRESETS[cover.preset] } : undefined}
      onPointerDown={drag}
    >
      {(preview ?? cover?.file_id) && (
        // A large picture of any size; Next's image component would need it known.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={preview ?? fileUrl(cover!.file_id!)}
          alt=""
          draggable={false}
          className="size-full object-cover select-none"
          style={{ objectPosition: `center ${position}%` }}
        />
      )}
      {editable && cover && (
        <div
          className={cn(
            "absolute right-3 bottom-3 flex gap-1 opacity-0 group-hover/cover:opacity-100 focus-within:opacity-100 pointer-coarse:opacity-100",
            isRepositioning && "opacity-100",
          )}
        >
          {isRepositioning ? (
            <>
              <span className="mr-1 self-center rounded-md bg-background/90 px-2 py-1 text-xs">
                Drag the image, or use the arrow keys
              </span>
              <Button
                size="sm"
                variant="secondary"
                aria-label="Move the image"
                onKeyDown={(event) => {
                  const step = { ArrowUp: 5, ArrowDown: -5 }[event.key];
                  if (!step) return;
                  event.preventDefault();
                  setDraft(Math.min(100, Math.max(0, position - step)));
                }}
              >
                <MoveVertical />
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setDraft(null)}>
                Cancel
              </Button>
              <Button
                size="sm"
                onClick={() => {
                  change({ ...cover, position });
                  setDraft(null);
                }}
              >
                Save position
              </Button>
            </>
          ) : (
            <>
              <CoverPicker
                onPreset={(preset) => change({ preset, file_id: null, position: 50 })}
                onUpload={() => void uploadCover()}
              >
                <Button size="sm" variant="secondary">
                  <ImageIcon />
                  Change cover
                </Button>
              </CoverPicker>
              {cover.file_id && (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setDraft(cover.position ?? 50)}
                >
                  <MoveVertical />
                  Reposition
                </Button>
              )}
              <Button
                size="sm"
                variant="secondary"
                aria-label="Remove cover"
                onClick={() => change(null)}
              >
                <Trash2 />
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

interface CoverPickerProps {
  children: ReactNode;
  onPreset: (preset: CoverPreset) => void;
  onUpload: () => void;
}

export function CoverPicker({ children, onPreset, onUpload }: CoverPickerProps) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent align="end" className="w-80 gap-3">
        <div className="grid grid-cols-5 gap-2" role="group" aria-label="Colors">
          {PRESETS.map((preset) => (
            <button
              key={preset}
              type="button"
              aria-label={`Cover: ${preset}`}
              className="h-10 rounded-md ring-offset-2 ring-offset-popover outline-none hover:ring-2 hover:ring-foreground/20 focus-visible:ring-2 focus-visible:ring-ring"
              style={{ background: COVER_PRESETS[preset] }}
              onClick={() => {
                onPreset(preset);
                setOpen(false);
              }}
            />
          ))}
        </div>
        <Button
          variant="outline"
          onClick={() => {
            setOpen(false);
            onUpload();
          }}
        >
          <Upload />
          Upload an image
        </Button>
      </PopoverContent>
    </Popover>
  );
}
