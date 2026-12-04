import { useSearchParams } from "react-router";
import { Button } from "./button";

/** The page is part of the address, so it survives a reload and the back button. */
export function usePage(): [page: number, go: (to: number) => void] {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Math.floor(Number(params.get("page"))) || 1);
  function go(to: number) {
    setParams((old) => {
      if (to === 1) old.delete("page");
      else old.set("page", String(to));
      return old;
    });
  }
  return [page, go];
}

interface Props {
  page: number;
  pages: number;
  go: (to: number) => void;
  /** Names of the two directions. */
  labels?: [back: string, forward: string];
}

export function Pages({ page, pages, go, labels = ["Back", "Next"] }: Props) {
  if (pages <= 1) return null;
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm">
      <Button variant="secondary" size="sm" disabled={page === 1} onClick={() => go(page - 1)}>
        {labels[0]}
      </Button>
      <span className="text-muted">
        Page {page} of {pages}
      </span>
      <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => go(page + 1)}>
        {labels[1]}
      </Button>
    </nav>
  );
}
