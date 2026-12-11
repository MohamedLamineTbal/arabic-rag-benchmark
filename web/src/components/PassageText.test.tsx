import { render, screen } from "@testing-library/react";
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
});
