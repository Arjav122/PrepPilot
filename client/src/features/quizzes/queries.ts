import { queryOptions } from "@tanstack/react-query";
import { PAGE_SIZE } from "@/features/dashboard/queries";
import { api, unwrap, type Schemas } from "@/lib/api";

export type Quiz = Schemas["QuizOut"];
export type QuizQuestion = Schemas["QuizQuestion"];

export function quizQuery(id: string) {
  return queryOptions({
    queryKey: ["quiz", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/quizzes/{quiz_id}", { params: { path: { quiz_id: id } } })),
  });
}

export function quizzesQuery(page: number) {
  const query = { limit: PAGE_SIZE, offset: page * PAGE_SIZE };
  return queryOptions({
    queryKey: ["quizzes", page],
    queryFn: () => unwrap(api.GET("/api/v1/quizzes", { params: { query } })),
  });
}
