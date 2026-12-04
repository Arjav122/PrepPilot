import { LoaderCircle, Mic, Square } from "lucide-react";
import { MAX_SECONDS } from "@/lib/audio";
import { cn, formatSeconds } from "@/lib/format";
import type { useRecorder } from "./use-recorder";

interface Props {
  recorder: ReturnType<typeof useRecorder>;
  transcribing: boolean;
  hasText: boolean;
  disabled: boolean;
  onStart: () => void;
}

/** The big button with the loudness, the time left and what happens now. */
export function Microphone({ recorder, transcribing, hasText, disabled, onStart }: Props) {
  const recording = recorder.status === "recording";
  const working =
    recorder.status === "converting" || recorder.status === "starting" || transcribing;
  const left = MAX_SECONDS - recorder.seconds;
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border px-4 py-6 text-center">
      <button
        type="button"
        onClick={recording ? recorder.stop : onStart}
        disabled={disabled || working}
        aria-label={recording ? "Stop recording" : hasText ? "Record more" : "Record your answer"}
        className={cn(
          "grid size-16 place-items-center rounded-full text-white disabled:opacity-55",
          recording ? "bg-weak" : "bg-accent hover:bg-accent-hover",
        )}
        style={
          recording
            ? { boxShadow: `0 0 0 ${4 + recorder.level * 16}px var(--weak-soft)` }
            : undefined
        }
      >
        {working ? (
          <LoaderCircle className="size-6 animate-spin" aria-hidden />
        ) : recording ? (
          <Square className="size-5 fill-current" aria-hidden />
        ) : (
          <Mic className="size-6" aria-hidden />
        )}
      </button>
      <p role="status" className="text-sm text-muted">
        {recorder.status === "starting"
          ? "Waiting for your microphone…"
          : working
            ? "Writing down what you said…"
            : recording
              ? "Listening. Press again when you are done."
              : hasText
                ? "Check the text below. Press to add something."
                : "Press and answer as you would in a real interview."}
      </p>
      {recording && (
        <p
          role="timer"
          aria-label="Recording time left"
          className={cn(
            "text-sm tabular-nums",
            left <= 15 ? "font-medium text-weak" : "text-muted",
          )}
        >
          {formatSeconds(left)}
        </p>
      )}
    </div>
  );
}
