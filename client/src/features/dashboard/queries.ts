import { queryOptions, type QueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api";

export const dashboardQuery = queryOptions({
  queryKey: ["dashboard"],
  queryFn: () => unwrap(api.GET("/api/v1/dashboard")),
});

export const todayQuery = queryOptions({
  queryKey: ["practice"],
  queryFn: () => unwrap(api.GET("/api/v1/practice/today")),
});

export const PAGE_SIZE = 10;

export function historyQuery(page: number) {
  const query = { limit: PAGE_SIZE, offset: page * PAGE_SIZE };
  return queryOptions({
    queryKey: ["history", page],
    queryFn: () => unwrap(api.GET("/api/v1/interviews", { params: { query } })),
  });
}

/** After an interview or quiz was started or finished, all pages about progress are out of date. */
export async function forgetProgress(queryClient: QueryClient) {
  await Promise.all(
    ["dashboard", "history", "practice", "quizzes"].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] }),
    ),
  );
}
