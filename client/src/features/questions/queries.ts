import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { dashboardQuery, PAGE_SIZE } from "@/features/dashboard/queries";
import { api, unwrap, type Schemas } from "@/lib/api";
import type { paths } from "@/lib/schema";

export type Question = Schemas["QuestionSummary"];
type Query = NonNullable<paths["/api/v1/questions"]["get"]["parameters"]["query"]>;

export function questionsQuery(filters: Record<string, string>, page: number) {
  // The filters come from the address. The server refuses values that it does not know.
  const query = { ...filters, limit: PAGE_SIZE, offset: page * PAGE_SIZE } as Query;
  return queryOptions({
    queryKey: ["questions", query],
    queryFn: () => unwrap(api.GET("/api/v1/questions", { params: { query } })),
  });
}

export function answerQuery(id: string) {
  return queryOptions({
    queryKey: ["question", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/questions/{question_id}", { params: { path: { question_id: id } } })),
  });
}

/** Set or remove (null) the bookmark of a question. */
export function useBookmark(id: string) {
  const queryClient = useQueryClient();
  const params = { path: { question_id: id } };
  const url = "/api/v1/questions/{question_id}/bookmark";
  return useMutation({
    mutationFn: async (body: Schemas["BookmarkUpdate"] | null) => {
      if (body) return unwrap(api.PUT(url, { params, body }));
      await unwrap(api.DELETE(url, { params }));
      return null;
    },
    onSuccess: async (bookmark) => {
      queryClient.setQueriesData<Schemas["PageOut_QuestionSummary_"]>(
        { queryKey: ["questions"] },
        (old) =>
          old && {
            ...old,
            items: old.items.map((item) => (item.id === id ? { ...item, bookmark } : item)),
          },
      );
      // Not loaded again at once: a question that leaves the list stays visible until the next visit.
      await queryClient.invalidateQueries({ queryKey: ["questions"], refetchType: "none" });
      await queryClient.invalidateQueries({ queryKey: dashboardQuery.queryKey });
    },
    onError: (error) => toast.error(error.message),
  });
}
