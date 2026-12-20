import { fireEvent, render, screen } from "@testing-library/react";
import { PassageText } from "./PassageText";

describe("PassageText", () => {
  it("shows the repaired text and keeps the extracted text one click away", () => {
    render(<PassageText text="مدة اإلجازة" display="مدة الإجازة" lang="ar" />);
    expect(screen.getByText("مدة الإجازة")).toHaveAttribute("dir", "rtl");
    expect(
      screen.getByText(
        "Arabic letters repaired for display · show the extracted text",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("مدة اإلجازة")).toBeInTheDocument();
  });

  it("shows the text once when nothing was repaired", () => {
    render(
      <PassageText text="Annual leave" display="Annual leave" lang="en" />,
    );
    expect(screen.getAllByText("Annual leave")).toHaveLength(1);
    expect(screen.queryByText(/repaired for display/)).not.toBeInTheDocument();
  });

  it("falls back to the extracted text when the API sends no display text", () => {
    render(<PassageText text="صافي الربح" lang="ar" />);
    expect(screen.getByText("صافي الربح")).toHaveAttribute("lang", "ar");
  });

  it("starts a long passage as a preview that the person can expand", () => {
    const long = Array.from({ length: 80 }, (_, i) => `word${i}`).join(" ");
    render(<PassageText text={long} lang="en" collapsible />);
    const text = screen.getByText(long);
    expect(text).toHaveClass("clamped");
    const toggle = screen.getByRole("button", { name: "Show full passage (80 words)" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(text).not.toHaveClass("clamped");
    expect(screen.getByRole("button", { name: "Show less" })).toHaveAttribute("aria-expanded", "true");
  });

  it("shows a short passage whole, without a button", () => {
    render(<PassageText text="Annual leave" lang="en" collapsible />);
    expect(screen.getByText("Annual leave")).not.toHaveClass("clamped");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("marks the given terms", () => {
    render(<PassageText text="Working hours per day" lang="en" terms={["hours"]} />);
    expect(screen.getByText("hours").tagName).toBe("MARK");
  });

  it("starts a collapsed preview at the first match and shows the whole text when expanded", () => {
    const words = Array.from({ length: 70 }, (_, i) => `w${i}`).join(" ");
    const { container } = render(<PassageText text={`${words} annual leave`} lang="en" terms={["leave"]} collapsible />);
    const text = () => container.querySelector("p.hit-text")?.textContent;
    expect(text()).toBe("… w63 w64 w65 w66 w67 w68 w69 annual leave");
    fireEvent.click(screen.getByRole("button", { name: /Show full passage/ }));
    expect(text()).toBe(`${words} annual leave`);
  });
});
