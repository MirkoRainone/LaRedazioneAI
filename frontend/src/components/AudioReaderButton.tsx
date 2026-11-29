"use client";

import { useEffect, useState } from "react";
import { Pause, Square, Volume2 } from "lucide-react";

interface AudioReaderButtonProps {
  text: string;
  label?: string;
}

function cleanTextForSpeech(raw: string): string {
  return raw
    .replace(/#{1,6}\s*/g, ". ")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

export function AudioReaderButton({
  text,
  label = "Ascolta",
}: AudioReaderButtonProps) {
  const [supported, setSupported] = useState(false);
  const [status, setStatus] = useState<"idle" | "playing" | "paused">("idle");

  useEffect(() => {
    setSupported(typeof window !== "undefined" && "speechSynthesis" in window);
    return () => {
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  if (!supported || !text.trim()) {
    return null;
  }

  function handlePlayPause() {
    const synth = window.speechSynthesis;
    if (status === "playing") {
      synth.pause();
      setStatus("paused");
      return;
    }
    if (status === "paused") {
      synth.resume();
      setStatus("playing");
      return;
    }

    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(cleanTextForSpeech(text));
    utterance.lang = "it-IT";
    utterance.rate = 1.02;
    utterance.onend = () => setStatus("idle");
    utterance.onerror = () => setStatus("idle");
    setStatus("playing");
    synth.speak(utterance);
  }

  function handleStop() {
    window.speechSynthesis.cancel();
    setStatus("idle");
  }

  return (
    <div className="inline-flex items-center gap-1.5">
      <button
        type="button"
        onClick={handlePlayPause}
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
          status === "playing"
            ? "border-accent bg-accent text-white"
            : "border-stone-300 bg-white text-ink hover:border-ink"
        }`}
      >
        {status === "playing" ? (
          <>
            <Pause className="h-3.5 w-3.5" />
            <span>In lettura (Pausa)</span>
          </>
        ) : (
          <>
            <Volume2 className="h-3.5 w-3.5 text-accent" />
            <span>{status === "paused" ? "Riprendi audio" : label}</span>
          </>
        )}
      </button>

      {status !== "idle" && (
        <button
          type="button"
          onClick={handleStop}
          className="inline-flex items-center gap-1 rounded-full border border-stone-300 bg-white px-2.5 py-1 text-xs font-medium text-stone-700 hover:border-ink"
          title="Ferma lettura vocale"
        >
          <Square className="h-3 w-3" />
          <span>Stop</span>
        </button>
      )}
    </div>
  );
}
