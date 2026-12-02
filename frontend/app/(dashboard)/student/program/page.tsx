"use client";

import { BookOpen, GraduationCap, Users } from "lucide-react";
import { useCallback } from "react";

import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { api } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import { normalizeStudentProgram } from "@/lib/normalize";
import type { StudentProgram } from "@/lib/types";

export default function StudentProgramPage() {
  const loader = useCallback(
    () => api.get<unknown>("/student/program").then(normalizeStudentProgram),
    [],
  );
  const program = useResource<StudentProgram>(loader, true, "student-program");

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="My program"
        title="Department program"
        description="Subjects, syllabus, and teachers for your department and current semester."
      />

      <QueryState
        loading={program.loading}
        error={program.error}
        data={program.data}
        skeleton={<Card className="h-52 animate-pulse bg-muted/40" />}
        emptyTitle="No program assigned"
        emptyDescription="Ask the administration to assign your department and semester."
        onRetry={program.reload}
      >
        {(data) => (
          <div className="space-y-5">
            <Card className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-sm text-muted-foreground">Department</p>
                <h2 className="menu-title text-xl font-semibold">
                  {data.department_name ?? "Not assigned"}
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {data.program ?? data.department_code ?? "Program details"}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-muted/40 px-4 py-3">
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Semester</p>
                <p className="text-2xl font-semibold">{data.current_semester}</p>
                {data.semester ? (
                  <p className="text-xs text-muted-foreground">
                    {data.semester.name} · {data.semester.academic_year}
                  </p>
                ) : null}
              </div>
            </Card>

            {data.subjects.length ? (
              <div className="grid gap-4 lg:grid-cols-2">
                {data.subjects.map((subject) => (
                  <Card key={subject.id} className="gap-4 p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="secondary">{subject.code}</Badge>
                          <Badge variant="outline">{subject.credits} credits</Badge>
                          <Badge variant="outline">{subject.course_type}</Badge>
                        </div>
                        <h3 className="mt-2 text-lg font-semibold">{subject.name}</h3>
                        {subject.description ? (
                          <p className="mt-1 text-sm text-muted-foreground">
                            {subject.description}
                          </p>
                        ) : null}
                      </div>
                      <BookOpen className="size-5 text-muted-foreground" />
                    </div>

                    <div className="space-y-2">
                      <p className="flex items-center gap-2 text-sm font-medium">
                        <Users className="size-4 text-muted-foreground" /> Teachers
                      </p>
                      {subject.teachers.length ? (
                        <div className="flex flex-wrap gap-2">
                          {subject.teachers.map((teacher) => (
                            <Badge key={teacher.id} variant="outline">
                              {teacher.full_name}
                              {teacher.title ? ` · ${teacher.title}` : ""}
                            </Badge>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-muted-foreground">
                          No teacher assigned yet.
                        </p>
                      )}
                    </div>

                    <div className="space-y-2">
                      <p className="flex items-center gap-2 text-sm font-medium">
                        <GraduationCap className="size-4 text-muted-foreground" /> Syllabus
                      </p>
                      <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                        {subject.syllabus || "Syllabus will be added by the department."}
                      </p>
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              <EmptyState
                title="No subjects yet"
                description="Your department has not added subjects for this semester."
              />
            )}
          </div>
        )}
      </QueryState>
    </div>
  );
}
