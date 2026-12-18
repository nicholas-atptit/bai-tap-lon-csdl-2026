import { createContext, useContext } from "react";
import type { Dataset } from "./types";

export interface DatasetContext {
  datasets: Dataset[];
  dataset: Dataset;
  setDatasetId: (id: number) => void;
  reload: () => void; // re-read the dataset list after an import changed the counts
}
export const Ctx = createContext<DatasetContext | null>(null);
export function useDataset(): DatasetContext {
  const v = useContext(Ctx);
  if (!v) throw new Error("useDataset outside provider");
  return v;
}
