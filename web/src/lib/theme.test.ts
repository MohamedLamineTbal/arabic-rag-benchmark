import { effectiveTheme, storedTheme, THEME_KEY } from "./theme";

describe("storedTheme", () => {
  it("returns the stored choice", () => {
    expect(storedTheme({ getItem: (k) => (k === THEME_KEY ? "dark" : null) })).toBe("dark");
  });
  it("ignores unknown values and missing storage", () => {
    expect(storedTheme({ getItem: () => "purple" })).toBeNull();
    expect(storedTheme(undefined)).toBeNull();
  });
  it("survives storage that throws", () => {
    const blocked = {
      getItem: () => {
        throw new Error("blocked");
      },
    };
    expect(storedTheme(blocked)).toBeNull();
  });
});

describe("effectiveTheme", () => {
  it("prefers the stored choice over the OS", () => {
    expect(effectiveTheme("light", true)).toBe("light");
    expect(effectiveTheme(null, true)).toBe("dark");
    expect(effectiveTheme(null, false)).toBe("light");
  });
});
