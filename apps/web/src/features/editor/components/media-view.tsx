"use client";

import { type NodeViewProps, NodeViewWrapper } from "@tiptap/react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Captions,
  Download,
  Expand,
  ImageIcon,
  Link,
  Upload,
  Video,
} from "lucide-react";
import { type PointerEvent as ReactPointerEvent, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  downloadUrl,
  fileUrl,
  IMAGE_TYPES,
  pickFiles,
  useFile,
  useUpload,
  VIDEO_TYPES,
} from "@/features/files";
import { getProblem } from "@/lib/api/problem";
import { cn } from "@/lib/utils";

import { insertFiles, rangeOf, takePickerRequest } from "../utils/insert-files";

import { useDocumentSession } from "./document-session";
import { UploadStatus } from "./upload-status";

const MIN_WIDTH = 15;

/** Images and videos. */
export function MediaView(props: NodeViewProps) {
  const { fileId, src } = props.node.attrs as { fileId: string | null; src: string | null };
  return (
    <NodeViewWrapper className="media-block" data-drag-handle>
      {fileId || src ? <Media {...props} /> : <EmptyMedia {...props} />}
    </NodeViewWrapper>
  );
}

type Align = "left" | "center" | "right";

function Media({ node, editor, getPos, selected, updateAttributes, deleteNode }: NodeViewProps) {
  const attrs = node.attrs as {
    fileId: string | null;
    src: string | null;
    caption: string;
    width: number | null;
    align: Align;
    ratio: number | null;
  };
  const isVideo = node.type.name === "video";
  const editable = editor.isEditable;
  const upload = useUpload(attrs.fileId);
  const [broken, setBroken] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [draftWidth, setDraftWidth] = useState<number | null>(null);
  const [showCaption, setShowCaption] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  // Somebody else may still be uploading it, or it is gone.
  const file = useFile(attrs.fileId, { enabled: broken && !upload });
  const pending = file.data?.content_type === null;
  if (broken && file.data?.content_type) {
    setBroken(false);
    setAttempt(attempt + 1);
  }

  const source =
    upload && upload.status !== "done"
      ? upload.preview
      : attrs.fileId
        ? `${fileUrl(attrs.fileId)}${attempt ? `?attempt=${attempt}` : ""}`
        : (attrs.src ?? "");
  const width = draftWidth ?? attrs.width;

  /** Remembered without an undo step: it only describes the file. */
  const rememberRatio = (ratio: number) => {
    const position = getPos();
    if (!editable || attrs.ratio || !Number.isFinite(ratio) || typeof position !== "number") return;
    editor.view.dispatch(
      editor.state.tr
        .setNodeAttribute(position, "ratio", Math.round(ratio * 1000) / 1000)
        .setMeta("addToHistory", false),
    );
  };

  const startResize = (side: 1 | -1) => (event: ReactPointerEvent) => {
    const box = frame.current;
    const column = box?.parentElement;
    if (!box || !column) return;
    event.preventDefault();
    const startX = event.clientX;
    const start = box.getBoundingClientRect().width;
    const factor = attrs.align === "center" ? 2 : 1;
    let next = attrs.width ?? (start / column.clientWidth) * 100;
    const move = (moved: PointerEvent) => {
      const pixels = start + side * (moved.clientX - startX) * factor;
      next = Math.round(Math.min(100, Math.max(MIN_WIDTH, (pixels / column.clientWidth) * 100)));
      setDraftWidth(next);
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      setDraftWidth(null);
      updateAttributes({ width: next });
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
  };

  const missing = broken && !pending && (file.isError || file.data);
  const isGone = getProblem(file.error)?.status === 404;

  return (
    <figure
      className="flex flex-col"
      style={{
        alignItems:
          attrs.align === "left" ? "flex-start" : attrs.align === "right" ? "flex-end" : "center",
      }}
    >
      <div
        ref={frame}
        className={cn(
          "group/media relative max-w-full rounded-md",
          selected && "ring-2 ring-ring/60 ring-offset-2 ring-offset-background",
        )}
        style={{ width: width ? `${width}%` : undefined }}
      >
        {broken ? (
          <div
            className="grid min-h-32 w-full place-items-center rounded-md bg-muted p-6 text-center text-sm text-muted-foreground"
            style={{ aspectRatio: attrs.ratio ?? undefined }}
          >
            {pending
              ? "Somebody is still uploading this file…"
              : missing
                ? isGone || !attrs.fileId
                  ? "This file was deleted, or you have no access to it."
                  : "The file could not be loaded."
                : "Loading…"}
          </div>
        ) : isVideo ? (
          <video
            key={source}
            src={source}
            controls
            preload="metadata"
            className="block w-full rounded-md bg-black"
            style={{ aspectRatio: attrs.ratio ?? undefined }}
            onLoadedMetadata={({ currentTarget: video }) =>
              rememberRatio(video.videoWidth / video.videoHeight)
            }
            onError={() => setBroken(true)}
          />
        ) : (
          // The size is not known before it loads, and the file is not one of Next's images.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={source}
            src={source}
            alt={attrs.caption}
            draggable={false}
            className="block h-auto w-full rounded-md"
            style={{ aspectRatio: attrs.ratio ?? undefined }}
            onLoad={({ currentTarget: image }) =>
              rememberRatio(image.naturalWidth / image.naturalHeight)
            }
            onError={() => setBroken(true)}
            onDoubleClick={() => setZoomed(true)}
            onClick={() => !editable && setZoomed(true)}
          />
        )}
        {upload && (
          <UploadStatus
            upload={upload}
            onRemove={deleteNode}
            className={upload.status === "failed" ? "mt-2" : "absolute bottom-2 left-2"}
          />
        )}
        {!broken && (
          <div className="media-toolbar absolute top-2 right-2 flex items-center gap-0.5 rounded-md bg-background/90 p-0.5 shadow-sm ring-1 ring-foreground/10 backdrop-blur">
            {editable && (
              <>
                {(["left", "center", "right"] as const).map((align) => {
                  const Icon = { left: AlignLeft, center: AlignCenter, right: AlignRight }[align];
                  return (
                    <Button
                      key={align}
                      variant="ghost"
                      size="icon-xs"
                      aria-label={`Align ${align}`}
                      aria-pressed={attrs.align === align}
                      className="aria-pressed:bg-accent"
                      onClick={() => updateAttributes({ align })}
                    >
                      <Icon />
                    </Button>
                  );
                })}
                <Button
                  variant="ghost"
                  size="icon-xs"
                  aria-label="Caption"
                  onClick={() => setShowCaption(true)}
                >
                  <Captions />
                </Button>
              </>
            )}
            {!isVideo && (
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label="View full size"
                onClick={() => setZoomed(true)}
              >
                <Expand />
              </Button>
            )}
            {attrs.fileId && upload?.status !== "uploading" && (
              <Button variant="ghost" size="icon-xs" aria-label="Download" asChild>
                <a href={downloadUrl(attrs.fileId)} download>
                  <Download />
                </a>
              </Button>
            )}
          </div>
        )}
        {editable &&
          !broken &&
          ([-1, 1] as const).map((side) => (
            <div
              key={side}
              aria-hidden
              className={cn(
                "media-resize absolute inset-y-0 flex w-3 cursor-ew-resize items-center justify-center",
                side < 0 ? "left-0" : "right-0",
              )}
              onPointerDown={startResize(side)}
            >
              <span className="h-10 w-1 rounded-full bg-background/90 shadow ring-1 ring-foreground/20" />
            </div>
          ))}
      </div>
      {(attrs.caption || showCaption) && (
        <Caption
          value={attrs.caption}
          editable={editable}
          autoFocus={showCaption && !attrs.caption}
          onChange={(caption) => updateAttributes({ caption })}
          onDone={() => setShowCaption(false)}
          width={width}
        />
      )}
      <Dialog open={zoomed} onOpenChange={setZoomed}>
        <DialogContent className="w-auto max-w-[95vw] bg-transparent p-0 ring-0 sm:max-w-[95vw]">
          <DialogTitle className="sr-only">{attrs.caption || "Image"}</DialogTitle>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={source}
            alt={attrs.caption}
            className="max-h-[90vh] max-w-[95vw] rounded-md object-contain"
          />
        </DialogContent>
      </Dialog>
    </figure>
  );
}

interface CaptionProps {
  value: string;
  editable: boolean;
  autoFocus: boolean;
  onChange: (value: string) => void;
  onDone: () => void;
  width: number | null;
}

/** Saved when the field is left, so that other people do not see every key. */
function Caption({ value, editable, autoFocus, onChange, onDone, width }: CaptionProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const style = { width: width ? `${width}%` : undefined };
  if (!editable) {
    return (
      <figcaption className="mt-1.5 max-w-full text-sm text-muted-foreground" style={style}>
        {value}
      </figcaption>
    );
  }
  const commit = () => {
    if (draft !== null && draft !== value) onChange(draft.trim());
    setDraft(null);
    onDone();
  };
  return (
    <input
      aria-label="Caption"
      placeholder="Write a caption"

      autoFocus={autoFocus}
      value={draft ?? value}
      maxLength={500}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === "Escape") event.currentTarget.blur();
      }}
      className="mt-1.5 max-w-full bg-transparent text-sm text-muted-foreground outline-none placeholder:text-muted-foreground/60"
      style={style}
    />
  );
}

/** An image or video block that waits for its file. */
function EmptyMedia({ node, editor, getPos, updateAttributes }: NodeViewProps) {
  const { pageId } = useDocumentSession();
  const isVideo = node.type.name === "video";
  const [open, setOpen] = useState(takePickerRequest);
  const [link, setLink] = useState("");
  const label = isVideo ? "Add a video" : "Add an image";
  const Icon = isVideo ? Video : ImageIcon;

  const upload = async () => {
    setOpen(false);
    const files = await pickFiles({ accept: (isVideo ? VIDEO_TYPES : IMAGE_TYPES).join(",") });
    const position = getPos();
    if (files.length && typeof position === "number") {
      insertFiles(editor, pageId, files, rangeOf(node, position));
    }
  };
  const isValidLink = /^https:\/\/\S+$/i.test(link.trim());

  if (!editor.isEditable) {
    return (
      <div className="flex items-center gap-2 rounded-md bg-muted px-3 py-3 text-sm text-muted-foreground">
        <Icon className="size-4" />
        {isVideo ? "No video yet" : "No image yet"}
      </div>
    );
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="flex w-full items-center gap-2 rounded-md bg-muted px-3 py-3 text-left text-sm text-muted-foreground outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
        >
          <Icon className="size-4" />
          {label}
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 gap-3">
        <Button onClick={() => void upload()} className="w-full">
          <Upload />
          Upload {isVideo ? "a video" : "an image"}
        </Button>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (!isValidLink) return;
            updateAttributes({ src: link.trim() });
            setOpen(false);
          }}
        >
          <Input
            aria-label={isVideo ? "Video address" : "Image address"}
            placeholder="Or paste a link: https://…"
            value={link}
            onChange={(event) => setLink(event.target.value)}
          />
          <Button type="submit" variant="outline" disabled={!isValidLink} aria-label="Embed link">
            <Link />
          </Button>
        </form>
        <p className="text-xs text-muted-foreground">
          You can also paste or drop files on the page.
        </p>
      </PopoverContent>
    </Popover>
  );
}
