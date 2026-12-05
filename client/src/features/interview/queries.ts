import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { forgetProgress } from "@/features/dashboard/queries";
import { api, unwrap, type Schemas } from "@/lib/api";

export type Interview = Schemas["InterviewOut"];
export type Turn = Schemas["TurnOut"];

export function interviewQuery(id: string) {
  return queryOptions({
    queryKey: ["interviews", id],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/interviews/{interview_id}", { params: { path: { interview_id: id } } }),
      ),
    staleTime: Infinity, // changes only through our own requests, which update it
  });
}

export function reportQuery(id: string) {
  return queryOptions({
    queryKey: ["interviews", id, "report"],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/interviews/{interview_id}/report", {
          params: { path: { interview_id: id } },
        }),
      ),
    staleTime: Infinity, // a finished interview does not change
  });
}

/** What the user can do with the open question. Each result updates the interview on the screen. */
export function useInterviewActions(id: string) {
  const queryClient = useQueryClient();
  const params = { path: { interview_id: id } };

  function update(change: (interview: Interview) => Interview) {
    queryClient.setQueryData(interviewQuery(id).queryKey, (old) => old && change(old));
  }
  function showTurn(turn: Turn, open: boolean) {
    update((interview) => ({
      ...interview,
      current_turn_id: open ? turn.id : null,
      turns: [...interview.turns.filter((other) => other.id !== turn.id), turn],
    }));
  }
  async function onResult({ turn, finished }: Schemas["AnswerResult"]) {
    showTurn(turn, false);
    if (!finished) return;
    update((interview) => ({ ...interview, status: "finished" }));
    await forgetProgress(queryClient);
  }

  return {
    showTurn,
    answer: useMutation({
      mutationFn: (body: Schemas["AnswerRequest"]) =>
        unwrap(api.POST("/api/v1/interviews/{interview_id}/answer", { params, body })),
      onSuccess: onResult,
    }),
    transcribe: useMutation({
      /** `more` adds this recording to the earlier ones of the same answer. */
      mutationFn: ({ wav, more }: { wav: Blob; more: boolean }) => {
        const form = new FormData();
        form.append("file", wav, "answer.wav");
        form.append("more", String(more));
        return unwrap(
          api.POST("/api/v1/interviews/{interview_id}/answer-audio", {
            params,
            body: { file: "", more }, // only for the type, the next line sends the form
            bodySerializer: () => form,
          }),
        );
      },
    }),
    skip: useMutation({
      mutationFn: (body: Schemas["TurnRequest"]) =>
        unwrap(api.POST("/api/v1/interviews/{interview_id}/skip", { params, body })),
      onSuccess: onResult,
    }),
    hint: useMutation({
      mutationFn: (body: Schemas["TurnRequest"]) =>
        unwrap(api.POST("/api/v1/interviews/{interview_id}/hint", { params, body })),
      onSuccess: (turn) => showTurn(turn, true),
    }),
    finish: useMutation({
      mutationFn: () => unwrap(api.POST("/api/v1/interviews/{interview_id}/finish", { params })),
      onSuccess: async (report) => {
        queryClient.setQueryData(reportQuery(id).queryKey, report);
        update((interview) => ({ ...interview, status: report.interview.status }));
        await forgetProgress(queryClient);
      },
    }),
  };
}
