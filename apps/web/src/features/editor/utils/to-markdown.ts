import { getSchema } from "@tiptap/core";
import { MarkdownManager } from "@tiptap/markdown";
import { yXmlFragmentToProseMirrorRootNode } from "@tiptap/y-tiptap";
import type * as Y from "yjs";

import { schemaExtensions } from "../extensions";

/** The whole page as text, for keeping a copy outside of the app. */
export function toMarkdown(title: string, content: Y.XmlFragment): string {
  const doc = yXmlFragmentToProseMirrorRootNode(content, getSchema(schemaExtensions));
  const manager = new MarkdownManager({ extensions: schemaExtensions });
  return `# ${title}\n\n${manager.serialize(doc.toJSON())}\n`;
}
