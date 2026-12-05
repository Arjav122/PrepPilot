import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { forgetProgress } from "@/features/dashboard/queries";
import { api, unwrap, type Schemas } from "@/lib/api";

const query = { limit: 50 };

export const resumesQuery = queryOptions({
  queryKey: ["resumes"],
  queryFn: () => unwrap(api.GET("/api/v1/resumes", { params: { query } })),
});

export const jobsQuery = queryOptions({
  queryKey: ["jobs"],
  queryFn: () => unwrap(api.GET("/api/v1/jobs", { params: { query } })),
});

export const presetsQuery = queryOptions({
  queryKey: ["presets"],
  queryFn: () => unwrap(api.GET("/api/v1/interviews/presets")),
  staleTime: Infinity,
});

/** The server calculates each pair once and returns the stored result afterwards. */
export function matchQuery(resume_id: string, jd_id: string) {
  return queryOptions({
    queryKey: ["match", resume_id, jd_id],
    queryFn: () => unwrap(api.POST("/api/v1/matches", { body: { resume_id, jd_id } })),
    staleTime: Infinity,
    retry: false, // it costs an AI call
  });
}

/** Bullets are stored with the match. `again` asks for new ones. */
export function useImproveBullets(resume_id: string, jd_id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ match_id, again }: { match_id: string; again: boolean }) =>
      unwrap(
        api.POST("/api/v1/matches/{match_id}/improve-bullets", {
          params: { path: { match_id }, query: { again } },
        }),
      ),
    onSuccess: (match) => queryClient.setQueryData(matchQuery(resume_id, jd_id).queryKey, match),
  });
}

export function useUploadResume() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return unwrap(
        api.POST("/api/v1/resumes", {
          body: { file: "" }, // only for the type, the next line sends the form
          bodySerializer: () => form,
        }),
      );
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: resumesQuery.queryKey }),
  });
}

export function useCreateJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["JobCreate"]) => unwrap(api.POST("/api/v1/jobs", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: jobsQuery.queryKey }),
  });
}

export function useCreateInterview() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (body: Schemas["InterviewCreate"]) =>
      unwrap(api.POST("/api/v1/interviews", { body })),
    onSuccess: async (interview) => {
      await forgetProgress(queryClient);
      await navigate(`/app/interview/${interview.id}`);
    },
  });
}
