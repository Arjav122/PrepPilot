import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge, Card } from "@/components/ui/card";
import { Pages, usePage } from "@/components/ui/pages";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { Sources } from "@/features/interview/feedback";
import { api, unwrap, type Schemas } from "@/lib/api";
import { cn, topicName } from "@/lib/format";

const LIMIT = 5;
const KEY = ["quiz-items"];

/** Questions by the AI wait here until a person has looked at them. */
export function QuizReview() {
  const [page, go] = usePage();
  const params = { query: { limit: LIMIT, offset: (page - 1) * LIMIT } };
  const query = useQuery({
    queryKey: [...KEY, page],
    queryFn: () => unwrap(api.GET("/api/v1/admin/quiz-items", { params })),
    placeholderData: keepPreviousData,
  });
  return (
    <Card aria-labelledby="review">
      <h2 id="review" className="font-semibold">
        New quiz questions
      </h2>
      <p className="mt-1 text-sm text-muted">
        Written by the AI from the notes. Approved ones are also used in timed quizzes, rejected
        ones never again.
      </p>
      <div className="mt-4">
        {query.isPending ? (
          <Loading>
            <Skeleton className="h-40" />
          </Loading>
        ) : query.isLoadingError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <p className="text-sm">
            {page === 1 ? "Nothing to review." : "Nothing on this page. "}
            {page > 1 && (
              <button type="button" className="text-accent underline" onClick={() => go(1)}>
                First page
              </button>
            )}
          </p>
        ) : (
          <>
            <ul className="divide-y">
              {query.data.items.map((item) => (
                <Item key={item.id} item={item} />
              ))}
            </ul>
            <Pages page={page} pages={Math.ceil(query.data.total / LIMIT)} go={go} />
          </>
        )}
      </div>
    </Card>
  );
}

function Item({ item }: { item: Schemas["ReviewItem"] }) {
  const queryClient = useQueryClient();
  const review = useMutation({
    mutationFn: (review_status: Schemas["ReviewUpdate"]["review_status"]) =>
      unwrap(
        api.PATCH("/api/v1/admin/quiz-items/{item_id}", {
          params: { path: { item_id: item.id } },
          body: { review_status },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
    onError: (error) => toast.error(error.message),
  });
  const busy = review.isPending || review.isSuccess; // until the list is loaded again
  return (
    <li aria-label={item.stem} className="space-y-3 py-5 first:pt-0 last:pb-0">
      <p className="flex gap-1.5">
        <Badge>{topicName(item.topic)}</Badge>
        <Badge className="capitalize">{item.difficulty}</Badge>
      </p>
      <h3 className="font-medium">{item.stem}</h3>
      <ul className="space-y-1 text-sm">
        {item.options.map((option, index) => (
          <li
            key={option}
            className={cn("flex items-center gap-2", index === item.correct_index && "text-good")}
          >
            <Check
              className={cn("size-4 shrink-0", index !== item.correct_index && "invisible")}
              aria-hidden
            />
            {option}
            {index === item.correct_index && <span className="sr-only">(correct)</span>}
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">{item.explanation}</p>
      <Sources sources={item.sources} />
      <div className="flex gap-2">
        <Button size="sm" disabled={busy} onClick={() => review.mutate("approved")}>
          Approve
        </Button>
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => review.mutate("rejected")}
        >
          Reject
        </Button>
      </div>
    </li>
  );
}
