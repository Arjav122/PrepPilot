import { Link, useLocation, type Location } from "react-router";
import { AuthForm, EmailField, PasswordField, text } from "./auth-form";
import { useLogin, type ReturnState } from "./queries";

export function Component() {
  const login = useLogin();
  const { state } = useLocation() as Location<ReturnState | null>;
  return (
    <AuthForm
      title="Welcome back"
      action="Log in"
      pending={login.isPending}
      error={login.error}
      onSubmit={(values) =>
        login.mutate({ email: text(values, "email"), password: text(values, "password") })
      }
      footer={
        <>
          <p>
            New here?{" "}
            <Link to="/register" state={state} className="text-accent underline">
              Create an account
            </Link>
          </p>
          <p>
            <Link to="/forgot" className="text-accent underline">
              Forgot your password?
            </Link>
          </p>
        </>
      }
    >
      <EmailField />
      <PasswordField />
    </AuthForm>
  );
}
