import { useQuery } from "@tanstack/react-query";
import { CircleUser, LoaderCircle, Menu, Plus } from "lucide-react";
import { DropdownMenu } from "radix-ui";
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
import { meQuery, useSignOut, type ReturnState } from "@/features/auth/queries";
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

const pages = [
  ["/app", "Dashboard"],
  ["/app/practice", "Practice"],
  ["/app/questions", "Questions"],
  ["/app/quizzes", "Quizzes"],
  ["/app/history", "History"],
] as const;

export function AppLayout() {
  const signedIn = useSignedIn();
  const location = useLocation();
  if (!signedIn) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return (
    <div className="min-h-dvh">
      <SkipLink />
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-4 sm:px-6">
          <Link to="/app" aria-label="PrepPilot dashboard">
            <Logo />
          </Link>
          <nav aria-label="Main" className="ml-4 flex gap-1 max-[52rem]:hidden">
            {pages.map(([to, name]) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/app"}
                className={({ isActive }) =>
                  cn(
                    "inline-flex h-8 items-center rounded-lg px-3 text-sm font-medium",
                    isActive
                      ? "bg-accent-soft text-accent"
                      : "text-muted hover:bg-surface hover:text-foreground",
                  )
                }
              >
                {name}
              </NavLink>
            ))}
          </nav>
          <Button asChild size="sm" className="ml-auto">
            <Link to="/app/setup">
              <Plus aria-hidden />
              New interview
            </Link>
          </Button>
          <AccountMenu />
        </div>
      </header>
      <DemoNotice />
      <AccessNotice />
      <main id="main" className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
}

/** The account, and on small screens also the pages that do not fit into the header. */
function AccountMenu() {
  const me = useQuery(meQuery);
  const signOut = useSignOut();
  const item =
    "flex h-9 cursor-pointer items-center rounded-md px-3 text-sm outline-none data-highlighted:bg-surface";
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button variant="ghost" size="sm" aria-label="Menu" className="px-2">
          <CircleUser className="size-5! max-[52rem]:hidden" aria-hidden />
          <Menu className="size-5! min-[52rem]:hidden" aria-hidden />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="z-40 w-56 rounded-xl border bg-background p-1.5 shadow-lg"
        >
          {me.data && (
            <DropdownMenu.Label className="truncate border-b px-3 pt-1 pb-2 text-sm text-muted">
              {me.data.full_name}
            </DropdownMenu.Label>
          )}
          <div className="border-b py-1 min-[52rem]:hidden">
            {pages.map(([to, name]) => (
              <DropdownMenu.Item key={to} asChild className={item}>
                <Link to={to}>{name}</Link>
              </DropdownMenu.Item>
            ))}
          </div>
          <DropdownMenu.Item asChild className={cn(item, "mt-1")}>
            <Link to="/app/settings">Settings</Link>
          </DropdownMenu.Item>
          {me.data?.role === "admin" && (
            <DropdownMenu.Item asChild className={item}>
              <Link to="/admin">Admin</Link>
            </DropdownMenu.Item>
          )}
          <DropdownMenu.Item className={item} onSelect={() => void signOut()}>
            Log out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function DemoNotice() {
  const me = useQuery(meQuery);
  const signOut = useSignOut("/register");
  if (!me.data?.is_demo) return null;
  return (
    <aside aria-label="Demo account" className="border-b bg-accent-soft">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-2.5 text-sm sm:px-6">
        <p>
          This is a demo with sample data, deleted after a day. You can look around; the AI features
          need your own account.
        </p>
        <Button size="sm" variant="secondary" onClick={() => void signOut()}>
          Create your own account
        </Button>
      </div>
    </aside>
  );
}

/** The AI costs money per call, so a new account waits until the admin approves it. */
function AccessNotice() {
  const me = useQuery(meQuery);
  if (!me.data || me.data.is_demo || me.data.can_use_ai) return null;
  return (
    <aside aria-label="Waiting for approval" className="border-b bg-accent-soft">
      <p className="mx-auto max-w-5xl px-4 py-2.5 text-sm sm:px-6">
        Your account is waiting for approval. You can look around already; interviews and the other
        AI features open once the admin approves it.
      </p>
    </aside>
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
