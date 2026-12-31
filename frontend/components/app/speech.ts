/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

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
    rec = useRef<any>(null),
    say = useRef(onText);
  useEffect(() => {
    say.current = onText;
  }, [onText]);
  useEffect(() => () => rec.current?.abort(), []);
  const start = () => {
    const R = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition,
      r = new R();
    r.continuous = true;
    r.interimResults = false;
    r.lang = navigator.language;
    r.onresult = (e: any) => {
      for (let i = e.resultIndex; i < e.results.length; i++)
        if (e.results[i].isFinal) say.current(e.results[i][0].transcript.trim());
    };
    r.onerror = (e: any) =>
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
