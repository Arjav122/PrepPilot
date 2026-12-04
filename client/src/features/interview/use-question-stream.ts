import { useCallback, useEffect, useRef, useState } from "react";
import { streamQuestion, type QuestionResult } from "@/lib/sse";

interface StreamState {
  status: "idle" | "streaming" | "failed";
  text: string;
  error: Error | null;
}

const IDLE: StreamState = { status: "idle", text: "", error: null };

/** Receives the next question. `start` can be called again after a failure. */
export function useQuestionStream(
  interviewId: string,
  onResult: (result: QuestionResult) => void | Promise<void>,
) {
  const [state, setState] = useState<StreamState>(IDLE);
  const running = useRef<AbortController | null>(null);

  const start = useCallback(async () => {
    running.current?.abort();
    const controller = new AbortController();
    running.current = controller;
    setState({ ...IDLE, status: "streaming" });
    const addPiece = (piece: string) => {
      if (!controller.signal.aborted) setState((old) => ({ ...old, text: old.text + piece }));
    };
    try {
      const result = await streamQuestion(interviewId, addPiece, controller.signal);
      if (controller.signal.aborted) return;
      await onResult(result);
      setState(IDLE);
    } catch (error) {
      if (controller.signal.aborted) return; // the page was left
      setState({ status: "failed", text: "", error: error as Error });
    }
  }, [interviewId, onResult]);

  useEffect(() => () => running.current?.abort(), []);
  return { ...state, start };
}
