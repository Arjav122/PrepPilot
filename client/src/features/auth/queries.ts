import { useMutation } from "@tanstack/react-query";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router";
import { api, unwrap, type Schemas } from "@/lib/api";
import { clearTokens, getRefreshToken, saveTokens } from "@/lib/auth";

/** Where to go after signing in. Passed along by the router when a page needs an account. */
export interface ReturnState {
  from?: string;
}

export function useLogin() {
  return useMutation({
    mutationFn: (body: Schemas["LoginRequest"]) => unwrap(api.POST("/api/v1/auth/login", { body })),
    onSuccess: saveTokens, // the layout sees this and leaves the page
  });
}

export function useRegister() {
  return useMutation({
    mutationFn: (body: Schemas["RegisterRequest"]) =>
      unwrap(api.POST("/api/v1/auth/register", { body })),
    onSuccess: saveTokens,
  });
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: (body: Schemas["ForgotPasswordRequest"]) =>
      unwrap(api.POST("/api/v1/auth/forgot-password", { body })),
  });
}

export function useResetPassword() {
  return useMutation({
    mutationFn: (body: Schemas["ResetPasswordRequest"]) =>
      unwrap(api.POST("/api/v1/auth/reset-password", { body })),
  });
}

export function useSignOut() {
  const navigate = useNavigate();
  return async () => {
    const refresh_token = getRefreshToken();
    // Without tokens the app layout goes to the login page, and would return to this page after it.
    // The second navigation replaces that one, so it has to come after the layout has rendered.
    flushSync(clearTokens);
    await navigate("/");
    // The user is signed out here even if the server cannot be reached.
    if (refresh_token !== null) {
      await api.POST("/api/v1/auth/logout", { body: { refresh_token } }).catch(() => undefined);
    }
  };
}
