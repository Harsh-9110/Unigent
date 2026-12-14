declare global {
  const __DEMO__: boolean;
}
export type Metrics = {
  net_paise: string;
  return_pct: string;
  annualized_pct: string;
  volatility_pct: string | null;
  sharpe: string | null;
  drawdown_pct: string;
  turnover_pct: string;
  trades: number;
  fees_paise: string;
  annual_sessions: number;
  risk_free_annual: string;
  short_sample: boolean;
  pending_orders: number;
};
export type Options = { shares: number; fast?: number; slow?: number };
export type Summary = {
  mode: "SIMULATED";
  id: string;
  strategy: string;
  parameters: Options;
  cost: number;
  seed: number | null;
  source: string;
  dataset: string;
  metrics: Metrics;
};
export type Point = { day: string; equity: string; drawdown: string };
export type Order = {
  seq: number;
  order_id: string;
  day: string;
  instrument_id: string;
  side: string;
  qty: number;
  filled: number;
  limit: string;
  state: string;
  reason: string;
};
export type Fill = {
  order_id: string;
  fill_id: string;
  day: string;
  instrument_id: string;
  side: string;
  qty: number;
  price: string;
  fee: string;
};
export type Position = {
  instrument_id: string;
  symbol: string;
  qty: number;
  settled: number;
  close: string;
  value: string;
};
export type Report = Summary & {
  curve: Point[];
  orders: Order[];
  timeline: Order[];
  fills: Fill[];
  positions: Position[];
  rejections: Order[];
  halts: { day: string; reason: string }[];
  initial: string;
  fee_model: string;
  cash: string;
};
export type Paper = {
  mode: "SIMULATED";
  seq: number;
  cursor: number;
  sessions: number;
  fresh: boolean;
  connected: boolean;
  halt: string;
  available: string;
  equity: string;
  open_orders: number;
  report: Report;
};
export const strategy = (r: Summary) =>
  r.strategy === "MovingAverage" ? "Moving average" : "Buy & hold";
export const name = (r: Summary) =>
  strategy(r) +
  (r.parameters.fast ? " " + r.parameters.fast + "/" + r.parameters.slow : "") +
  " · " +
  r.parameters.shares +
  " sh · " +
  r.cost +
  "×";
export const source = (r: Summary) =>
  r.source === "synthetic" ? "Synthetic · Seed " + r.seed : "Private CSV";
export const date = (iso: string, year = true) =>
  new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: year ? "numeric" : undefined,
    timeZone: "UTC",
  });
export const fmt = (n: string | null | undefined, suffix = "") =>
  n == null ? "—" : Number(n).toFixed(2) + suffix;
export const pct = (n: string | null | undefined) => fmt(n, "%");
export function rupees(value: string, signed = false) {
  const n = BigInt(value),
    abs = n < 0n ? -n : n;
  return (
    (n < 0n ? "−" : signed && n > 0n ? "+" : "") +
    "₹" +
    (abs / 100n).toLocaleString("en-IN") +
    "." +
    String(abs % 100n).padStart(2, "0")
  );
}
