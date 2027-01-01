import { elapsed, fmt, fmtInterval, fmtTime } from "./format";

describe("format", () => {
  it("shows a mean with its interval", () => {
    expect(fmtInterval({ mean: 0.5, low: 0.25, high: 0.75, n: 10 })).toBe("0.500 [0.250, 0.750]");
    expect(fmtInterval(undefined)).toBe("–");
  });
  it("marks missing numbers instead of showing zero", () => {
    expect(fmt(null)).toBe("–");
    expect(fmt(Number.NaN)).toBe("–");
    expect(fmt(0)).toBe("0.000");
  });
  it("formats elapsed time", () => {
    expect(elapsed("2026-12-09T10:00:00Z", "2026-12-09T10:01:05Z")).toBe("1m 05s");
    expect(elapsed("2026-12-09T10:00:00Z", null, new Date("2026-12-09T10:00:09Z"))).toBe("9s");
  });
  it("shows a time in the zone it was recorded in", () => {
    expect(fmtTime("2026-12-11T19:41:18+00:00")).toBe("2026-12-11 19:41 UTC");
    expect(fmtTime("2026-12-11T19:41:18Z")).toBe("2026-12-11 19:41 UTC");
    expect(fmtTime("2026-12-11T22:41:18+03:00")).toBe("2026-12-11 22:41 UTC+03:00");
  });
  it("adds no zone when none was recorded, and keeps an unknown format as written", () => {
    expect(fmtTime("2026-12-11T19:41:18")).toBe("2026-12-11 19:41");
    expect(fmtTime("yesterday")).toBe("yesterday");
    expect(fmtTime(null)).toBe("–");
  });
});
