import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Confirm } from "@/components/ui/confirm";
import { Field, Input } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { PasswordField, text } from "@/features/auth/auth-form";
import { meQuery, useSignOut } from "@/features/auth/queries";
import { api, unwrap, type Schemas } from "@/lib/api";
import { saveTokens } from "@/lib/auth";

export function Component() {
  const me = useQuery(meQuery);
  return (
    <div className="mx-auto max-w-2xl">
      <title>Settings · PrepPilot</title>
      <h1 className="text-2xl font-semibold">Settings</h1>
      <div className="mt-6 space-y-6">
        {me.isPending ? (
          <Loading>
            <Skeleton className="h-52" />
            <Skeleton className="mt-6 h-64" />
          </Loading>
        ) : me.isLoadingError ? (
          <ErrorState error={me.error} onRetry={() => void me.refetch()} />
        ) : (
          <>
            <Profile user={me.data} />
            {!me.data.is_demo && <Password />}
            <YourData />
          </>
        )}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card aria-label={title}>
      <h2 className="mb-4 font-semibold">{title}</h2>
      {children}
    </Card>
  );
}

function Profile({ user }: { user: Schemas["UserOut"] }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(user.full_name);
  const save = useMutation({
    mutationFn: () => unwrap(api.PATCH("/api/v1/users/me", { body: { full_name: name } })),
    onSuccess: (saved) => {
      queryClient.setQueryData(meQuery.queryKey, saved);
      setName(saved.full_name);
      toast.success("Your name is saved");
    },
  });
  return (
    <Section title="Profile">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <Field label="Name">
          {(ids) => (
            <Input
              {...ids}
              value={name}
              autoComplete="name"
              maxLength={120}
              required
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        {!user.is_demo && (
          <Field label="Email" hint="The address cannot be changed">
            {(ids) => <Input {...ids} value={user.email} readOnly className="text-muted" />}
          </Field>
        )}
        {save.error && <ErrorState error={save.error} />}
        <Button type="submit" loading={save.isPending} disabled={name.trim() === user.full_name}>
          Save
        </Button>
      </form>
    </Section>
  );
}

function Password() {
  const change = useMutation({
    mutationFn: (body: Schemas["PasswordChange"]) =>
      unwrap(api.POST("/api/v1/users/me/password", { body })),
    onSuccess: (tokens) => {
      saveTokens(tokens); // the old ones have just ended
      toast.success("Your password is changed. Other devices are logged out.");
    },
  });
  return (
    <Section title="Password">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          change.mutate(
            {
              current_password: text(values, "current"),
              new_password: text(values, "password"),
            },
            { onSuccess: () => form.reset() },
          );
        }}
      >
        <PasswordField label="Current password" name="current" />
        <PasswordField label="New password" isNew />
        {change.error && <ErrorState error={change.error} />}
        <Button type="submit" loading={change.isPending}>
          Change password
        </Button>
      </form>
    </Section>
  );
}

function YourData() {
  const signOut = useSignOut();
  const exportData = useMutation({
    mutationFn: () => unwrap(api.GET("/api/v1/users/me/export")),
    onSuccess: (data) => {
      const file = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = "preppilot-export.json";
      link.click();
      URL.revokeObjectURL(link.href);
    },
    onError: (error) => toast.error(error.message),
  });
  const remove = useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/v1/users/me")),
    onSuccess: async () => {
      await signOut();
      toast.success("Your account and all its data are deleted");
    },
    onError: (error) => toast.error(error.message),
  });
  return (
    <Section title="Your data">
      <p className="text-sm text-muted">
        Get everything we store about you as one file: resumes, jobs, interviews with your answers,
        and practice.
      </p>
      <Button
        variant="secondary"
        className="mt-3"
        loading={exportData.isPending}
        onClick={() => exportData.mutate()}
      >
        {!exportData.isPending && <Download aria-hidden />}
        Export my data
      </Button>
      <div className="mt-6 border-t pt-6">
        <p className="text-sm text-muted">
          Deleting your account removes all of this at once. Nobody can bring it back.
        </p>
        <Confirm
          trigger={
            <Button variant="danger" className="mt-3" loading={remove.isPending}>
              Delete my account
            </Button>
          }
          title="Delete your account?"
          text="Your resumes, interviews, reports and progress are deleted for good."
          word="delete"
          action="Delete everything"
          onConfirm={() => remove.mutate()}
        />
      </div>
    </Section>
  );
}
