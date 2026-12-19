import { createContext, useContext } from "react";
import type { Reference } from "./types";

export type AppContext = Reference & { reload: () => void };
export const Ctx = createContext<AppContext | null>(null);
export function useReference(): AppContext {
  const value = useContext(Ctx);
  if (!value) throw new Error("useReference outside provider");
  return value;
}
export function paramOptions(ref: Reference) {
  return { datasets: ref.datasets, tickers: ref.tickers.map((t) => t.Ticker), indexes: ref.indexes.map((i) => i.IndexCode) };
}
