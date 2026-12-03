"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo } from "react";

import { PageHeader } from "@/components/common/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useActiveSessions } from "@/lib/hooks";
import { errorMessage } from "@/lib/api";
import type { Session } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

function checkInPath(session: Session) {
  return session.require_face
    ? `/student/face-attendance?session_id=${encodeURIComponent(session.id)}`
    : "/student/scan";
}

export default function StudentCheckInPage() {
  const router = useRouter();
  const sessions = useActiveSessions();
  const activeSessions = useMemo(() => sessions.data ?? [], [sessions.data]);

  useEffect(() => {
    if (activeSessions.length === 1) {
      router.replace(checkInPath(activeSessions[0]));
    }
  }, [activeSessions, router]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Attendance"
        title="Check in"
        description="Choose an active class. The session settings determine whether you use QR or face verification."
      />

      <Card>
        <CardHeader>
          <CardTitle>Active sessions</CardTitle>
          <CardDescription>
            Check-in method and location requirements are set by your professor for each session.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {sessions.loading ? (
            <p className="text-sm text-muted-foreground">Loading active sessions…</p>
          ) : sessions.error ? (
            <p className="text-sm text-destructive">{errorMessage(sessions.error)}</p>
          ) : activeSessions.length === 0 ? (
            <div className="rounded-md border border-dashed border-border p-6 text-center">
              <p className="text-sm font-medium">No active sessions right now</p>
              <p className="mt-1 text-xs text-muted-foreground">
                This page will show the required check-in method when your professor starts a session.
              </p>
            </div>
          ) : activeSessions.length === 1 ? (
            <p className="text-sm text-muted-foreground">Opening the required check-in method…</p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {activeSessions.map((session) => (
                <div key={session.id} className="rounded-md border border-border p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium">
                        {session.course_name || session.class_name || "Class"}
                        {session.section ? ` · ${session.section}` : ""}
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {session.classroom_name || "Classroom not set"}
                        {session.started_at || session.start_time
                          ? ` · Started ${formatDateTime(session.started_at || session.start_time || "")}`
                          : ""}
                      </p>
                    </div>
                    <Badge variant="outline">
                      {session.require_face ? "Face verification" : "QR scan"}
                    </Badge>
                  </div>
                  <p className="mt-3 text-xs text-muted-foreground">
                    GPS required within 55m of the session start location.
                  </p>
                  <Button asChild size="sm" className="mt-4">
                    <Link href={checkInPath(session)}>
                      {session.require_face ? "Continue with face" : "Open QR scanner"}
                    </Link>
                  </Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
