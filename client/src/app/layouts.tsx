import { LoaderCircle, LogOut, Plus } from "lucide-react";
import { useEffect } from "react";
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  ScrollRestoration,
  useLocation,
  type Location,
} from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { useSignOut, type ReturnState } from "@/features/auth/queries";
import { useServerWaking } from "@/lib/api";
import { useSignedIn } from "@/lib/auth";
import { cn } from "@/lib/format";

/** Around every page: scroll position and the notice that the server is starting. */
export function RootLayout() {
  const waking = useServerWaking();
  useEffect(() => {
    if (!waking) return;
    const id = toast.loading("Waking up the server…", {
      description: "It sleeps when nobody is here. This can take a minute.",
      duration: Infinity,
    });
    return () => {
      toast.dismiss(id);
    };
  }, [waking]);
  return (
    <>
      <ScrollRestoration />
      <Outlet />
    </>
  );
}

function SkipLink() {
  return (
    <a
      href="#main"
      className="sr-only z-50 rounded-lg bg-accent px-4 py-2 text-sm text-white focus:not-sr-only focus:absolute focus:top-3 focus:left-3"
    >
      Skip to content
    </a>
  );
}

export function PublicLayout() {
  const signedIn = useSignedIn();
  return (
    <div className="flex min-h-dvh flex-col">
      <SkipLink />
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link to="/" aria-label="PrepPilot home">
          <Logo />
        </Link>
        <nav aria-label="Account" className="flex gap-2">
          {signedIn ? (
            <Button asChild>
              <Link to="/app">Open the app</Link>
            </Button>
          ) : (
            <>
              <Button asChild variant="ghost">
                <Link to="/login">Log in</Link>
              </Button>
              <Button asChild>
                <Link to="/register">Sign up</Link>
              </Button>
            </>
          )}
        </nav>
      </header>
      <main id="main" className="flex-1">
        <Outlet />
      </main>
      <footer className="border-t">
        <p className="mx-auto max-w-6xl px-4 py-6 text-sm text-muted sm:px-6">
          PrepPilot is an open-source student project. Scores are written by an AI and can be wrong.{" "}
          <a className="text-accent underline" href="https://github.com/Arjav122/PrepPilot">
            Source code
          </a>
        </p>
      </footer>
    </div>
  );
}

/** Log in, sign up and passwords. Signed-in users have no business here, except to set a password. */
export function AuthLayout() {
  const signedIn = useSignedIn();
  const { pathname, state } = useLocation() as Location<ReturnState | null>;
  if (signedIn && pathname !== "/reset") {
    return <Navigate to={state?.from ?? "/app"} replace />;
  }
  return (
    <div className="grid min-h-dvh place-items-center bg-surface px-4 py-10">
      <div className="w-full max-w-sm">
        <Link to="/" aria-label="PrepPilot home" className="mb-6 flex justify-center">
          <Logo />
        </Link>
        <main className="rounded-xl border bg-background p-6 sm:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function AppLayout() {
  const signedIn = useSignedIn();
  const signOut = useSignOut();
  const location = useLocation();
  if (!signedIn) return <Navigate to="/login" replace state={{ from: location.pathname }} />;

  const link = ({ isActive }: { isActive: boolean }) =>
    cn(
      "inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-sm font-medium",
      isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface hover:text-foreground",
    );
  return (
    <div className="min-h-dvh">
      <SkipLink />
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-4 sm:gap-4 sm:px-6">
          <Link
            to="/app"
            aria-label="PrepPilot dashboard"
            className="max-sm:w-7 max-sm:overflow-hidden"
          >
            <Logo />
          </Link>
          <nav aria-label="Main" className="flex flex-1 gap-1">
            <NavLink to="/app" end className={link}>
              Dashboard
            </NavLink>
            <NavLink to="/app/setup" className={link}>
              <Plus className="size-4" aria-hidden />
              New interview
            </NavLink>
          </nav>
          <Button variant="ghost" size="sm" onClick={signOut} aria-label="Log out">
            <LogOut aria-hidden />
            <span className="max-sm:hidden">Log out</span>
          </Button>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
}

/** Shown while the code of the first page is loading. */
export function PageLoading() {
  return (
    <div role="status" aria-label="Loading" className="grid min-h-64 place-items-center">
      <LoaderCircle className="size-6 animate-spin text-muted" aria-hidden />
    </div>
  );
}
