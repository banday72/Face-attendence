"use client";

import { Megaphone, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { api } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import { cn, formatDateTime } from "@/lib/utils";

export type AnnouncementTarget = "all" | "student" | "professor" | "admin";

export interface AnnouncementItem {
  id: string;
  title: string;
  message: string;
  severity: "info" | "warning" | "danger";
  target_role: AnnouncementTarget;
  created_at: string | null;
}

export function normalizeAnnouncements(payload: unknown): AnnouncementItem[] {
  const root = payload as { items?: unknown };
  if (!Array.isArray(root.items)) return [];
  return root.items.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const value = item as Record<string, unknown>;
    if (typeof value.id !== "string" || typeof value.title !== "string") return [];
    return [
      {
        id: value.id,
        title: value.title,
        message: typeof value.message === "string" ? value.message : "",
        severity:
          value.severity === "warning" || value.severity === "danger"
            ? value.severity
            : "info",
        target_role:
          value.target_role === "student" ||
          value.target_role === "professor" ||
          value.target_role === "admin"
            ? value.target_role
            : "all",
        created_at: typeof value.created_at === "string" ? value.created_at : null,
      },
    ];
  });
}

const severityStyles: Record<AnnouncementItem["severity"], string> = {
  info: "border-sky-500/30 bg-sky-500/10 text-sky-900 dark:text-sky-100",
  warning: "border-amber-500/30 bg-amber-500/10 text-amber-900 dark:text-amber-100",
  danger: "border-destructive/30 bg-destructive/10 text-destructive",
};

export function AnnouncementNotice() {
  const loader = useCallback(
    () => api.get<unknown>("/announcements").then(normalizeAnnouncements),
    [],
  );
  const [enabled, setEnabled] = useState(false);
  const announcements = useResource(loader, enabled);
  const { reload: reloadAnnouncements } = announcements;
  const [popupItems, setPopupItems] = useState<AnnouncementItem[]>([]);
  const seenIds = useRef<Set<string> | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setEnabled(true), 750);
    return () => window.clearTimeout(timer);
  }, []);

  const checkForNew = useCallback((items: AnnouncementItem[]) => {
    if (seenIds.current === null) {
      seenIds.current = new Set(items.map((item) => item.id));
      if (items.length) setPopupItems(items);
      return;
    }
    const fresh = items.filter((item) => !seenIds.current?.has(item.id));
    if (fresh.length) {
      fresh.forEach((item) => seenIds.current?.add(item.id));
      setPopupItems(fresh);
    }
  }, []);

  useEffect(() => {
    if (!announcements.loading && !announcements.error && announcements.data) {
      checkForNew(announcements.data);
    }
  }, [announcements.data, announcements.error, announcements.loading, checkForNew]);

  useEffect(() => {
    const timer = window.setInterval(() => reloadAnnouncements(), 30_000);
    return () => window.clearInterval(timer);
  }, [reloadAnnouncements]);

  const active = announcements.data ?? [];

  return (
    <>
      {active.length ? (
        <div className="mx-auto w-full max-w-[1500px] space-y-2 px-4 pt-4 sm:px-6 lg:px-8">
          {active.map((item) => (
            <div
              key={item.id}
              className={cn(
                "flex items-start gap-3 rounded-lg border px-4 py-3 shadow-sm",
                severityStyles[item.severity],
              )}
              role="status"
            >
              <Megaphone className="mt-0.5 size-4 shrink-0" />
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-semibold">{item.title}</p>
                  <Badge variant="outline" className="capitalize">
                    {item.severity}
                  </Badge>
                  {item.target_role !== "all" ? (
                    <Badge variant="secondary" className="capitalize">
                      {item.target_role}
                    </Badge>
                  ) : null}
                  {item.created_at ? (
                    <span className="text-xs opacity-70">{formatDateTime(item.created_at)}</span>
                  ) : null}
                </div>
                <p className="whitespace-pre-wrap text-sm">{item.message}</p>
              </div>
            </div>
          ))}
        </div>
      ) : null}

      <Dialog
        open={popupItems.length > 0}
        onOpenChange={(open) => {
          if (!open) setPopupItems([]);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Megaphone className="size-5" />
              {popupItems.length > 1 ? "New announcements" : "Announcement"}
            </DialogTitle>
            <DialogDescription>
              This notice stays on your dashboard until an administrator removes it.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            {popupItems.map((item) => (
              <div
                key={item.id}
                className={cn("rounded-lg border p-3", severityStyles[item.severity])}
              >
                <p className="text-sm font-semibold">{item.title}</p>
                <p className="mt-1 whitespace-pre-wrap text-sm">{item.message}</p>
              </div>
            ))}
          </div>
          <DialogFooter>
            <Button onClick={() => setPopupItems([])}>
              <X /> Got it
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
