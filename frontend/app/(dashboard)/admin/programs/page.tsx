"use client";

import { GraduationCap, Plus, RefreshCw, Save, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { FormField } from "@/components/common/form-field";
import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { SearchableSelect } from "@/components/ui/searchable-select";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import {
  normalizeClass,
  normalizeDepartment,
  normalizeFacultyMember,
  normalizeSemester,
  normalizeStudentOption,
  normalizeSubject,
  normalizeSubjectSemesterAssignment,
} from "@/lib/normalize";
import type {
  ClassItem,
  Department,
  FacultyMember,
  Semester,
  StudentOption,
  Subject,
  SubjectSemesterAssignment,
} from "@/lib/types";
import { cn } from "@/lib/utils";

interface SubjectForm {
  code: string;
  name: string;
  credits: string;
  course_type: string;
  syllabus: string;
  professor_ids: string[];
}

const emptySubjectForm: SubjectForm = {
  code: "",
  name: "",
  credits: "3",
  course_type: "theoretical",
  syllabus: "",
  professor_ids: [],
};

function TeacherPicker({
  faculty,
  selected,
  onToggle,
}: {
  faculty: FacultyMember[];
  selected: string[];
  onToggle: (id: string) => void;
}) {
  if (!faculty.length) {
    return (
      <p className="rounded-md border border-dashed border-border p-3 text-sm text-muted-foreground">
        No teachers in this department yet. Add faculty first.
      </p>
    );
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {faculty.map((teacher) => (
        <label
          key={teacher.id}
          className="flex cursor-pointer items-center gap-2 rounded-md border border-border p-2 text-sm"
        >
          <Checkbox
            checked={selected.includes(teacher.id)}
            onCheckedChange={(checked) => {
              if (checked === true || checked === false) onToggle(teacher.id);
            }}
          />
          <span className="min-w-0">
            <span className="block truncate font-medium">{teacher.full_name}</span>
            <span className="block truncate text-xs text-muted-foreground">
              {teacher.employee_id}
              {teacher.title ? ` · ${teacher.title}` : ""}
            </span>
          </span>
        </label>
      ))}
    </div>
  );
}

function SubjectProgramCard({
  subject,
  semesterId,
  faculty,
  onChanged,
}: {
  subject: Subject;
  semesterId: string;
  faculty: FacultyMember[];
  onChanged: () => void;
}) {
  const [teacherIds, setTeacherIds] = useState<string[]>([]);
  const [syllabus, setSyllabus] = useState(subject.syllabus ?? "");
  const [saving, setSaving] = useState(false);

  const assignmentLoader = useCallback(
    () =>
      api
        .get<unknown>(`/admin/subjects/${subject.id}/assignments`)
        .then((payload) =>
          (Array.isArray(payload) ? payload : []).map(normalizeSubjectSemesterAssignment),
        ),
    [subject.id],
  );
  const assignments = useResource<SubjectSemesterAssignment[]>(
    assignmentLoader,
    true,
    subject.id,
  );
  const currentAssignment = assignments.data?.find(
    (assignment) => assignment.semester_id === semesterId,
  );

  useEffect(() => {
    setTeacherIds(currentAssignment?.teachers.map((teacher) => teacher.id) ?? []);
  }, [currentAssignment]);

  const toggleTeacher = (id: string) =>
    setTeacherIds((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );

  const save = async () => {
    setSaving(true);
    try {
      const existing = (assignments.data ?? []).filter(
        (assignment) => assignment.semester_id !== semesterId,
      );
      await api.put(`/admin/subjects/${subject.id}/assignments`, {
        assignments: [
          ...existing.map((assignment) => ({
            semester_id: assignment.semester_id,
            professor_ids: assignment.teachers.map((teacher) => teacher.id),
          })),
          { semester_id: semesterId, professor_ids: teacherIds },
        ],
      });
      await api.patch(`/admin/subjects/${subject.id}`, {
        syllabus: syllabus.trim() || null,
      });
      toast.success(`${subject.code} updated`);
      assignments.reload();
      onChanged();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className="gap-4 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{subject.code}</Badge>
            <Badge variant="outline">{subject.credits} credits</Badge>
            <Badge variant="outline">{subject.course_type}</Badge>
          </div>
          <h3 className="mt-2 font-semibold">{subject.name}</h3>
          {subject.description ? (
            <p className="mt-1 text-sm text-muted-foreground">{subject.description}</p>
          ) : null}
        </div>
        <Button size="sm" onClick={save} disabled={saving}>
          <Save /> {saving ? "Saving" : "Save"}
        </Button>
      </div>

      <FormField label="Syllabus / course outline" htmlFor={`syllabus-${subject.id}`}>
        <Textarea
          id={`syllabus-${subject.id}`}
          value={syllabus}
          onChange={(event) => setSyllabus(event.target.value)}
          placeholder="Topics, learning outcomes, weekly plan..."
          rows={4}
        />
      </FormField>

      <div className="space-y-2">
        <p className="text-sm font-medium">Teachers for this semester</p>
        <TeacherPicker faculty={faculty} selected={teacherIds} onToggle={toggleTeacher} />
      </div>
    </Card>
  );
}

export default function AdminProgramsPage() {
  const [departmentId, setDepartmentId] = useState("");
  const [semesterNumber, setSemesterNumber] = useState(1);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState<SubjectForm>(emptySubjectForm);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const departmentsLoader = useCallback(
    () => api.getAll("/admin/departments", normalizeDepartment),
    [],
  );
  const departments = useResource<Department[]>(
    departmentsLoader,
    true,
    "admin-programs-departments",
  );

  useEffect(() => {
    if (!departmentId && departments.data?.length) {
      setDepartmentId(departments.data[0].id);
    }
  }, [departmentId, departments.data]);

  const semestersLoader = useCallback(
    () =>
      departmentId
        ? api.getAll("/admin/semesters", normalizeSemester, {
            query: { department_id: departmentId },
          })
        : Promise.resolve([]),
    [departmentId],
  );
  const semesters = useResource<Semester[]>(semestersLoader, true, departmentId);
  const activeSemester = useMemo(
    () => semesters.data?.find((semester) => semester.number === semesterNumber),
    [semesterNumber, semesters.data],
  );

  const subjectsLoader = useCallback(
    () =>
      departmentId && activeSemester
        ? api.getAll("/admin/subjects", normalizeSubject, {
            query: {
              department_id: departmentId,
              semester_id: activeSemester.id,
            },
          })
        : Promise.resolve([]),
    [activeSemester, departmentId],
  );
  const subjects = useResource<Subject[]>(
    subjectsLoader,
    true,
    JSON.stringify([departmentId, activeSemester?.id]),
  );

  const classesLoader = useCallback(
    () =>
      activeSemester
        ? api.getAll("/admin/classes", normalizeClass, {
            query: { semester_id: activeSemester.id },
          })
        : Promise.resolve([]),
    [activeSemester],
  );
  const classes = useResource<ClassItem[]>(classesLoader, true, activeSemester?.id);

  const studentsLoader = useCallback(
    () =>
      departmentId && activeSemester
        ? api.getAll("/admin/students", normalizeStudentOption, {
            query: {
              department_id: departmentId,
              semester_number: activeSemester.number,
            },
          })
        : Promise.resolve([]),
    [activeSemester, departmentId],
  );
  const students = useResource<StudentOption[]>(
    studentsLoader,
    true,
    JSON.stringify([departmentId, activeSemester?.id]),
  );

  const facultyLoader = useCallback(
    () =>
      departmentId
        ? api.getAll("/admin/faculty", normalizeFacultyMember, {
            query: { department_id: departmentId },
          })
        : Promise.resolve([]),
    [departmentId],
  );
  const faculty = useResource<FacultyMember[]>(facultyLoader, true, departmentId);

  const departmentOptions = (departments.data ?? []).map((department) => ({
    value: department.id,
    label: department.name,
    description: department.code,
  }));

  const setField = <K extends keyof SubjectForm>(key: K, value: SubjectForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  const toggleFormTeacher = (id: string) =>
    setForm((current) => ({
      ...current,
      professor_ids: current.professor_ids.includes(id)
        ? current.professor_ids.filter((item) => item !== id)
        : [...current.professor_ids, id],
    }));

  const openCreate = () => {
    setForm(emptySubjectForm);
    setFormError(null);
    setDialogOpen(true);
  };

  const createSubject = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    if (!departmentId || !activeSemester) {
      setFormError("Choose a department and semester first.");
      return;
    }
    if (!form.code.trim() || !form.name.trim()) {
      setFormError("Code and name are required.");
      return;
    }
    const credits = Number(form.credits);
    if (!Number.isInteger(credits) || credits < 1 || credits > 12) {
      setFormError("Credits must be between 1 and 12.");
      return;
    }
    setSaving(true);
    try {
      const created = await api.post<{ id: string }>("/admin/subjects", {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        credits,
        department_id: departmentId,
        course_type: form.course_type,
        syllabus: form.syllabus.trim() || null,
        semester_ids: [activeSemester.id],
        eligible_professor_ids: form.professor_ids,
      });
      await api.put(`/admin/subjects/${created.id}/assignments`, {
        assignments: [
          {
            semester_id: activeSemester.id,
            professor_ids: form.professor_ids,
          },
        ],
      });
      toast.success("Subject added to the program");
      setDialogOpen(false);
      subjects.reload();
    } catch (error) {
      const message = errorMessage(error);
      setFormError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Academic programs"
        title="Department program builder"
        description="Every department has its own 8 semesters, subjects, syllabus, and teacher assignments."
        actions={
          <>
            <Button
              variant="outline"
              onClick={() => {
                semesters.reload();
                subjects.reload();
                classes.reload();
                students.reload();
                faculty.reload();
              }}
            >
              <RefreshCw /> Refresh
            </Button>
            <Button onClick={openCreate} disabled={!activeSemester}>
              <Plus /> Add subject
            </Button>
          </>
        }
      />

      <Card className="gap-5 p-5">
        <div className="grid gap-4 md:grid-cols-[minmax(0,320px)_1fr] md:items-end">
          <FormField label="Department" htmlFor="program-department">
            <SearchableSelect
              id="program-department"
              value={departmentId}
              options={departmentOptions}
              onValueChange={(value) => {
                setDepartmentId(value);
                setSemesterNumber(1);
              }}
              placeholder="Choose a department"
            />
          </FormField>
          <div className="space-y-2">
            <p className="text-sm font-medium">Semester</p>
            <div className="flex flex-wrap gap-2">
              {Array.from({ length: 8 }, (_, index) => index + 1).map((number) => {
                const semester = semesters.data?.find((item) => item.number === number);
                return (
                  <button
                    key={number}
                    type="button"
                    onClick={() => setSemesterNumber(number)}
                    className={cn(
                      "rounded-lg border px-3 py-2 text-left text-sm transition-colors",
                      semesterNumber === number
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border bg-background hover:bg-muted",
                    )}
                  >
                    <span className="block font-semibold">Semester {number}</span>
                    <span
                      className={cn(
                        "block text-xs",
                        semesterNumber === number
                          ? "text-primary-foreground/75"
                          : "text-muted-foreground",
                      )}
                    >
                      {semester?.class_count ?? 0} classes
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </Card>

      <QueryState
        loading={
          departments.loading ||
          subjects.loading ||
          classes.loading ||
          students.loading ||
          faculty.loading
        }
        error={
          departments.error ?? subjects.error ?? classes.error ?? students.error ?? faculty.error
        }
        data={departmentId || departments.loading ? true : null}
        skeleton={<Card className="h-52 animate-pulse bg-muted/40" />}
        emptyTitle="No departments yet"
        emptyDescription="Create a department first; its 8 semester slots will be generated automatically."
        onRetry={() => {
          departments.reload();
          semesters.reload();
          subjects.reload();
          classes.reload();
          students.reload();
          faculty.reload();
        }}
      >
        {() => (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold">
                  {activeSemester?.name ?? `Semester ${semesterNumber}`}
                </h2>
                <p className="text-sm text-muted-foreground">
                  {activeSemester
                    ? `${activeSemester.academic_year} · ${activeSemester.code}`
                    : "This semester slot is not available yet. Refresh the page."}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">
                  <Users /> {students.data?.length ?? 0} students
                </Badge>
                <Badge variant="outline">{classes.data?.length ?? 0} classes</Badge>
                <Badge variant="outline">
                  {faculty.data?.length ?? 0} department teachers
                </Badge>
              </div>
            </div>

            {!activeSemester ? (
              <EmptyState
                title="Semester slot missing"
                description="Refresh to load the department's 8 semester slots."
              />
            ) : (
              <Tabs defaultValue="subjects">
                <TabsList className="h-auto flex-wrap">
                  <TabsTrigger value="subjects">
                    Subjects ({subjects.data?.length ?? 0})
                  </TabsTrigger>
                  <TabsTrigger value="students">
                    Students ({students.data?.length ?? 0})
                  </TabsTrigger>
                  <TabsTrigger value="classes">
                    Classes ({classes.data?.length ?? 0})
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="subjects">
                  {(subjects.data ?? []).length ? (
                    <div className="grid gap-4 xl:grid-cols-2">
                      {(subjects.data ?? []).map((subject) => (
                        <SubjectProgramCard
                          key={subject.id}
                          subject={subject}
                          semesterId={activeSemester.id}
                          faculty={faculty.data ?? []}
                          onChanged={subjects.reload}
                        />
                      ))}
                    </div>
                  ) : (
                    <EmptyState
                      title="No subjects in this semester"
                      description="Add the subjects that belong to this department and semester."
                    />
                  )}
                </TabsContent>

                <TabsContent value="students">
                  {(students.data ?? []).length ? (
                    <div className="overflow-x-auto rounded-lg border">
                      <table className="w-full text-sm">
                        <thead className="bg-muted/50 text-left">
                          <tr>
                            <th className="px-4 py-3 font-medium">Student</th>
                            <th className="px-4 py-3 font-medium">University ID</th>
                            <th className="px-4 py-3 font-medium">Email</th>
                            <th className="px-4 py-3 font-medium">Semester</th>
                            <th className="px-4 py-3 font-medium">Section</th>
                            <th className="px-4 py-3 font-medium">Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(students.data ?? []).map((student) => (
                            <tr key={student.id} className="border-t">
                              <td className="px-4 py-3 font-medium">{student.full_name}</td>
                              <td className="px-4 py-3 text-muted-foreground">
                                {student.university_id || "—"}
                              </td>
                              <td className="px-4 py-3 text-muted-foreground">{student.email}</td>
                              <td className="px-4 py-3">
                                <Badge variant="outline">
                                  Semester {student.year_level ?? semesterNumber}
                                </Badge>
                              </td>
                              <td className="px-4 py-3 text-muted-foreground">
                                {student.section || "—"}
                              </td>
                              <td className="px-4 py-3">
                                <Badge variant={student.is_active ? "secondary" : "outline"}>
                                  {student.is_active ? "Active" : "Inactive"}
                                </Badge>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <EmptyState
                      title="No students in this semester"
                      description="Students appear here when their year level matches this semester or they are enrolled in one of its classes."
                    />
                  )}
                </TabsContent>

                <TabsContent value="classes">
                  {(classes.data ?? []).length ? (
                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                      {(classes.data ?? []).map((classItem) => (
                        <Card key={classItem.id} className="gap-3 p-4">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge variant="secondary">
                                  {classItem.course_name || classItem.name}
                                </Badge>
                                {classItem.section ? (
                                  <Badge variant="outline">Section {classItem.section}</Badge>
                                ) : null}
                              </div>
                              <p className="mt-2 text-sm text-muted-foreground">
                                {classItem.professor_name || "No teacher assigned"}
                              </p>
                            </div>
                            <Badge variant={classItem.is_active === false ? "outline" : "secondary"}>
                              {classItem.is_active === false ? "Inactive" : "Active"}
                            </Badge>
                          </div>
                          <div className="flex flex-wrap gap-3 text-sm text-muted-foreground">
                            <span>
                              {classItem.enrolled_count ?? 0}/{classItem.capacity ?? "—"} students
                            </span>
                            {classItem.schedule_days.length ? (
                              <span>{classItem.schedule_days.join(", ")}</span>
                            ) : null}
                            {classItem.start_time && classItem.end_time ? (
                              <span>
                                {classItem.start_time}–{classItem.end_time}
                              </span>
                            ) : null}
                          </div>
                        </Card>
                      ))}
                    </div>
                  ) : (
                    <EmptyState
                      title="No classes in this semester"
                      description="Create a class from the Classes page to see its course, teacher, and enrollment here."
                    />
                  )}
                </TabsContent>
              </Tabs>
            )}
          </div>
        )}
      </QueryState>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Add subject to program</DialogTitle>
            <DialogDescription>
              {activeSemester?.name ?? "Semester"} · subjects and teachers stay inside this
              department.
            </DialogDescription>
          </DialogHeader>
          <form className="space-y-4" onSubmit={createSubject}>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label="Subject code" htmlFor="program-subject-code" required>
                <Input
                  id="program-subject-code"
                  value={form.code}
                  onChange={(event) => setField("code", event.target.value)}
                  placeholder="CS-101"
                />
              </FormField>
              <FormField label="Subject name" htmlFor="program-subject-name" required>
                <Input
                  id="program-subject-name"
                  value={form.name}
                  onChange={(event) => setField("name", event.target.value)}
                  placeholder="Introduction to Computing"
                />
              </FormField>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label="Credit hours" htmlFor="program-subject-credits">
                <Input
                  id="program-subject-credits"
                  type="number"
                  min={1}
                  max={12}
                  value={form.credits}
                  onChange={(event) => setField("credits", event.target.value)}
                />
              </FormField>
              <FormField label="Subject type" htmlFor="program-subject-type">
                <Select
                  value={form.course_type}
                  onValueChange={(value) => setField("course_type", value)}
                >
                  <SelectTrigger id="program-subject-type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="theoretical">Theoretical</SelectItem>
                    <SelectItem value="practical">Practical</SelectItem>
                    <SelectItem value="laboratory">Laboratory</SelectItem>
                  </SelectContent>
                </Select>
              </FormField>
            </div>
            <FormField label="Syllabus / course outline" htmlFor="program-subject-syllabus">
              <Textarea
                id="program-subject-syllabus"
                value={form.syllabus}
                onChange={(event) => setField("syllabus", event.target.value)}
                rows={4}
                placeholder="Topics, learning outcomes, weekly plan..."
              />
            </FormField>
            <div className="space-y-2">
              <p className="text-sm font-medium">Assign teachers</p>
              <TeacherPicker
                faculty={faculty.data ?? []}
                selected={form.professor_ids}
                onToggle={toggleFormTeacher}
              />
            </div>
            {formError ? <p className="text-sm text-destructive">{formError}</p> : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving || !activeSemester}>
                <GraduationCap /> {saving ? "Adding" : "Add subject"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
