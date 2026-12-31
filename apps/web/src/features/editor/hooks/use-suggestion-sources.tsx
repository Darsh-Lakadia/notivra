"use client";

import { useQueryClient } from "@tanstack/react-query";
import type { Editor } from "@tiptap/react";
import { File, FilePlus2, FileSymlink, Table2 } from "lucide-react";
import { useMemo } from "react";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { pickFiles } from "@/features/files";
import { PageIcon, titleOf, useCreatePage } from "@/features/pages";
import { canSeeMembers, useWorkspace } from "@/features/workspaces";
import {
  listMembersOptions,
  searchPagesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";

import type { SuggestionItem } from "../extensions/suggestions";
import { type BlockType, matches, OTHER_BLOCKS, TEXT_BLOCKS } from "../utils/block-types";
import { insertFiles } from "../utils/insert-files";

const MAX_PEOPLE = 5;
const MAX_PAGES = 8;

const toItem = (group: string) => (block: BlockType) => ({
  id: block.id,
  group,
  label: block.label,
  hint: block.markdown,
  icon: <block.Icon />,
  run: (editor: Editor) => block.apply(editor.chain().focus()).run(),
});

/** The entries for "/" (blocks) and "@" (people and pages). */
export function useSuggestionSources(pageId: string) {
  const { id: workspaceId, role } = useWorkspace();
  const queryClient = useQueryClient();
  const { createPage } = useCreatePage();

  return useMemo(() => {
    const findPages = async (
      query: string,
      run: (editor: Editor, id: string) => void,
    ): Promise<SuggestionItem[]> => {
      const pages = await queryClient.query({
        ...searchPagesOptions({ path: { workspace_id: workspaceId }, query: { q: query } }),
        staleTime: 10_000,
      });
      return pages
        .filter(({ id }) => id !== pageId)
        .slice(0, MAX_PAGES)
        .map((page) => ({
          id: page.id,
          group: "Pages",
          label: titleOf(page),
          hint: page.breadcrumbs.map(titleOf).join(" / "),
          icon: <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />,
          run: (editor) => run(editor, page.id),
        }));
    };

    const findPeople = async (query: string): Promise<SuggestionItem[]> => {
      if (!canSeeMembers(role)) return [];
      const { data } = await queryClient.query({
        ...listMembersOptions({
          path: { workspace_id: workspaceId },
          query: { q: query, limit: MAX_PEOPLE },
        }),
        staleTime: 10_000,
      });
      return data.map(({ user }) => ({
        id: user.id,
        group: "People",
        label: user.display_name,
        hint: user.email,
        icon: <PersonAvatar person={user} className="size-5" />,
        run: (editor) =>
          editor
            .chain()
            .focus()
            .insertContent([
              { type: "mention", attrs: { id: user.id, label: user.display_name } },
              { type: "text", text: " " },
            ])
            .run(),
      }));
    };

    const pageBlocks: SuggestionItem[] = [
      {
        id: "newPage",
        group: "Pages",
        label: "New page inside",
        icon: <FilePlus2 />,
        run: (editor) =>
          createPage(pageId, (id) =>
            editor.commands.insertContent({ type: "pageLink", attrs: { id } }),
          ),
      },
      {
        id: "database",
        group: "Pages",
        label: "Database",
        hint: "Table, board, calendar",
        icon: <Table2 />,
        run: (editor) =>
          createPage(
            pageId,
            (id) => editor.commands.insertContent({ type: "databaseView", attrs: { id } }),
            { kind: "database", open: false },
          ),
      },
      {
        id: "linkToPage",
        group: "Pages",
        label: "Link to a page",
        hint: "@",
        icon: <FileSymlink />,
        run: (editor) => editor.chain().focus().insertContent("@").run(),
      },
    ];

    const fileBlock: SuggestionItem = {
      id: "file",
      group: "Insert",
      label: "File",
      icon: <File />,
      run: (editor) =>
        void pickFiles({ multiple: true }).then((files) => insertFiles(editor, pageId, files)),
    };

    const findBlocks = (query: string): SuggestionItem[] => [
      ...TEXT_BLOCKS.filter((block) => matches(block, query)).map(toItem("Text")),
      ...OTHER_BLOCKS.filter((block) => matches(block, query)).map(toItem("Insert")),
      ...("file attachment upload document pdf".includes(query.toLowerCase().trim())
        ? [fileBlock]
        : []),
      ...pageBlocks.filter(({ label }) => label.toLowerCase().includes(query.toLowerCase())),
    ];

    const mentionPage = (editor: Editor, id: string) =>
      editor
        .chain()
        .focus()
        .insertContent([
          { type: "pageMention", attrs: { id } },
          { type: "text", text: " " },
        ])
        .run();

    return [
      { char: "/", find: findBlocks },
      {
        char: "@",
        find: async (query: string) =>
          (await Promise.all([findPeople(query), findPages(query, mentionPage)])).flat(),
      },
    ];
  }, [workspaceId, role, queryClient, createPage, pageId]);
}
