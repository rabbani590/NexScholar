"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

type Heard = { resultIndex: number; results: { isFinal: boolean; 0: { transcript: string } }[] };
/** The part of the browser's SpeechRecognition that is used here. TypeScript does not describe it yet. */
type Recognition = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: (e: Heard) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type Speech = Record<"SpeechRecognition" | "webkitSpeechRecognition", new () => Recognition>;
const none = () => () => {};
/** Dictation by the browser itself. `supported` is false where the browser has none. NexScholar gets the words and never the sound. */
export function useDictation(onText: (t: string) => void) {
  const supported = useSyncExternalStore(
    none,
    () => "SpeechRecognition" in window || "webkitSpeechRecognition" in window,
    () => false,
  );
  const [on, setOn] = useState(false),
    [error, setError] = useState(""),
    rec = useRef<Recognition | null>(null),
    say = useRef(onText);
  useEffect(() => {
    say.current = onText;
  }, [onText]);
  useEffect(() => () => rec.current?.abort(), []);
  const start = () => {
    const w = window as unknown as Speech,
      r = new (w.SpeechRecognition ?? w.webkitSpeechRecognition)();
    r.continuous = true;
    r.interimResults = false;
    r.lang = navigator.language;
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++)
        if (e.results[i].isFinal) say.current(e.results[i][0].transcript.trim());
    };
    r.onerror = (e) =>
      setError(
        e.error === "not-allowed"
          ? "Allow the microphone for this site in your browser."
          : e.error === "no-speech"
            ? "Nothing was heard."
            : "Your browser could not turn the speech into text. Type your answer instead.",
      );
    r.onend = () => setOn(false);
    rec.current = r;
    setError("");
    try {
      r.start();
      setOn(true);
    } catch {
      setError("The microphone could not be started.");
    }
  };
  return { supported, on, error, start, stop: () => rec.current?.stop() };
}
