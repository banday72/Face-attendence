"use client";

import { Megaphone, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { FormField } from "@/components/common/form-field";
import { PageHeader } from "@/components/common/page-header";
import { QueryState } from "@/components/common/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import {
  normalizeAnnouncements,
  type AnnouncementItem,
} from "@/components/common/announcement-notice";
import { formatDateTime } from "@/lib/utils";

const emptyForm = {
  title: "",
  message: "",
  severity: "info" as AnnouncementItem["severity"],
};

export default function AdminAnnouncementsPage() {
  const loader = useCallback(
    () => api.get<unknown>("/admin/announcements").then(normalizeAnnouncements),
    [],
  );
  const announcements = useResource(loader);
  const [form, setForm] = useState(emptyForm);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<AnnouncementItem | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (!form.title.trim()) errors.title = "Enter a title.";
    if (!form.message.trim()) errors.message = "Enter a message.";
    setFieldErrors(errors);
    if (Object.keys(errors).length) return;

    setSaving(true);
    setFormError(null);
    try {
      await api.post("/admin/announcements", {
        title: form.title.trim(),
        message: form.message.trim(),
        severity: form.severity,
      });
      setForm(emptyForm);
      toast.success("Announcement published to all dashboards");
      announcements.reload();
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setDeleteLoading(true);
    try {
      await api.delete(`/admin/announcements/${deleting.id}`);
      toast.success("Announcement removed from all dashboards");
      setDeleting(null);
      announcements.reload();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Administration"
        title="Announcements"
        description="Publish a notice that pops up and stays visible on every dashboard until you remove it."
        actions={
          <Button variant="outline" onClick={announcements.reload}>
            <RefreshCw /> Refresh
          </Button>
        }
      />

      <Card className="p-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Plus className="size-4" /> New announcement
          </div>
          {formError ? (
            <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
            <FormField label="Title" htmlFor="announcement-title" required error={fieldErrors.title}>
              <Input
                id="announcement-title"
                value={form.title}
                onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))}
                placeholder="Exam schedule update"
                maxLength={200}
              />
            </FormField>
            <FormField label="Severity" htmlFor="announcement-severity">
              <Select
                value={form.severity}
                onValueChange={(value) =>
                  setForm((current) => ({
                    ...current,
                    severity: value as AnnouncementItem["severity"],
                  }))
                }
              >
                <SelectTrigger id="announcement-severity">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="info">Info</SelectItem>
                  <SelectItem value="warning">Warning</SelectItem>
                  <SelectItem value="danger">Urgent</SelectItem>
                </SelectContent>
              </Select>
            </FormField>
          </div>
          <FormField label="Message" htmlFor="announcement-message" required error={fieldErrors.message}>
            <Textarea
              id="announcement-message"
              value={form.message}
              onChange={(event) => setForm((current) => ({ ...current, message: event.target.value }))}
              placeholder="Write the announcement that everyone will see..."
              maxLength={4000}
              rows={4}
            />
          </FormField>
          <Button type="submit" loading={saving}>
            <Megaphone /> Publish announcement
          </Button>
        </form>
      </Card>

      <QueryState
        loading={announcements.loading}
        error={announcements.error}
        data={announcements.data}
        onRetry={announcements.reload}
        skeleton={<Card className="h-32" />}
      >
        {(items) =>
          items.length ? (
            <div className="space-y-3">
              {items.map((item) => (
                <Card key={item.id} className="flex items-start gap-3 p-4">
                  <Megaphone className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold">{item.title}</p>
                      <Badge variant="outline" className="capitalize">
                        {item.severity}
                      </Badge>
                      {item.created_at ? (
                        <span className="text-xs text-muted-foreground">
                          {formatDateTime(item.created_at)}
                        </span>
                      ) : null}
                    </div>
                    <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                      {item.message}
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${item.title}`}
                    onClick={() => setDeleting(item)}
                  >
                    <Trash2 className="text-destructive" />
                  </Button>
                </Card>
              ))}
            </div>
          ) : (
            <Card className="p-8 text-center text-sm text-muted-foreground">
              No active announcements. Published notices will appear here and on all dashboards.
            </Card>
          )
        }
      </QueryState>

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
        title="Remove announcement?"
        description="This removes the notice from every dashboard immediately."
        confirmLabel="Remove"
        loading={deleteLoading}
        onConfirm={handleDelete}
      />
    </div>
  );
}
