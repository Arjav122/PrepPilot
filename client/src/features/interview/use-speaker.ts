import { useCallback, useEffect, useState } from "react";

const synthesis = () => (typeof speechSynthesis === "undefined" ? null : speechSynthesis);

/** Reads text aloud with the browser's voice. The text is always on the screen as well. */
export function useSpeaker() {
  const [speaking, setSpeaking] = useState(false);

  const stop = useCallback(() => {
    synthesis()?.cancel();
    setSpeaking(false);
  }, []);

  const speak = useCallback((text: string) => {
    const synth = synthesis();
    if (synth === null) return;
    synth.cancel();
    const lang = synth.getVoices().some((voice) => voice.lang === "en-IN") ? "en-IN" : "en-US";
    // Chrome stops in the middle of long texts, so every sentence is spoken on its own.
    const sentences = text.split(/(?<=[.!?])\s+/).map((sentence) => {
      const utterance = new SpeechSynthesisUtterance(sentence);
      utterance.lang = lang;
      return utterance;
    });
    sentences.forEach((utterance, index) => {
      utterance.onstart = () => setSpeaking(true);
      // Also when the browser refuses, because nobody has clicked on the page since it was loaded.
      utterance.onerror = () => setSpeaking(false);
      if (index === sentences.length - 1) utterance.onend = () => setSpeaking(false);
      synth.speak(utterance);
    });
  }, []);

  useEffect(() => stop, [stop]);
  return { available: synthesis() !== null, speaking, speak, stop };
}
