import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { Pages, usePage } from "@/components/ui/pages";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { api, unwrap, type Schemas } from "@/lib/api";
import { formatDate } from "@/lib/format";

const LIMIT = 10;
const KEY = ["admin-users"];
type Status = "waiting" | "approved";

/** New accounts can look around, but the AI costs money, so a person lets each one in. */
export function Access() {
  const [status, setStatus] = useState<Status>("waiting");
  const [page, go] = usePage();
  const params = { query: { status, limit: LIMIT, offset: (page - 1) * LIMIT } };
  const query = useQuery({
    queryKey: [...KEY, status, page],
    queryFn: () => unwrap(api.GET("/api/v1/admin/users", { params })),
    placeholderData: keepPreviousData,
  });
  return (
    <Card aria-labelledby="access">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="access" className="font-semibold">
            Access to the AI
          </h2>
          <p className="mt-1 text-sm text-muted">
            New accounts can look around. Interviews and other AI features start once you approve
            them.
          </p>
        </div>
        <Select
          aria-label="Show"
          className="w-auto"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value as Status);
            go(1);
          }}
        >
          <option value="waiting">Waiting</option>
          <option value="approved">Approved</option>
        </Select>
      </div>
      <div className="mt-4">
        {query.isPending ? (
          <Loading>
            <Skeleton className="h-24" />
          </Loading>
        ) : query.isLoadingError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <p className="text-sm">
            {status === "waiting" ? "Nobody is waiting." : "No approved accounts yet."}
          </p>
        ) : (
          <>
            <ul className="divide-y">
              {query.data.items.map((account) => (
                <Account key={account.id} account={account} />
              ))}
            </ul>
            <Pages page={page} pages={Math.ceil(query.data.total / LIMIT)} go={go} />
          </>
        )}
      </div>
    </Card>
  );
}

function Account({ account }: { account: Schemas["AccountOut"] }) {
  const queryClient = useQueryClient();
  const change = useMutation({
    mutationFn: (is_approved: boolean) =>
      unwrap(
        api.PATCH("/api/v1/admin/users/{user_id}", {
          params: { path: { user_id: account.id } },
          body: { is_approved },
        }),
      ),
    onSuccess: (changed) => {
      toast.success(changed.is_approved ? `${changed.email} can use the AI now` : `Access removed`);
      return queryClient.invalidateQueries({ queryKey: KEY });
    },
    onError: (error) => toast.error(error.message),
  });
  const busy = change.isPending || change.isSuccess; // until the list is loaded again
  return (
    <li
      aria-label={account.email}
      className="flex flex-wrap items-center justify-between gap-3 py-3"
    >
      <div>
        <p className="font-medium">{account.full_name}</p>
        <p className="text-sm text-muted">
          {account.email} · signed up {formatDate(account.created_at)}
        </p>
      </div>
      {account.is_approved ? (
        <Button size="sm" variant="secondary" disabled={busy} onClick={() => change.mutate(false)}>
          Remove access
        </Button>
      ) : (
        <Button size="sm" disabled={busy} onClick={() => change.mutate(true)}>
          Approve
        </Button>
      )}
    </li>
  );
}
