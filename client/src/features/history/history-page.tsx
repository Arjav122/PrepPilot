import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Pages, usePage } from "@/components/ui/pages";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { historyQuery, PAGE_SIZE } from "@/features/dashboard/queries";
import { InterviewList } from "./interview-list";

export function Component() {
  const [page, go] = usePage();
  const query = useQuery({ ...historyQuery(page - 1), placeholderData: keepPreviousData });
  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / PAGE_SIZE));

  return (
    <>
      <title>History · PrepPilot</title>
      <h1 className="text-2xl font-semibold">All interviews</h1>
      <div className="mt-6">
        {query.isPending ? (
          <Loading>
            <div className="space-y-3">
              {[1, 2, 3].map((row) => (
                <Skeleton key={row} className="h-18" />
              ))}
            </div>
          </Loading>
        ) : query.isLoadingError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.total === 0 ? (
          <EmptyState
            title="No interviews yet"
            text="Your interviews and their reports will be listed here."
            action={
              <Button asChild>
                <Link to="/app/setup">Set up your first interview</Link>
              </Button>
            }
          />
        ) : query.data.items.length === 0 ? (
          <EmptyState
            title="There is nothing on this page"
            text={`You have ${pages} ${pages === 1 ? "page" : "pages"} of interviews.`}
            action={<Button onClick={() => go(1)}>Go to the first page</Button>}
          />
        ) : (
          <>
            <InterviewList interviews={query.data.items} />
            <Pages page={page} pages={pages} go={go} labels={["Newer", "Older"]} />
          </>
        )}
      </div>
    </>
  );
}
