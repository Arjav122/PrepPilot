import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Pages, usePage } from "@/components/ui/pages";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { PAGE_SIZE } from "@/features/dashboard/queries";
import { BANK_TOPICS, cn, ROLE_NAMES, topicName } from "@/lib/format";
import { questionsQuery } from "./queries";
import { IMPORTANCE_NAMES, QuestionCard } from "./question-card";

const lists = [
  [null, "All questions"],
  ["to_revise", "Revision list"],
  ["done", "Done"],
] as const;

const selects = [
  ["topic", "All topics", BANK_TOPICS.map((topic) => [topic, topicName(topic)])],
  ["role", "All roles", Object.entries(ROLE_NAMES)],
  ["difficulty", "All levels", ["easy", "medium", "hard"].map((level) => [level, capital(level)])],
  ["importance", "Any frequency", Object.entries(IMPORTANCE_NAMES)],
] as const;

function capital(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** All filters are part of the address: they survive a reload and can be linked to. */
export function Component() {
  const [params, setParams] = useSearchParams();
  const [page, go] = usePage();
  const status = params.get("status");
  const filters = Object.fromEntries([...params].filter(([name]) => name !== "page"));
  const query = useQuery({
    ...questionsQuery(filters, page - 1),
    placeholderData: keepPreviousData,
  });
  const pages = Math.ceil((query.data?.total ?? 0) / PAGE_SIZE);

  function filter(name: string, value: string) {
    const next = new URLSearchParams(params);
    next.delete("page");
    if (value) next.set(name, value);
    else next.delete(name);
    setParams(next, { replace: true });
  }
  const narrowed = Object.keys(filters).some((name) => name !== "status");

  return (
    <div className="mx-auto max-w-3xl">
      <title>Questions · PrepPilot</title>
      <h1 className="text-2xl font-semibold">Important questions</h1>
      <p className="mt-1 text-muted">
        Think of your own answer first, then compare. What you mark to revise comes up in your daily
        practice.
      </p>

      <nav aria-label="Lists" className="mt-6 flex gap-1 border-b">
        {lists.map(([value, name]) => (
          <Link
            key={name}
            to={value ? `?status=${value}` : "?"}
            aria-current={status === value ? "page" : undefined}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-sm font-medium",
              status === value
                ? "border-accent text-accent"
                : "border-transparent text-muted hover:text-foreground",
            )}
          >
            {name}
          </Link>
        ))}
      </nav>

      <form
        role="search"
        className="mt-4 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          const { value } = event.currentTarget.elements.namedItem("q") as HTMLInputElement;
          filter("q", value.trim());
        }}
      >
        <Input
          key={params.get("q")}
          type="search"
          name="q"
          aria-label="Search questions"
          placeholder="Search, for example: database index"
          maxLength={200}
          defaultValue={params.get("q") ?? ""}
        />
        <Button type="submit" variant="secondary">
          <Search aria-hidden />
          <span className="max-sm:sr-only">Search</span>
        </Button>
      </form>
      <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {selects.map(([name, all, options]) => (
          <Select
            key={name}
            aria-label={capital(name)}
            value={params.get(name) ?? ""}
            onChange={(event) => filter(name, event.target.value)}
          >
            <option value="">{all}</option>
            {options.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        ))}
      </div>

      <div className="mt-6">
        {query.isPending ? (
          <Loading>
            <div className="space-y-3">
              {[1, 2, 3, 4].map((row) => (
                <Skeleton key={row} className="h-32" />
              ))}
            </div>
          </Loading>
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          narrowed || page > 1 ? (
            <EmptyState
              title="No question fits"
              text="Try other words or fewer filters."
              action={
                <Button asChild variant="secondary">
                  <Link to={status ? `?status=${status}` : "?"}>Remove the filters</Link>
                </Button>
              }
            />
          ) : (
            <EmptyState
              title={status ? "This list is empty" : "No questions available"}
              text={
                status
                  ? 'Mark questions as "To revise" or "Done" and find them here again.'
                  : "The question bank is empty at the moment. Please try again later."
              }
            />
          )
        ) : (
          <>
            <p role="status" className="mb-3 text-sm text-muted">
              {query.isPlaceholderData
                ? "Searching…"
                : filters.q
                  ? `The best ${query.data.total === 1 ? "match" : `${query.data.total} matches`}`
                  : `${query.data.total} ${query.data.total === 1 ? "question" : "questions"}`}
            </p>
            <ul className="space-y-3" aria-busy={query.isPlaceholderData}>
              {query.data.items.map((question) => (
                <li key={question.id}>
                  <QuestionCard question={question} />
                </li>
              ))}
            </ul>
            <Pages page={page} pages={pages} go={go} />
          </>
        )}
      </div>
    </div>
  );
}
