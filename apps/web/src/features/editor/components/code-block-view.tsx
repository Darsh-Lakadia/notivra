"use client";

import { NodeViewContent, type NodeViewProps, NodeViewWrapper } from "@tiptap/react";
import { common } from "lowlight";
import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

const NAMES: Partial<Record<string, string>> = {
  cpp: "C++",
  csharp: "C#",
  css: "CSS",
  graphql: "GraphQL",
  ini: "INI",
  javascript: "JavaScript",
  json: "JSON",
  objectivec: "Objective-C",
  php: "PHP",
  "php-template": "PHP template",
  plaintext: "Plain text",
  "python-repl": "Python console",
  scss: "SCSS",
  sql: "SQL",
  typescript: "TypeScript",
  vbnet: "VB.NET",
  wasm: "WebAssembly",
  xml: "HTML, XML",
  yaml: "YAML",
};

// What people type after ``` to start a block.
const SHORT_NAMES: Partial<Record<string, string>> = {
  cs: "csharp",
  html: "xml",
  js: "javascript",
  jsx: "javascript",
  kt: "kotlin",
  md: "markdown",
  py: "python",
  rb: "ruby",
  rs: "rust",
  sh: "bash",
  ts: "typescript",
  tsx: "typescript",
  yml: "yaml",
};

const LANGUAGES = Object.keys(common)
  .map((id) => ({ id, name: NAMES[id] ?? id.charAt(0).toUpperCase() + id.slice(1) }))
  .sort((a, b) => a.name.localeCompare(b.name));

const COPIED_FOR = 1500;

export function CodeBlockView({ node, editor, updateAttributes }: NodeViewProps) {
  const stored = (node.attrs.language as string | null) ?? "plaintext";
  const language = SHORT_NAMES[stored] ?? stored;
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    await navigator.clipboard.writeText(node.textContent);
    setCopied(true);
    window.setTimeout(() => setCopied(false), COPIED_FOR);
  };

  return (
    <NodeViewWrapper className="code-block group/code">
      <div
        contentEditable={false}
        className="flex h-8 items-center justify-between pr-1 pl-2 text-muted-foreground opacity-0 transition-opacity select-none group-focus-within/code:opacity-100 group-hover/code:opacity-100 pointer-coarse:opacity-100"
      >
        {/* The native menu works on phones, and finds an entry when someone types its name. */}
        <select
          aria-label="Language"
          value={language}
          disabled={!editor.isEditable}
          onChange={(event) => updateAttributes({ language: event.target.value })}
          className="field-sizing-content h-6 cursor-pointer rounded-md bg-transparent px-1 text-xs outline-none hover:bg-foreground/5 focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-default disabled:appearance-none"
        >
          {!LANGUAGES.some(({ id }) => id === language) && (
            <option value={language}>{language}</option>
          )}
          {LANGUAGES.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
        <Button variant="ghost" size="icon-xs" aria-label="Copy code" onClick={copy}>
          {copied ? <Check /> : <Copy />}
        </Button>
      </div>
      <pre>
        <NodeViewContent<"code"> as="code" />
      </pre>
    </NodeViewWrapper>
  );
}
