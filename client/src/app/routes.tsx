import type { RouteObject } from "react-router";
import { ErrorPage, NotFoundPage } from "./error-pages";
import { AppLayout, AuthLayout, PageLoading, PublicLayout, RootLayout } from "./layouts";

/** Every page is a separate file that is loaded when it is needed. */
export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    errorElement: <ErrorPage />,
    hydrateFallbackElement: <PageLoading />,
    children: [
      {
        element: <PublicLayout />,
        children: [
          { index: true, lazy: () => import("@/features/landing/landing-page") },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
      {
        element: <AuthLayout />,
        children: [
          { path: "login", lazy: () => import("@/features/auth/login-page") },
          { path: "register", lazy: () => import("@/features/auth/register-page") },
          { path: "forgot", lazy: () => import("@/features/auth/forgot-page") },
          { path: "reset", lazy: () => import("@/features/auth/reset-page") },
        ],
      },
      {
        path: "app",
        element: <AppLayout />,
        children: [
          {
            // An error on one page keeps the navigation usable.
            errorElement: <ErrorPage />,
            children: [
              { index: true, lazy: () => import("@/features/dashboard/dashboard-page") },
              { path: "setup", lazy: () => import("@/features/setup/setup-page") },
              { path: "interview/:id", lazy: () => import("@/features/interview/interview-page") },
              { path: "report/:id", lazy: () => import("@/features/report/report-page") },
              { path: "*", element: <NotFoundPage /> },
            ],
          },
        ],
      },
    ],
  },
];
