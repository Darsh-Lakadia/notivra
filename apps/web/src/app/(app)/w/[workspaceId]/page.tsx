import { ShellHeader, WorkspaceHome } from "@/features/shell";

export default function WorkspacePage() {
  return (
    <>
      <ShellHeader />
      <main className="flex-1 overflow-y-auto">
        <WorkspaceHome />
      </main>
    </>
  );
}
