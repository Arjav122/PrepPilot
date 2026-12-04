import { useCallback, useEffect, useRef, useState } from "react";
import { MAX_SECONDS, toWav } from "@/lib/audio";

interface RecorderState {
  status: "idle" | "starting" | "recording" | "converting";
  seconds: number;
  level: number; // loudness from 0 to 1, so the user sees that the microphone works
  error: Error | null;
}

const IDLE: RecorderState = { status: "idle", seconds: 0, level: 0, error: null };

/** One use of the microphone. */
interface Take {
  stop: () => void;
  cancelled: boolean;
}

/** Records from the microphone and passes on a WAV file. Stops by itself after two minutes. */
export function useRecorder(onRecording: (wav: Blob) => void) {
  const [state, setState] = useState<RecorderState>(IDLE);
  const running = useRef<Take | null>(null);

  const start = useCallback(async () => {
    const take: Take = { stop: () => undefined, cancelled: false };
    running.current = take;
    setState({ ...IDLE, status: "starting" });
    try {
      const recording = await record(take, (seconds, level) =>
        setState({ ...IDLE, status: "recording", seconds, level }),
      );
      if (take.cancelled) return;
      setState({ ...IDLE, status: "converting" });
      const wav = await toWav(recording);
      setState(IDLE);
      onRecording(wav);
    } catch (error) {
      if (!take.cancelled) setState({ ...IDLE, error: explain(error) });
    }
  }, [onRecording]);

  const stop = useCallback(() => running.current?.stop(), []);

  useEffect(
    () => () => {
      if (!running.current) return;
      running.current.cancelled = true; // the question was left
      running.current.stop();
    },
    [],
  );
  return { ...state, start, stop };
}

/** Resolves when `take.stop` is called or the time is up. */
async function record(take: Take, onTick: (seconds: number, level: number) => void): Promise<Blob> {
  const audio = { echoCancellation: true, noiseSuppression: true };
  const stream = await navigator.mediaDevices.getUserMedia({ audio });
  const context = new AudioContext();
  let ticker: ReturnType<typeof setInterval> | undefined;
  try {
    if (take.cancelled) throw new Error("left while the browser asked for permission");
    const recorder = new MediaRecorder(stream);
    const pieces: Blob[] = [];
    const stopped = new Promise((resolve) => (recorder.onstop = resolve));
    recorder.ondataavailable = (event) => pieces.push(event.data);
    take.stop = () => {
      if (recorder.state === "recording") recorder.stop();
    };

    const analyser = context.createAnalyser();
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const started = Date.now();
    recorder.start();
    onTick(0, 0);
    ticker = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const power = samples.reduce((sum, value) => sum + value * value, 0) / samples.length;
      const seconds = Math.floor((Date.now() - started) / 1000);
      onTick(seconds, Math.min(1, Math.sqrt(power) * 6));
      if (seconds >= MAX_SECONDS) take.stop();
    }, 100);
    await stopped;
    return new Blob(pieces, { type: recorder.mimeType });
  } finally {
    clearInterval(ticker);
    stream.getTracks().forEach((track) => track.stop()); // the browser's red dot goes away
    void context.close();
  }
}

function explain(error: unknown): Error {
  const { name } = error as { name?: string };
  if (name === "NotAllowedError") {
    return new Error("The browser may not use your microphone. Allow it, or type your answer.");
  }
  if (name === "NotFoundError") {
    return new Error("We found no microphone. Connect one, or type your answer.");
  }
  return new Error("Recording does not work in this browser. Please type your answer.");
}
