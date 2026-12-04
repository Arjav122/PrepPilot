import { Link, useRouteError } from "react-router";
import { Button } from "@/components/ui/button";

interface MessageProps {
  code?: string;
  title: string;
  text: string;
}

function PageMessage({ code, title, text }: MessageProps) {
  return (
    <div className="mx-auto max-w-md px-4 py-24 text-center">
      <title>{`${title} · PrepPilot`}</title>
      {code && <p className="text-sm font-semibold text-accent">{code}</p>}
      <h1 className="mt-2 text-2xl font-semibold">{title}</h1>
      <p className="mt-2 text-muted">{text}</p>
      <Button asChild className="mt-6">
        <Link to="/">Back to the start</Link>
      </Button>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <PageMessage
      code="404"
      title="This page does not exist"
      text="The link may be old, or the address has a typo."
    />
  );
}

export function ErrorPage() {
  console.error(useRouteError());
  return (
    <PageMessage
      title="Something went wrong"
      text="This page could not be shown. Reload it, or go back to the start."
    />
  );
}
