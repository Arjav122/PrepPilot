import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";

interface Props {
  title: string;
  text?: string;
  action: string;
  pending: boolean;
  error: Error | null;
  onSubmit: (values: FormData) => void;
  children: ReactNode;
  footer?: ReactNode;
}

export function AuthForm({
  title,
  text,
  action,
  pending,
  error,
  onSubmit,
  children,
  footer,
}: Props) {
  return (
    <>
      <title>{`${title} · PrepPilot`}</title>
      <h1 className="text-xl font-semibold">{title}</h1>
      {text && <p className="mt-1 text-sm text-muted">{text}</p>}
      <form
        className="mt-6 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit(new FormData(event.currentTarget));
        }}
      >
        {children}
        {error && <ErrorState error={error} />}
        <Button type="submit" loading={pending} className="w-full">
          {action}
        </Button>
      </form>
      {footer && <div className="mt-6 space-y-1 text-center text-sm text-muted">{footer}</div>}
    </>
  );
}

export function EmailField() {
  return (
    <Field label="Email">
      {(ids) => <Input {...ids} name="email" type="email" autoComplete="email" required />}
    </Field>
  );
}

interface PasswordProps {
  label?: string;
  name?: string;
  /** The user chooses it now, so explain the rule and let password managers suggest one. */
  isNew?: boolean;
}

export function PasswordField({
  label = "Password",
  name = "password",
  isNew = false,
}: PasswordProps) {
  return (
    <Field label={label} hint={isNew && "At least 8 characters"}>
      {(ids) => (
        <Input
          {...ids}
          name={name}
          type="password"
          autoComplete={isNew ? "new-password" : "current-password"}
          minLength={isNew ? 8 : undefined}
          maxLength={128}
          required
        />
      )}
    </Field>
  );
}

/** The text of a form field. */
export function text(values: FormData, name: string): string {
  const value = values.get(name);
  return typeof value === "string" ? value : "";
}
