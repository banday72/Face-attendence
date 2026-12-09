"use client";

import { X } from "lucide-react";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Sidebar } from "@/components/layout/sidebar";
import { ScrollGlass } from "@/components/layout/scroll-glass";
import { Topbar } from "@/components/layout/topbar";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth-context";

export function DashboardShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => setMobileOpen(false), [pathname]);

  if (!user) return null;

  const handleLogout = async () => {
    setLoggingOut(true);
    await logout();
  };

  return (
    <div className="relative isolate min-h-screen bg-background">
      <ScrollGlass />
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[264px] border-r border-sidebar-border lg:block">
        <Sidebar role={user.role} pathname={pathname} />
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            className="absolute inset-0 bg-slate-950/50"
            onClick={() => setMobileOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 w-[280px] max-w-[85vw] shadow-soft animate-fade-in">
            <Button
              variant="ghost"
              size="icon-sm"
              className="absolute right-2 top-4 z-10 text-sidebar-foreground hover:bg-white/10"
              aria-label="Close navigation"
              onClick={() => setMobileOpen(false)}
            >
              <X />
            </Button>
            <Sidebar
              role={user.role}
              pathname={pathname}
              onNavigate={() => setMobileOpen(false)}
            />
          </div>
        </div>
      ) : null}

      <div className="relative z-10 lg:pl-[264px]">
        <Topbar
          user={user}
          pathname={pathname}
          onMenuClick={() => setMobileOpen(true)}
          onLogout={handleLogout}
          loggingOut={loggingOut}
        />
        <main className="mx-auto w-full max-w-[1500px] animate-fade-in px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
