"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

const THEME_KEY = "newsroom_theme";

export function ThemeToggle() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const saved = window.localStorage.getItem(THEME_KEY);
    if (saved === "dark") {
      document.documentElement.classList.add("dark");
      setDark(true);
    }
  }, []);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    if (next) {
      document.documentElement.classList.add("dark");
      window.localStorage.setItem(THEME_KEY, "dark");
    } else {
      document.documentElement.classList.remove("dark");
      window.localStorage.setItem(THEME_KEY, "light");
    }
  }

  return (
    <button
      type="button"
      onClick={toggleTheme}
      className="inline-flex items-center gap-1 rounded-full border border-stone-300 bg-white px-2.5 py-0.5 text-[11px] font-medium text-stone-700 transition-colors hover:border-ink"
      title={dark ? "Passa alla modalità giorno" : "Passa alla modalità serale"}
    >
      {dark ? (
        <>
          <Sun className="h-3 w-3 text-amber-500" />
          <span>Giorno</span>
        </>
      ) : (
        <>
          <Moon className="h-3 w-3" />
          <span>Notte</span>
        </>
      )}
    </button>
  );
}
