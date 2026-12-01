"use client";

import { useCallback } from "react";

import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import { normalizeStudentGradeClass } from "@/lib/normalize";
import type { GradeRow, StudentGradeClass } from "@/lib/types";

function valueFor(row: GradeRow | null | undefined, key: string): string {
  const value = row?.[key as keyof GradeRow];
  return typeof value === "number" ? String(value) : "—";
}

export default function StudentGradesPage() {
  const grades = useResource<StudentGradeClass[]>(
    useCallback(async () => {
      const page = await api.getPaginated<StudentGradeClass>("/student/grades/me", normalizeStudentGradeClass, { query: { page_size: 100 } });
      return page.items;
    }, []),
  );

  return (
    <div className="space-y-6">
      <PageHeader title="Grades" description="View marks entered by your professor." />
      <QueryState
        loading={grades.loading}
        error={grades.error}
        data={grades.data}
        onRetry={grades.reload}
        skeleton={<Skeleton className="h-48 rounded-lg" />}
        emptyTitle="No grades yet"
        emptyDescription="Your class grades will appear here once entered."
      >
        {(items) => (
          <div className="space-y-4">
            {items.map((item) => (
              <Card key={item.class_id} className="overflow-x-auto">
                <div className="flex flex-wrap items-center gap-2 border-b p-4 text-sm">
                  <Badge variant="secondary">{item.course_code}</Badge>
                  <span className="font-medium">{item.course_name}</span>
                  <span className="text-muted-foreground">Section {item.section}</span>
                  <span className="text-muted-foreground">{item.course_credits} credit hour(s)</span>
                  <span className="text-muted-foreground">{item.term}</span>
                  {item.row ? (
                    <span className="ml-auto font-medium">{item.row.total_obtained} / {item.row.total_max} ({item.row.percentage}%)</span>
                  ) : (
                    <span className="ml-auto text-muted-foreground">Not entered yet</span>
                  )}
                </div>
                <Table>
                  <TableHeader>
                    <TableRow>
                      {item.components.map((component) => (
                        <TableHead key={component.key}>
                          <div>{component.label}</div>
                          <div className="text-[11px] font-normal text-muted-foreground">/{component.max_marks}</div>
                        </TableHead>
                      ))}
                      <TableHead>Total</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <TableRow>
                      {item.components.map((component) => (
                        <TableCell key={component.key}>{valueFor(item.row, component.key)}</TableCell>
                      ))}
                      <TableCell className="font-medium">
                        {item.row ? `${item.row.total_obtained} / ${item.row.total_max}` : "—"}
                      </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>
              </Card>
            ))}
          </div>
        )}
      </QueryState>
    </div>
  );
}
