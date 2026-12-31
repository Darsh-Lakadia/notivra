"use client";

import { ChevronsLeft, Menu } from "lucide-react";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { ValueConflictDialog } from "@/features/databases";
import { SearchDialog } from "@/features/search";
import { SettingsDialog } from "@/features/settings";
import { useWorkspace } from "@/features/workspaces";
import { openWorkspace } from "@/lib/api/generated/sdk.gen";

import { useLiveEvents } from "../hooks/use-live-events";
import { rememberSidebar } from "../sidebar-cookie";

import { Sidebar } from "./sidebar";

interface SidebarControls {
  sidebarOpen: boolean;
  toggleSidebar: () => void;
  openSheet: () => void;
}

const SidebarContext = createContext<SidebarControls | null>(null);

interface AppShellProps {
  initialSidebarOpen: boolean;
  /** A page: its `ShellHeader`, then its `main` element. */
  children: ReactNode;
}

/** The sidebar next to the page. On small screens the sidebar slides over the page instead. */
export function AppShell({ initialSidebarOpen, children }: AppShellProps) {
  const { id } = useWorkspace();
  const [sidebarOpen, setSidebarOpen] = useState(initialSidebarOpen);
  const [sheetOpen, setSheetOpen] = useState(false);
  useLiveEvents(id);

  const toggleSidebar = useCallback(() => {
    rememberSidebar(!sidebarOpen);
    setSidebarOpen(!sidebarOpen);
  }, [sidebarOpen]);
  const controls = useMemo(
    () => ({ sidebarOpen, toggleSidebar, openSheet: () => setSheetOpen(true) }),
    [sidebarOpen, toggleSidebar],
  );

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
          <SheetDescription className="sr-only">Workspaces and pages</SheetDescription>
          <Sidebar onNavigate={() => setSheetOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <SidebarContext value={controls}>{children}</SidebarContext>
      </div>
      <SettingsDialog />
      <SearchDialog />
      <ValueConflictDialog />
    </div>
  );
}

/** The bar above a page. It has the button for the sidebar, and what the page puts in it. */
export function ShellHeader({ children }: { children?: ReactNode }) {
  const controls = useContext(SidebarContext);
  if (!controls) throw new Error("ShellHeader must be used inside AppShell.");

  return (
    <header className="flex h-11 shrink-0 items-center gap-1 px-3">
      <Button
        variant="ghost"
        size="icon-sm"
        className="md:hidden"
        aria-label="Open sidebar"
        onClick={controls.openSheet}
      >
        <Menu />
      </Button>
      {!controls.sidebarOpen && (
        <Button
          variant="ghost"
          size="icon-sm"
          className="hidden md:inline-flex"
          title="Open sidebar (Ctrl+\\)"
          aria-label="Open sidebar"
          onClick={controls.toggleSidebar}
        >
          <Menu />
        </Button>
      )}
      {children}
    </header>
  );
}
