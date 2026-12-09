/** Light and dark mode: follows the OS until the user picks one, then remembers it. */

export type Theme = "light" | "dark";
export const THEME_KEY = "arag-theme";

/** The theme stored by the toggle, or null when the OS setting applies. */
export function storedTheme(storage: Pick<Storage, "getItem"> | undefined): Theme | null {
  try {
    const value = storage?.getItem(THEME_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null; // storage can be blocked (private windows)
  }
}

/** The theme in effect: the stored choice, else the OS preference. */
export function effectiveTheme(stored: Theme | null, prefersDark: boolean): Theme {
  return stored ?? (prefersDark ? "dark" : "light");
}

/**
 * Runs before the first paint (inlined in <head>), so a dark-mode user never sees a
 * flash of the light theme.
 */
export const THEME_BOOT_SCRIPT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;
