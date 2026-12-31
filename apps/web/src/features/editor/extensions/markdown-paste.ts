import { Extension } from "@tiptap/core";
import { Plugin } from "@tiptap/pm/state";

const PATTERNS = [
  /^#{1,6}\s+\S/m, // heading
  /^\s*[-*+]\s+\S/m, // list
  /^\s*\d+[.)]\s+\S/m, // numbered list
  /^>\s+\S/m, // quote
  /^```/m, // code block
  /^\|.+\|\s*$/m, // table
  /\[[^\]\n]+\]\([^)\s]+\)/, // link
  /(\*\*|__)\S(.*\S)?\1/, // bold
  /(^|\s)`[^`\n]+`/, // code
];

export const looksLikeMarkdown = (text: string) => PATTERNS.some((pattern) => pattern.test(text));

/** Text that was copied as Markdown becomes blocks. Copied web pages are handled by the schema. */
export const MarkdownPaste = Extension.create({
  name: "markdownPaste",

  addProseMirrorPlugins() {
    const { editor } = this;
    return [
      new Plugin({
        props: {
          handlePaste(_, event) {
            const text = event.clipboardData?.getData("text/plain") ?? "";
            const hasHtml = event.clipboardData?.types.includes("text/html");
            if (hasHtml || editor.isActive("codeBlock") || !looksLikeMarkdown(text)) return false;
            return editor.commands.insertContent(text, { contentType: "markdown" });
          },
        },
      }),
    ];
  },
});
