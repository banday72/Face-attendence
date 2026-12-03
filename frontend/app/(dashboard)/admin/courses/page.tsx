"use client";

import { BookOpen, Plus, RefreshCw, Search, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { FormField } from "@/components/common/form-field";
import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { RowActions } from "@/components/common/row-actions";
import { TableSkeleton } from "@/components/common/table-skeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Pagination } from "@/components/ui/pagination";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, errorMessage } from "@/lib/api";
import { useDebouncedValue, useResource } from "@/lib/hooks";
import {
  normalizeCourseProfessor,
  normalizeDepartment,
  normalizeFacultyMember,
  normalizeProfessorOption,
  normalizeSemester,
  normalizeSubject,
} from "@/lib/normalize";
import type {
  Course,
  CourseProfessor,
  Department,
  FacultyMember,
  ProfessorOption,
  Semester,
  Subject,
} from "@/lib/types";

const COURSE_TYPES = ["theoretical", "practical", "laboratory"];

interface CourseForm {
  name: string;
  code: string;
  credits: string;
  department_id: string;
  course_type: string;
  semester_ids: string[];
  eligible_professor_ids: string[];
  description: string;
}

const emptyForm: CourseForm = {
  name: "",
  code: "",
  credits: "3",
  department_id: "",
  course_type: "theoretical",
  semester_ids: [],
  eligible_professor_ids: [],
  description: "",
};

export default function CoursesPage() {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Subject | null>(null);
  const [form, setForm] = useState<CourseForm>(emptyForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<Subject | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [assigning, setAssigning] = useState<Course | null>(null);
  const [assigned, setAssigned] = useState<CourseProfessor[]>([]);
  const [professors, setProfessors] = useState<ProfessorOption[]>([]);
  const [selectedProfessor, setSelectedProfessor] = useState("");
  const [assignError, setAssignError] = useState<string | null>(null);
  const [assignLoading, setAssignLoading] = useState(false);

  const loader = useCallback(
    () =>
      api.getPaginated<Subject>("/admin/subjects", normalizeSubject, {
        query: { page, page_size: 20, search: debouncedSearch || undefined },
      }),
    [debouncedSearch, page],
  );
  const resource = useResource(loader, true, JSON.stringify([page, debouncedSearch]));
  const departmentsLoader = useCallback(
    () => api.getAll("/admin/departments", normalizeDepartment),
    [],
  );
  const departments = useResource<Department[]>(departmentsLoader);
  const semestersLoader = useCallback(
    () => api.getAll("/admin/semesters", normalizeSemester),
    [],
  );
  const semesters = useResource<Semester[]>(semestersLoader);
  const facultyLoader = useCallback(
    () => api.getAll("/admin/faculty", normalizeFacultyMember),
    [],
  );
  const faculty = useResource<FacultyMember[]>(facultyLoader);
  const availableSemesters = form.department_id
    ? (semesters.data ?? []).filter(
        (semester) => !semester.department_id || semester.department_id === form.department_id,
      )
    : [];

  const reloadAssignments = useCallback(async (courseId: string) => {
    const payload = await api.get<unknown>(`/admin/courses/${courseId}/professors`);
    setAssigned((payload as unknown[]).map(normalizeCourseProfessor));
  }, []);

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setFormError(null);
    setFieldErrors({});
    setDialogOpen(true);
  };

  const openEdit = (course: Subject) => {
    setEditing(course);
    setForm({
      name: course.name,
      code: course.code ?? "",
      credits: course.credits ? String(course.credits) : "3",
      department_id: course.department_id ?? "",
      course_type: course.course_type ?? "theoretical",
      semester_ids: course.semester_ids ?? [],
      eligible_professor_ids: course.eligible_professor_ids ?? [],
      description: course.description ?? "",
    });
    setFormError(null);
    setFieldErrors({});
    setDialogOpen(true);
  };

  const openAssign = async (course: Course) => {
    setAssigning(course);
    setSelectedProfessor("");
    setAssignError(null);
    setAssignLoading(true);
    try {
      const [options] = await Promise.all([
        api.getAll("/admin/professors", normalizeProfessorOption),
        reloadAssignments(course.id),
      ]);
      setProfessors(options);
    } catch (error) {
      setAssignError(errorMessage(error));
    } finally {
      setAssignLoading(false);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: Record<string, string> = {};
    if (!form.name.trim()) nextErrors.name = "Course name is required.";
    if (form.code.trim().length < 2) nextErrors.code = "Use a course code of at least 2 characters.";
    if (!form.department_id) nextErrors.department_id = "Choose a department.";
    const credits = Number(form.credits || 3);
    if (!Number.isFinite(credits) || credits < 1 || credits > 12) nextErrors.credits = "Credits must be between 1 and 12.";
    setFieldErrors(nextErrors);
    if (Object.keys(nextErrors).length) return;

    setSaving(true);
    setFormError(null);
    try {
      const payload = {
        name: form.name.trim(),
        code: form.code.trim(),
        credits,
        department_id: form.department_id,
        course_type: form.course_type,
        semester_ids: form.semester_ids,
        eligible_professor_ids: form.eligible_professor_ids,
        description: form.description.trim() || undefined,
      };
      if (editing) {
        await api.patch(`/admin/subjects/${editing.id}`, payload);
        toast.success("Course or subject updated");
      } else {
        await api.post("/admin/subjects", payload);
        toast.success("Course or subject created");
      }
      setDialogOpen(false);
      resource.reload();
    } catch (error) {
      setFormError(errorMessage(error));
      if (error instanceof ApiError) setFieldErrors(error.fields);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setDeleteLoading(true);
    try {
      await api.delete(`/admin/subjects/${deleting.id}`);
      toast.success("Course or subject deleted");
      setDeleting(null);
      resource.reload();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setDeleteLoading(false);
    }
  };

  const handleAssign = async () => {
    if (!assigning || !selectedProfessor) {
      setAssignError("Choose a professor first.");
      return;
    }
    setAssignLoading(true);
    setAssignError(null);
    try {
      await api.post(`/admin/courses/${assigning.id}/professors/${selectedProfessor}`);
      toast.success("Professor assigned to course");
      setSelectedProfessor("");
      await reloadAssignments(assigning.id);
    } catch (error) {
      setAssignError(errorMessage(error));
    } finally {
      setAssignLoading(false);
    }
  };

  const handleUnassign = async (professorId: string) => {
    if (!assigning) return;
    setAssignLoading(true);
    setAssignError(null);
    try {
      await api.delete(`/admin/courses/${assigning.id}/professors/${professorId}`);
      toast.success("Professor unassigned");
      await reloadAssignments(assigning.id);
    } catch (error) {
      setAssignError(errorMessage(error));
    } finally {
      setAssignLoading(false);
    }
  };

  const availableProfessors = professors.filter(
    (professor) => !assigned.some((item) => item.professor_id === professor.id),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Management"
        title="Courses & subjects"
        description="Manage the shared academic catalog, semester and faculty eligibility, and course teaching assignments."
        actions={
          <>
            <Button variant="outline" onClick={resource.reload}>
              <RefreshCw /> Refresh
            </Button>
            <Button variant="outline" onClick={() => router.push("/admin/departments")}>
              Departments
            </Button>
            <Button variant="outline" onClick={() => router.push("/admin/classes")}>
              Class sections
            </Button>
            <Button onClick={openCreate}>
              <Plus /> New course / subject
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
              placeholder="Search courses or subjects…"
              className="pl-9"
            />
          </div>
          <p className="text-xs text-muted-foreground">{resource.data?.total ?? 0} catalog item(s)</p>
        </div>

        <QueryState
          loading={resource.loading}
          error={resource.error}
          data={resource.data}
          onRetry={resource.reload}
          skeleton={<TableSkeleton columns={9} />}
          emptyTitle="No courses or subjects yet"
          emptyDescription="Add a catalog item to start creating class sections."
        >
          {(data) =>
            data.items.length === 0 ? (
              <div className="p-6 text-center text-sm text-muted-foreground">No catalog items match your search.</div>
            ) : (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Course / subject</TableHead>
                      <TableHead>Code</TableHead>
                      <TableHead>Department</TableHead>
                      <TableHead>Semesters</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Eligible faculty</TableHead>
                      <TableHead>Credits</TableHead>
                      <TableHead>Description</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.items.map((course) => (
                      <TableRow key={course.id}>
                        <TableCell>
                          <div className="flex items-center gap-3">
                            <span className="flex size-9 items-center justify-center rounded-md bg-primary/10 text-primary">
                              <BookOpen className="size-4" />
                            </span>
                            <span className="font-medium">{course.name}</span>
                          </div>
                        </TableCell>
                        <TableCell>{course.code || "—"}</TableCell>
                        <TableCell className="text-muted-foreground">{course.department_name || "—"}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {(course.semester_ids ?? [])
                            .map((semesterId) =>
                              (semesters.data ?? []).find((semester) => semester.id === semesterId),
                            )
                            .filter((semester): semester is Semester => Boolean(semester))
                            .map((semester) => semester.code || semester.name)
                            .join(", ") || "—"}
                        </TableCell>
                        <TableCell className="capitalize text-muted-foreground">
                          {course.course_type || "theoretical"}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {course.eligible_professor_ids.length}
                        </TableCell>
                        <TableCell>{course.credits || "—"}</TableCell>
                        <TableCell className="max-w-[240px] truncate text-muted-foreground">
                          {course.description || "—"}
                        </TableCell>
                        <TableCell>
                          <RowActions
                            onEdit={() => openEdit(course)}
                            onDelete={() => setDeleting(course)}
                            label={`Actions for ${course.name}`}
                            extra={
                              <>
                                <DropdownMenuItem onSelect={() => void openAssign(course)}>
                                  <Users /> Assign teachers
                                </DropdownMenuItem>
                                <DropdownMenuSeparator />
                              </>
                            }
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

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editing ? "Edit course / subject" : "New course / subject"}</DialogTitle>
            <DialogDescription>
              Catalog details and eligibility are shared with class, timetable, and attendance workflows.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
            <FormField label="Course / subject name" htmlFor="course-name" required error={fieldErrors.name}>
              <Input
                id="course-name"
                value={form.name}
                onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              />
            </FormField>
            <FormField label="Course type" htmlFor="course-type">
              <Select
                value={form.course_type}
                onValueChange={(value) => setForm((current) => ({ ...current, course_type: value }))}
              >
                <SelectTrigger id="course-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {COURSE_TYPES.map((type) => (
                    <SelectItem key={type} value={type} className="capitalize">
                      {type}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>
            <FormField label="Eligible faculty" className="sm:col-span-2">
              <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-md border border-border p-3">
                {(faculty.data ?? []).map((member) => {
                  const selected = form.eligible_professor_ids.includes(member.id);
                  return (
                    <Button
                      key={member.id}
                      type="button"
                      size="sm"
                      variant={selected ? "default" : "outline"}
                      aria-pressed={selected}
                      onClick={() =>
                        setForm((current) => ({
                          ...current,
                          eligible_professor_ids: selected
                            ? current.eligible_professor_ids.filter((id) => id !== member.id)
                            : [...current.eligible_professor_ids, member.id],
                        }))
                      }
                    >
                      {member.full_name}
                    </Button>
                  );
                })}
                {!faculty.loading && !faculty.error && !faculty.data?.length ? (
                  <span className="text-xs text-muted-foreground">No faculty available.</span>
                ) : null}
              </div>
              {faculty.error ? (
                <p className="mt-1 text-xs text-destructive">{errorMessage(faculty.error)}</p>
              ) : null}
              <p className="mt-1 text-xs text-muted-foreground">
                Eligible faculty can be scheduled to teach this catalog item.
              </p>
            </FormField>
            <FormField label="Code" htmlFor="course-code" required error={fieldErrors.code}>
              <Input
                id="course-code"
                value={form.code}
                onChange={(event) => setForm((current) => ({ ...current, code: event.target.value }))}
              />
            </FormField>
            <FormField label="Department" htmlFor="course-department" required error={fieldErrors.department_id}>
              <Select
                value={form.department_id || "none"}
                onValueChange={(value) => {
                  const departmentId = value === "none" ? "" : value;
                  setForm((current) => ({
                    ...current,
                    department_id: departmentId,
                    semester_ids: departmentId === current.department_id ? current.semester_ids : [],
                  }));
                }}
              >
                <SelectTrigger id="course-department">
                  <SelectValue placeholder="Choose department" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none" disabled>Choose department</SelectItem>
                  {(departments.data ?? []).map((department) => (
                    <SelectItem key={department.id} value={department.id}>{department.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>
            <FormField label="Semesters" className="sm:col-span-2">
              <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-md border border-border p-3">
                {availableSemesters.map((semester) => {
                  const selected = form.semester_ids.includes(semester.id);
                  return (
                    <Button
                      key={semester.id}
                      type="button"
                      size="sm"
                      variant={selected ? "default" : "outline"}
                      aria-pressed={selected}
                      onClick={() =>
                        setForm((current) => ({
                          ...current,
                          semester_ids: selected
                            ? current.semester_ids.filter((id) => id !== semester.id)
                            : [...current.semester_ids, semester.id],
                        }))
                      }
                    >
                      {semester.number ? `Semester ${semester.number} · ` : ""}
                      {semester.name} ({semester.academic_year})
                    </Button>
                  );
                })}
                {!form.department_id ? (
                  <span className="text-xs text-muted-foreground">Choose a department first.</span>
                ) : availableSemesters.length === 0 ? (
                  <span className="text-xs text-muted-foreground">No semesters are available for this department.</span>
                ) : null}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                Select every semester this course is offered in. You can leave this empty and assign semesters later.
              </p>
            </FormField>
            <FormField label="Credits" htmlFor="course-credits" error={fieldErrors.credits}>
              <Input
                id="course-credits"
                type="number"
                min={1}
                max={12}
                value={form.credits}
                onChange={(event) => setForm((current) => ({ ...current, credits: event.target.value }))}
              />
            </FormField>
            <FormField
              label="Description"
              htmlFor="course-description"
              className="sm:col-span-2"
              error={fieldErrors.description}
            >
              <Textarea
                id="course-description"
                value={form.description}
                onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              />
            </FormField>
            {formError ? (
              <p className="sm:col-span-2 rounded-md border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive">
                {formError}
              </p>
            ) : null}
            <DialogFooter className="sm:col-span-2">
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                {editing ? "Save changes" : "Create catalog item"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(assigning)}
        onOpenChange={(open) => {
          if (!open) {
            setAssigning(null);
            setAssignError(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Teachers for {assigning?.name ?? "course"}</DialogTitle>
            <DialogDescription>
              Course assignments are separate from class sections. Assign a class professor to control attendance access.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4">
            <div className="flex flex-col gap-2 sm:flex-row">
              <Select value={selectedProfessor} onValueChange={setSelectedProfessor}>
                <SelectTrigger className="sm:flex-1">
                  <SelectValue placeholder="Choose professor" />
                </SelectTrigger>
                <SelectContent>
                  {availableProfessors.map((professor) => (
                    <SelectItem key={professor.id} value={professor.id}>
                      {professor.full_name} · {professor.employee_id}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button type="button" onClick={() => void handleAssign()} loading={assignLoading}>
                Assign teacher
              </Button>
            </div>
            <div className="space-y-2">
              {assigned.length === 0 ? (
                <p className="rounded-md border border-dashed border-border p-4 text-sm text-muted-foreground">
                  No teachers assigned to this course yet.
                </p>
              ) : (
                assigned.map((item) => (
                  <div key={item.id} className="flex items-center justify-between rounded-md border border-border p-3">
                    <div>
                      <p className="text-sm font-medium">{item.full_name}</p>
                      <p className="text-xs text-muted-foreground">{item.email} · {item.employee_id}</p>
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      loading={assignLoading}
                      onClick={() => void handleUnassign(item.professor_id)}
                    >
                      Unassign
                    </Button>
                  </div>
                ))
              )}
            </div>
            {assignError ? (
              <p className="rounded-md border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive">
                {assignError}
              </p>
            ) : null}
          </div>
          <DialogFooter>
            <Badge variant="secondary">{assigned.length} assigned</Badge>
            <Button type="button" variant="outline" onClick={() => setAssigning(null)}>
              Done
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete course?"
        description={`${deleting?.name ?? "This course"} will be removed from the catalog.`}
        loading={deleteLoading}
        onConfirm={handleDelete}
      />
    </div>
  );
}
