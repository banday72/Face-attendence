"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Save } from "lucide-react";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, errorMessage } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import { normalizeClass, normalizeGradebook } from "@/lib/normalize";
import type { GradeRow, Gradebook } from "@/lib/types";

function valueFor(row: GradeRow, key: string): string {
  const value = row[key as keyof GradeRow];
  return typeof value === "number" ? String(value) : value === null || value === undefined ? "" : String(value);
}

export default function ProfessorGradesPage() {
  const [classId, setClassId] = useState("");
  const [draft, setDraft] = useState<Gradebook | null>(null);
  const [saving, setSaving] = useState(false);
  const lastSyncedRef = useRef<Gradebook | null>(null);
  const dirtyRef = useRef(false);

  const classes = useResource(
    useCallback(() => api.getAll("/professor/classes", normalizeClass), []),
  );

  const gradebook = useResource(
    useCallback(async () => {
      if (!classId) return null;
      return normalizeGradebook(await api.get<unknown>(`/professor/classes/${classId}/grades`));
    }, [classId]),
    Boolean(classId),
    classId,
  );

  useEffect(() => {
    const next = gradebook.data;
    if (!next || next.class_id !== classId || lastSyncedRef.current === next) return;
    lastSyncedRef.current = next;
    if (dirtyRef.current) return;
    setDraft(next);
  }, [classId, gradebook.data]);

  const data = draft?.class_id === classId ? draft : gradebook.data;

  const rows = useMemo(() => data?.rows ?? [], [data]);

  const updateCell = (studentId: string, key: string, raw: string) => {
    if (!data) return;
    const nextRows = data.rows.map((row) => {
      if (row.student_id !== studentId) return row;
      const next: GradeRow = { ...row, [key]: raw === "" ? null : Number(raw) } as GradeRow;
      const obtained = data.components.reduce((sum, component) => {
        const value = next[component.key as keyof GradeRow];
        return sum + (typeof value === "number" && !Number.isNaN(value) ? value : 0);
      }, 0);
      const totalMax = data.components.reduce((sum, component) => sum + component.max_marks, 0);
      return {
        ...next,
        total_obtained: Math.round(obtained * 100) / 100,
        total_max: totalMax,
        percentage: totalMax ? Math.round((obtained / totalMax) * 10000) / 100 : 0,
      };
    });
    dirtyRef.current = true;
    setDraft({ ...data, rows: nextRows });
  };

  const save = async () => {
    if (!data || !classId) return;
    setSaving(true);
    try {
      const payload = {
        rows: data.rows.map((row) => {
          const item: Record<string, unknown> = { student_id: row.student_id };
          for (const component of data.components) {
            item[component.key] = row[component.key as keyof GradeRow] ?? null;
          }
          return item;
        }),
      };
      const result = normalizeGradebook(await api.put<unknown>(`/professor/classes/${classId}/grades`, payload));
      setDraft(result);
      dirtyRef.current = false;
      toast.success("Grades saved");
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Grades"
        description="Enter quiz, assignment, project, midterm, and final marks for enrolled students."
        actions={
          <div className="flex gap-2">
            <Select value={classId || "__none__"} onValueChange={(value) => { setClassId(value === "__none__" ? "" : value); setDraft(null); dirtyRef.current = false; }}>
              <SelectTrigger className="w-[320px]"><SelectValue placeholder="Select class" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="__none__">Select class</SelectItem>
                {(classes.data ?? []).map((item) => (
                  <SelectItem key={item.id} value={item.id}>
                    {(item.course_name || item.name)} · {item.section || item.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button onClick={save} disabled={!data || saving}><Save className="h-4 w-4" /> {saving ? "Saving..." : "Save"}</Button>
          </div>
        }
      />

      {!classId ? (
        <Card className="p-6 text-sm text-muted-foreground">Select a class to load its gradebook.</Card>
      ) : (
        <QueryState
          loading={gradebook.loading}
          error={gradebook.error}
          data={data}
          onRetry={gradebook.reload}
          skeleton={<Skeleton className="h-64 rounded-lg" />}
          emptyTitle="No gradebook"
          emptyDescription="No enrolled students found for this class."
        >
          {(book) => (
            <Card className="overflow-x-auto">
              <div className="flex flex-wrap items-center gap-2 border-b p-4 text-sm">
                <Badge variant="secondary">{book.course_code}</Badge>
                <span className="font-medium">{book.course_name}</span>
                <span className="text-muted-foreground">Section {book.section}</span>
                <span className="text-muted-foreground">{book.course_credits} credit hour(s)</span>
                <span className="text-muted-foreground">Max {book.components.reduce((s, c) => s + c.max_marks, 0)}</span>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="sticky left-0 z-10 bg-card">Student</TableHead>
                    {book.components.map((component) => (
                      <TableHead key={component.key} className="min-w-[110px]">
                        <div>{component.label}</div>
                        <div className="text-[11px] font-normal text-muted-foreground">/{component.max_marks}</div>
                      </TableHead>
                    ))}
                    <TableHead>Total</TableHead>
                    <TableHead>%</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.student_id}>
                      <TableCell className="sticky left-0 z-10 bg-card">
                        <div className="font-medium">{row.student_name}</div>
                        <div className="text-xs text-muted-foreground">{row.university_id}</div>
                      </TableCell>
                      {book.components.map((component) => (
                        <TableCell key={component.key}>
                          <Input
                            type="number"
                            min={0}
                            max={component.max_marks}
                            step="0.5"
                            value={valueFor(row, component.key)}
                            onChange={(e) => updateCell(row.student_id, component.key, e.target.value)}
                            className="h-8 w-24"
                          />
                        </TableCell>
                      ))}
                      <TableCell className="font-medium">{row.total_obtained} / {row.total_max}</TableCell>
                      <TableCell>{row.percentage}%</TableCell>
                    </TableRow>
                  ))}
                  {!rows.length ? (
                    <TableRow><TableCell colSpan={book.components.length + 3} className="py-8 text-center text-muted-foreground">No enrolled students found.</TableCell></TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </Card>
          )}
        </QueryState>
      )}
    </div>
  );
}
