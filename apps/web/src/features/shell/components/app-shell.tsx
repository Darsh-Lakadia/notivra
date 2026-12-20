"use client";

import { ChevronsLeft, Menu } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { SettingsDialog } from "@/features/settings";
import { useWorkspace } from "@/features/workspaces";
import { openWorkspace } from "@/lib/api/generated/sdk.gen";

import { rememberSidebar } from "../sidebar-cookie";

import { Sidebar } from "./sidebar";

interface AppShellProps {
  initialSidebarOpen: boolean;
  children: ReactNode;
}

/** The sidebar next to the page. On small screens the sidebar slides over the page instead. */
export function AppShell({ initialSidebarOpen, children }: AppShellProps) {
  const { id } = useWorkspace();
  const [sidebarOpen, setSidebarOpen] = useState(initialSidebarOpen);
  const [sheetOpen, setSheetOpen] = useState(false);

  const toggleSidebar = useCallback(() => {
    rememberSidebar(!sidebarOpen);
    setSidebarOpen(!sidebarOpen);
  }, [sidebarOpen]);

  useEffect(() => {
    // The app starts in the last opened workspace. A failure here does not affect the user.
    void openWorkspace({ path: { workspace_id: id } });
  }, [id]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "\\" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      toggleSidebar();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [toggleSidebar]);

  return (
    <div className="flex h-dvh">
      {sidebarOpen && (
        <aside
          aria-label="Sidebar"
          className="hidden w-60 shrink-0 border-r border-sidebar-border bg-sidebar md:block"
        >
          <Sidebar
            closeButton={
              <Button
                variant="ghost"
                size="icon-sm"
                className="text-muted-foreground"
                title="Close sidebar (Ctrl+\\)"
                aria-label="Close sidebar"
                onClick={toggleSidebar}
              >
                <ChevronsLeft />
              </Button>
            }
          />
        </aside>
      )}
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="left" showCloseButton={false} className="gap-0 bg-sidebar sm:max-w-72">
          <SheetTitle className="sr-only">Sidebar</SheetTitle>
          <SheetDescription className="sr-only">Workspaces and navigation</SheetDescription>
          <Sidebar onNavigate={() => setSheetOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-11 shrink-0 items-center px-3">
          <Button
            variant="ghost"
            size="icon-sm"
            className="md:hidden"
            aria-label="Open sidebar"
            onClick={() => setSheetOpen(true)}
          >
            <Menu />
          </Button>
          {!sidebarOpen && (
            <Button
              variant="ghost"
              size="icon-sm"
              className="hidden md:inline-flex"
              title="Open sidebar (Ctrl+\\)"
              aria-label="Open sidebar"
              onClick={toggleSidebar}
            >
              <Menu />
            </Button>
          )}
        </header>
        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
      <SettingsDialog />
    </div>
  );
}
