"use client";

import { useEffect, useState } from "react";
import { effectiveTheme, storedTheme, THEME_KEY, type Theme } from "@/lib/theme";

function currentTheme(): Theme {
  const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
  return effectiveTheme(storedTheme(window.localStorage), prefersDark);
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    // Read the theme after mount: the server cannot know the stored choice.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTheme(currentTheme());
  }, []);

  function toggle() {
    const next: Theme = (theme ?? currentTheme()) === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch {
      // storage blocked: the choice lasts for this page only
    }
    setTheme(next);
  }

  const label = theme === "dark" ? "Light mode" : "Dark mode";
  return (
    <button type="button" onClick={toggle} aria-label={`Switch to ${label.toLowerCase()}`}>
      {theme === null ? "Theme" : label}
    </button>
  );
}
