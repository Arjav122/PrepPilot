import { Link, useLocation, type Location } from "react-router";
import { Field, Input } from "@/components/ui/field";
import { AuthForm, EmailField, PasswordField, text } from "./auth-form";
import { useRegister, type ReturnState } from "./queries";

export function Component() {
  const register = useRegister();
  const { state } = useLocation() as Location<ReturnState | null>;
  return (
    <AuthForm
      title="Create your account"
      text="Your resume stays private, and you can delete everything at any time."
      action="Sign up"
      pending={register.isPending}
      error={register.error}
      onSubmit={(values) =>
        register.mutate({
          full_name: text(values, "full_name"),
          email: text(values, "email"),
          password: text(values, "password"),
        })
      }
      footer={
        <p>
          Already have an account?{" "}
          <Link to="/login" state={state} className="text-accent underline">
            Log in
          </Link>
        </p>
      }
    >
      <Field label="Name">
        {(ids) => <Input {...ids} name="full_name" autoComplete="name" maxLength={120} required />}
      </Field>
      <EmailField />
      <PasswordField isNew />
    </AuthForm>
  );
}
