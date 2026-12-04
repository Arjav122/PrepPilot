import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { clearTokens } from "@/lib/auth";
import { AuthForm, PasswordField, text } from "./auth-form";
import { useResetPassword } from "./queries";

export function Component() {
  const reset = useResetPassword();
  const navigate = useNavigate();
  // The token is behind the #, so it is never sent to a server with the address.
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token"));
  useEffect(() => {
    history.replaceState(history.state, "", location.pathname); // and not kept in the history
  }, []);

  if (!token) {
    return (
      <>
        <title>Link not valid · PrepPilot</title>
        <h1 className="text-xl font-semibold">This link is not complete</h1>
        <p className="mt-2 text-sm text-muted">
          Open the link from the email again, or get a new one.
        </p>
        <Button asChild className="mt-6 w-full">
          <Link to="/forgot">Get a new link</Link>
        </Button>
      </>
    );
  }
  return (
    <AuthForm
      title="Choose a new password"
      text="This logs you out on all devices."
      action="Save password"
      pending={reset.isPending}
      error={reset.error}
      onSubmit={(values) =>
        reset.mutate(
          { token, new_password: text(values, "password") },
          {
            onSuccess: () => {
              clearTokens();
              toast.success("Your password is changed. Please log in.");
              void navigate("/login");
            },
          },
        )
      }
    >
      <PasswordField label="New password" isNew />
    </AuthForm>
  );
}
