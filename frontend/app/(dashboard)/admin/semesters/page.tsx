"use client";

import { CalendarDays, Plus, RefreshCw, Search } from "lucide-react";
import { useCallback, useState } from "react";
import { toast } from "sonner";

import { SemesterFormDialog } from "@/components/admin/semester-form-dialog";
import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { RowActions } from "@/components/common/row-actions";
import { TableSkeleton } from "@/components/common/table-skeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Pagination } from "@/components/ui/pagination";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, errorMessage } from "@/lib/api";
import { useDebouncedValue, useResource } from "@/lib/hooks";
import { normalizeDepartment, normalizeSemester } from "@/lib/normalize";
import type { Department, Semester } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function SemestersPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Semester | null>(null);
  const [deleting, setDeleting] = useState<Semester | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const loader = useCallback(
    () =>
      api.getPaginated<Semester>("/admin/semesters", normalizeSemester, {
        query: { page, page_size: 20, search: debouncedSearch || undefined },
      }),
    [debouncedSearch, page],
  );
  const resource = useResource(loader, true, JSON.stringify([page, debouncedSearch]));

  const departmentsLoader = useCallback(
    () => api.getAll("/departments", normalizeDepartment),
    [],
  );
  const departments = useResource<Department[]>(departmentsLoader);

  const handleDelete = async () => {
    if (!deleting) return;
    setDeleteLoading(true);
    try {
      await api.delete(`/admin/semesters/${deleting.id}`);
      toast.success("Semester deleted");
      setDeleting(null);
      resource.reload();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Management"
        title="Semesters"
        description="Define academic terms used by classes, courses, and reports."
        actions={
          <>
            <Button variant="outline" onClick={resource.reload}>
              <RefreshCw /> Refresh
            </Button>
            <Button onClick={() => { setEditing(null); setDialogOpen(true); }}>
              <Plus /> New semester
            </Button>
          </>
        }
      />

      <Card>
        <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative w-full sm:max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              placeholder="Search semesters…"
              className="pl-9"
            />
          </div>
          <p className="text-xs text-muted-foreground">{resource.data?.total ?? 0} semester(s)</p>
        </div>

        <QueryState
          loading={resource.loading}
          error={resource.error}
          data={resource.data}
          onRetry={resource.reload}
          skeleton={<TableSkeleton columns={8} />}
          emptyTitle="No semesters yet"
          emptyDescription="Create a semester before adding class sections."
        >
          {(data) =>
            data.items.length === 0 ? (
              <div className="p-6 text-center text-sm text-muted-foreground">No semesters match your search.</div>
            ) : (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Semester</TableHead>
                      <TableHead>Code</TableHead>
                      <TableHead>Academic year</TableHead>
                      <TableHead>Dates</TableHead>
                      <TableHead>Classes</TableHead>
                      <TableHead>Students</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.items.map((semester) => (
                      <TableRow key={semester.id}>
                        <TableCell>
                          <div className="flex items-center gap-3">
                            <span className="flex size-9 items-center justify-center rounded-md bg-primary/10 text-primary">
                              <CalendarDays className="size-4" />
                            </span>
                            <div>
                              <p className="font-medium">{semester.name}</p>
                              <p className="text-xs text-muted-foreground">
                                {semester.session || semester.program || semester.department_name || "—"}
                              </p>
                            </div>
                          </div>
                        </TableCell>
                        <TableCell className="font-mono text-xs">{semester.code}</TableCell>
                        <TableCell>{semester.academic_year}</TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {semester.start_date || semester.end_date
                            ? `${formatDate(semester.start_date)} – ${formatDate(semester.end_date)}`
                            : "—"}
                        </TableCell>
                        <TableCell>{semester.class_count ?? 0}</TableCell>
                        <TableCell>{semester.student_count ?? 0}</TableCell>
                        <TableCell>
                          <Badge variant={semester.is_current ? "info" : semester.is_active ? "default" : "secondary"}>
                            {semester.is_current ? "Current" : semester.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <RowActions
                            onEdit={() => { setEditing(semester); setDialogOpen(true); }}
                            onDelete={() => setDeleting(semester)}
                            label={`Actions for ${semester.name}`}
                          />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <Pagination
                  page={data.page}
                  pages={data.pages}
                  total={data.total}
                  pageSize={data.page_size}
                  onPageChange={setPage}
                />
              </>
            )
          }
        </QueryState>
      </Card>

      <SemesterFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editing={editing}
        departments={departments.data ?? []}
        onSaved={resource.reload}
      />

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete semester?"
        description={`${deleting?.name ?? "This semester"} will be removed. Semesters referenced by classes cannot be deleted.`}
        loading={deleteLoading}
        onConfirm={handleDelete}
      />
    </div>
  );
}
