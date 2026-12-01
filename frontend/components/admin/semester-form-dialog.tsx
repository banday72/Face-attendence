"use client";

import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FormField } from "@/components/common/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { ApiError, api, errorMessage } from "@/lib/api";
import type { Department, Semester } from "@/lib/types";

export interface SemesterFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: Semester | null;
  defaultDepartmentId?: string;
  departments: Department[];
  onSaved: () => void;
}

interface SemesterForm {
  name: string;
  code: string;
  number: string;
  academic_year: string;
  session: string;
  department_id: string;
  program: string;
  start_date: string;
  end_date: string;
  registration_start: string;
  registration_end: string;
  exam_start: string;
  exam_end: string;
  is_active: boolean;
}

const emptyForm = (departmentId = ""): SemesterForm => ({
  name: "",
  code: "",
  number: "",
  academic_year: String(new Date().getFullYear()),
  session: "",
  department_id: departmentId,
  program: "",
  start_date: "",
  end_date: "",
  registration_start: "",
  registration_end: "",
  exam_start: "",
  exam_end: "",
  is_active: false,
});

export function SemesterFormDialog({
  open,
  onOpenChange,
  editing,
  defaultDepartmentId = "",
  departments,
  onSaved,
}: SemesterFormDialogProps) {
  const [form, setForm] = useState<SemesterForm>(() => emptyForm(defaultDepartmentId));
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    if (!editing) {
      setForm(emptyForm(defaultDepartmentId));
    } else {
      setForm({
        name: editing.name,
        code: editing.code,
        number: editing.number ? String(editing.number) : "",
        academic_year: editing.academic_year,
        session: editing.session ?? "",
        department_id: editing.department_id ?? "",
        program: editing.program ?? "",
        start_date: editing.start_date ?? "",
        end_date: editing.end_date ?? "",
        registration_start: editing.registration_start ?? "",
        registration_end: editing.registration_end ?? "",
        exam_start: editing.exam_start ?? "",
        exam_end: editing.exam_end ?? "",
        is_active: editing.is_active,
      });
    }
    setFormError(null);
    setFieldErrors({});
  }, [defaultDepartmentId, editing, open]);

  const setField = (key: keyof SemesterForm, value: string | boolean) =>
    setForm((current) => ({ ...current, [key]: value }));

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: Record<string, string> = {};
    if (form.name.trim().length < 2) nextErrors.name = "Semester name is required.";
    if (form.code.trim().length < 2) nextErrors.code = "Use a code of at least 2 characters.";
    if (form.academic_year.trim().length < 4) nextErrors.academic_year = "Academic year is required.";
    const ranges: Array<[string, string, string]> = [
      ["end_date", form.start_date, form.end_date],
      ["registration_end", form.registration_start, form.registration_end],
      ["exam_end", form.exam_start, form.exam_end],
    ];
    ranges.forEach(([field, start, end]) => {
      if (start && end && end < start) nextErrors[field] = "End date must be on or after start date.";
    });
    setFieldErrors(nextErrors);
    if (Object.keys(nextErrors).length) return;

    setSaving(true);
    setFormError(null);
    try {
      const payload = {
        name: form.name.trim(),
        code: form.code.trim(),
        number: form.number ? Number(form.number) : undefined,
        academic_year: form.academic_year.trim(),
        session: form.session.trim() || undefined,
        department_id: form.department_id || undefined,
        program: form.program.trim() || undefined,
        start_date: form.start_date || undefined,
        end_date: form.end_date || undefined,
        registration_start: form.registration_start || undefined,
        registration_end: form.registration_end || undefined,
        exam_start: form.exam_start || undefined,
        exam_end: form.exam_end || undefined,
        is_active: form.is_active,
      };
      if (editing) {
        await api.patch(`/admin/semesters/${editing.id}`, payload);
        toast.success("Semester updated");
      } else {
        await api.post("/admin/semesters", payload);
        toast.success("Semester created");
      }
      onOpenChange(false);
      onSaved();
    } catch (caught) {
      const message = errorMessage(caught);
      setFormError(message);
      if (caught instanceof ApiError) setFieldErrors(caught.fields);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit semester" : "New semester"}</DialogTitle>
          <DialogDescription>Add as many semesters as you need. Multiple semesters can be active.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-3" noValidate>
          <FormField label="Name" htmlFor="semester-name" required error={fieldErrors.name}>
            <Input id="semester-name" value={form.name} onChange={(event) => setField("name", event.target.value)} placeholder="Fall 2026" />
          </FormField>
          <FormField label="Code" htmlFor="semester-code" required error={fieldErrors.code}>
            <Input id="semester-code" value={form.code} onChange={(event) => setField("code", event.target.value)} placeholder="F2026" />
          </FormField>
          <FormField label="Number" htmlFor="semester-number" error={fieldErrors.number}>
            <Input id="semester-number" type="number" min={1} max={8} value={form.number} onChange={(event) => setField("number", event.target.value)} />
          </FormField>
          <FormField label="Academic year" htmlFor="semester-year" required error={fieldErrors.academic_year}>
            <Input id="semester-year" value={form.academic_year} onChange={(event) => setField("academic_year", event.target.value)} placeholder="2026/2027" />
          </FormField>
          <FormField label="Session" htmlFor="semester-session" error={fieldErrors.session}>
            <Input id="semester-session" value={form.session} onChange={(event) => setField("session", event.target.value)} placeholder="Morning" />
          </FormField>
          <FormField label="Program" htmlFor="semester-program" error={fieldErrors.program}>
            <Input id="semester-program" value={form.program} onChange={(event) => setField("program", event.target.value)} placeholder="Computer Science" />
          </FormField>
          <FormField label="Department" htmlFor="semester-department" className="sm:col-span-2" error={fieldErrors.department_id}>
            <Select
              value={form.department_id || "none"}
              onValueChange={(value) => setField("department_id", value === "none" ? "" : value)}
            >
              <SelectTrigger id="semester-department">
                <SelectValue placeholder="All departments" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">All departments</SelectItem>
                {departments.map((department) => (
                  <SelectItem key={department.id} value={department.id}>{department.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label="Start date" htmlFor="semester-start" error={fieldErrors.start_date}>
            <Input id="semester-start" type="date" value={form.start_date} onChange={(event) => setField("start_date", event.target.value)} />
          </FormField>
          <FormField label="End date" htmlFor="semester-end" error={fieldErrors.end_date}>
            <Input id="semester-end" type="date" value={form.end_date} onChange={(event) => setField("end_date", event.target.value)} />
          </FormField>
          <FormField label="Registration start" htmlFor="semester-registration-start" error={fieldErrors.registration_start}>
            <Input id="semester-registration-start" type="date" value={form.registration_start} onChange={(event) => setField("registration_start", event.target.value)} />
          </FormField>
          <FormField label="Registration end" htmlFor="semester-registration-end" error={fieldErrors.registration_end}>
            <Input id="semester-registration-end" type="date" value={form.registration_end} onChange={(event) => setField("registration_end", event.target.value)} />
          </FormField>
          <FormField label="Exam start" htmlFor="semester-exam-start" error={fieldErrors.exam_start}>
            <Input id="semester-exam-start" type="date" value={form.exam_start} onChange={(event) => setField("exam_start", event.target.value)} />
          </FormField>
          <FormField label="Exam end" htmlFor="semester-exam-end" error={fieldErrors.exam_end}>
            <Input id="semester-exam-end" type="date" value={form.exam_end} onChange={(event) => setField("exam_end", event.target.value)} />
          </FormField>
          <div className="flex items-center justify-between rounded-md border border-border p-3 sm:col-span-3">
            <div>
              <p className="text-sm font-medium">Active semester</p>
              <p className="text-xs text-muted-foreground">Active semesters can be used by classes and reports together.</p>
            </div>
            <Switch checked={form.is_active} onCheckedChange={(checked) => setField("is_active", checked)} aria-label="Active semester" />
          </div>
          {formError ? (
            <p className="sm:col-span-3 rounded-md border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive">
              {formError}
            </p>
          ) : null}
          <DialogFooter className="sm:col-span-3">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={saving} disabled={saving}>
              {editing ? "Save changes" : "Create semester"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
