/** A page's choices kept in its address, so a reload or a shared link keeps them. */

import { useSearchParams } from "next/navigation";

/**
 * Puts choices in the page's address; "" takes one out. It replaces the address, so Back
 * leaves the page instead of undoing each choice.
 */
export function writeAddress<Name extends string>(choices: Partial<Record<Name, string>>) {
  const params = new URLSearchParams(window.location.search);
  for (const [name, value] of Object.entries<string | undefined>(choices)) {
    if (value) params.set(name, value);
    else params.delete(name);
  }
  window.history.replaceState(null, "", `?${params}`);
}

/** The choices in the address; "" where there is none. */
export function useAddress<Name extends string>(): (name: Name) => string {
  const params = useSearchParams();
  return (name) => params.get(name) ?? "";
}
