import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { ANSWERED, delivery, fakeApi, interview, renderApp, turn } from "@/test-utils";

const PATH = "/app/interview/i1";
const open = () => interview({ current_turn_id: "t1", turns: [turn()] });

/** jsdom has no sound. These stand in for the parts of the browser that record and speak. */
function fakeSound({ permission = true } = {}) {
  const track = { stop: vi.fn() };
  const microphone = vi.fn(() =>
    permission
      ? Promise.resolve({ getTracks: () => [track] })
      : Promise.reject(new DOMException("no", "NotAllowedError")),
  );
  vi.stubGlobal("navigator", Object.assign(navigator, { mediaDevices: {} }));
  Object.assign(navigator.mediaDevices, { getUserMedia: microphone });
  vi.stubGlobal(
    "MediaRecorder",
    class {
      state = "inactive";
      mimeType = "audio/webm";
      ondataavailable: (event: { data: Blob }) => void = () => undefined;
      onstop: () => void = () => undefined;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable({ data: new Blob(["sound"]) });
        this.onstop();
      }
    },
  );
  vi.stubGlobal(
    "AudioContext",
    class {
      createAnalyser = () => ({ fftSize: 32, getFloatTimeDomainData: () => undefined });
      createMediaStreamSource = () => ({ connect: () => undefined });
      close = () => Promise.resolve();
    },
  );
  vi.stubGlobal(
    "OfflineAudioContext",
    class {
      decodeAudioData = () => Promise.resolve({ getChannelData: () => new Float32Array(16_000) });
    },
  );
  Object.assign(Blob.prototype, { arrayBuffer: () => Promise.resolve(new ArrayBuffer(0)) });
  const spoken: string[] = [];
  const cancel = vi.fn();
  vi.stubGlobal(
    "SpeechSynthesisUtterance",
    class {
      constructor(readonly text: string) {}
    },
  );
  vi.stubGlobal("speechSynthesis", {
    cancel,
    getVoices: () => [],
    speak: (utterance: { text: string }) => spoken.push(utterance.text),
  });
  return { track, spoken, cancel };
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

test("listen to the question, record an answer, check the text and send it", async () => {
  const user = userEvent.setup();
  localStorage.setItem("preppilot.mode", "voice");
  const { track, spoken } = fakeSound();
  const texts = ["It is sordid.", "Writes get slower."];
  const calls = fakeApi({
    "GET /interviews/i1": () =>
      interview({ current_turn_id: "t1", turns: [turn({ question: "What? Why Node.js?" })] }),
    "POST /interviews/i1/answer-audio": () => ({ text: texts.shift(), delivery: delivery() }),
    "POST /interviews/i1/answer": () => ({ turn: { ...turn(), ...ANSWERED }, finished: false }),
  });
  renderApp(PATH);

  await user.click(await screen.findByRole("button", { name: "Record your answer" }));
  expect(spoken).toEqual(["What?", "Why Node.js?"]); // sentence by sentence
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await user.click(await screen.findByRole("button", { name: "Stop recording" }));

  const input = await screen.findByRole("textbox", { name: "Your answer" });
  expect(input).toHaveValue("It is sordid.");
  expect(track.stop).toHaveBeenCalled(); // the microphone is off again
  await user.clear(input); // the field must not disappear with the text
  await user.type(input, "It is sorted.");

  await user.click(screen.getByRole("button", { name: "Record more" }));
  await user.click(await screen.findByRole("button", { name: "Stop recording" }));
  await waitFor(() => expect(input).toHaveValue("It is sorted. Writes get slower."));
  await user.click(screen.getByRole("button", { name: "Send answer" }));
  expect(await screen.findByText("6.4 of 10 points")).toBeInTheDocument();
  expect(calls.at(-1)?.body).toEqual({
    turn_id: "t1",
    text: "It is sorted. Writes get slower.",
    mode: "voice",
  });
});

test("without permission for the microphone, typing is offered", async () => {
  const user = userEvent.setup();
  fakeSound({ permission: false });
  fakeApi({ "GET /interviews/i1": open });
  renderApp(PATH);
  await user.click(await screen.findByRole("radio", { name: "Voice" }));
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Record your answer" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("may not use your microphone");
  expect(screen.getByRole("textbox", { name: "Your answer" })).toHaveFocus();
  expect(localStorage.getItem("preppilot.mode")).toBe("voice"); // kept for the next interview
});

test("a question can be read aloud in text mode, and is not by itself", async () => {
  const user = userEvent.setup();
  const { spoken } = fakeSound();
  fakeApi({ "GET /interviews/i1": open });
  renderApp(PATH);
  const button = await screen.findByRole("button", { name: "Read the question" });
  expect(spoken).toEqual([]);
  await user.click(button);
  expect(spoken).toEqual(["What is an index?"]);
});

test("each recording adds to the speaking numbers of the answer", async () => {
  const user = userEvent.setup();
  localStorage.setItem("preppilot.mode", "voice");
  fakeSound();
  const append = vi.spyOn(FormData.prototype, "append");
  const results = [
    { text: "Um, it is sorted.", delivery: delivery({ duration_s: 4, words_per_minute: null }) },
    { text: "Basically, writes get slower.", delivery: delivery({ duration_s: 9 }) },
  ];
  const calls = fakeApi({
    "GET /interviews/i1": open,
    "POST /interviews/i1/answer-audio": () => results.shift(),
    "POST /interviews/i1/answer": () => ({ turn: { ...turn(), ...ANSWERED }, finished: false }),
  });
  renderApp(PATH);

  await user.click(await screen.findByRole("button", { name: "Record your answer" }));
  await user.click(await screen.findByRole("button", { name: "Stop recording" }));
  const numbers = await screen.findByRole("heading", { name: "How you spoke so far" });
  expect(screen.getByText("Not measured")).toBeInTheDocument(); // too short for a pace
  expect(screen.getByText("0:04")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Record more" }));
  await user.click(await screen.findByRole("button", { name: "Stop recording" }));
  expect(await screen.findByText("180 words/min")).toBeInTheDocument();
  expect(screen.getByText("Fast")).toBeInTheDocument();
  expect(screen.getByText("“um” × 2")).toBeInTheDocument();
  expect(numbers).toBeInTheDocument();
  const more = append.mock.calls.filter(([name]) => name === "more").map(([, value]) => value);
  expect(more).toEqual(["false", "true"]); // the second one continues the first

  await user.click(screen.getByRole("button", { name: "Send answer" }));
  expect(await screen.findByText("6.4 of 10 points")).toBeInTheDocument();
  expect(calls.at(-1)?.body).toMatchObject({ mode: "voice" });
  append.mockRestore();
});
