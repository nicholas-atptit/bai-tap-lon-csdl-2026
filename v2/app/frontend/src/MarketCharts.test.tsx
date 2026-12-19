import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MarketChart } from "./MarketCharts";

describe("MarketChart", () => {
  const dates = ["2025-01-02", "2025-01-03", "2025-01-06"];
  it("has a text alternative and shows the selected observation; a null is reported, never drawn as 0", () => {
    render(<MarketChart title="Price" dates={dates} series={[{ name: "Close", color: "#000", values: [10, null, 12] }]} />);
    expect(screen.getByRole("img")).toHaveAccessibleName(/3 observations from 2025-01-02 to 2025-01-06/);
    const slider = screen.getByLabelText("Price: choose an observation");
    fireEvent.change(slider, { target: { value: "1" } });
    expect(screen.getByTestId("tooltip-Price")).toHaveTextContent("2025-01-03");
    expect(screen.getByTestId("tooltip-Price")).toHaveTextContent("not available");
    fireEvent.change(slider, { target: { value: "2" } });
    expect(screen.getByTestId("tooltip-Price")).toHaveTextContent("Close: 12.00");
  });
  it("breaks the line at a gap (two sub-paths) instead of bridging it", () => {
    const { container } = render(<MarketChart title="Price" dates={dates} series={[{ name: "s", color: "#000", values: [10, null, 12] }]} />);
    const d = container.querySelector("path")!.getAttribute("d")!;
    expect(d.match(/M/g)).toHaveLength(2);
    expect(d).not.toContain("L");
  });
  it("renders a message instead of a chart for empty or all-null input", () => {
    const { rerender } = render(<MarketChart title="Price" dates={[]} series={[]} />);
    expect(screen.getByText(/No observations in this range/)).toBeInTheDocument();
    rerender(<MarketChart title="MA50" dates={dates} series={[{ name: "MA50", color: "#000", values: [null, null, null] }]} />);
    expect(screen.getByText(/Not enough observations/)).toBeInTheDocument();
  });
  it("draws one bar per non-null volume", () => {
    const { container } = render(<MarketChart title="Volume" dates={dates} bars series={[{ name: "Volume", color: "#000", values: [100, null, 300] }]} />);
    expect(container.querySelectorAll("rect[fill='#000']")).toHaveLength(2);
  });
});
