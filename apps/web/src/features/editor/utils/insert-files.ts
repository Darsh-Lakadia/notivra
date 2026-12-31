import type { Editor } from "@tiptap/core";
import type { Node as PMNode } from "@tiptap/pm/model";

import { IMAGE_TYPES, startUpload, VIDEO_TYPES } from "@/features/files";

import type { MediaKind } from "../extensions/media";

export const kindOf = (type: string): MediaKind =>
  IMAGE_TYPES.includes(type) ? "image" : VIDEO_TYPES.includes(type) ? "video" : "file";

/** Each file becomes a block at once. It shows the upload until the file has arrived. */
export function insertFiles(
  editor: Editor,
  pageId: string,
  files: File[],
  /** Replaced by the files, such as an empty image block. Otherwise they go at the cursor. */
  at?: { from: number; to: number },
): void {
  const nodes = files.map((file) => {
    const { id } = startUpload(pageId, file);
    const kind = kindOf(file.type);
    const attrs =
      kind === "file"
        ? { fileId: id, name: file.name, size: file.size, type: file.type }
        : { fileId: id };
    return { type: kind, attrs };
  });
  if (nodes.length === 0) return;
  const chain = editor.chain().focus();
  if (at) chain.insertContentAt(at, nodes);
  else chain.insertContent(nodes);
  chain.run();
}

/** The position of a block, for replacing it. */
export const rangeOf = (node: PMNode, position: number) => ({
  from: position,
  to: position + node.nodeSize,
});

let pickerRequested = false;

/** The next empty image or video block opens its menu by itself. */
export function requestPicker(): void {
  pickerRequested = true;
}

export function takePickerRequest(): boolean {
  const requested = pickerRequested;
  pickerRequested = false;
  return requested;
}
