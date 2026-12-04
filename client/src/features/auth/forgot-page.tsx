import { Link } from "react-router";
import { AuthForm, EmailField, text } from "./auth-form";
import { useForgotPassword } from "./queries";

export function Component() {
  const forgot = useForgotPassword();
  if (forgot.isSuccess) {
    return (
      <div role="status">
        <title>Check your email · PrepPilot</title>
        <h1 className="text-xl font-semibold">Check your email</h1>
        <p className="mt-2 text-sm text-muted">
          {forgot.data.detail}. It works once, for 30 minutes.
        </p>
      </div>
    );
  }
  return (
    <AuthForm
      title="Forgot your password?"
      text="We send you a link to choose a new one."
      action="Send the link"
      pending={forgot.isPending}
      error={forgot.error}
      onSubmit={(values) => forgot.mutate({ email: text(values, "email") })}
      footer={
        <Link to="/login" className="text-accent underline">
          Back to log in
        </Link>
      }
    >
      <EmailField />
    </AuthForm>
  );
}
