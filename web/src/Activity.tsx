import { useState } from "react";
import { ChevronLeft, ChevronRight, Inbox } from "lucide-react";
import { date, rupees, type Report } from "./model";

const heads = {
  orders: [
    "Session",
    "Order ID",
    "Instrument",
    "Side",
    "Filled / Qty",
    "Limit",
    "Status",
    "Reason",
  ],
  timeline: [
    "Session",
    "Event",
    "Order ID",
    "Instrument",
    "Side",
    "Filled / Qty",
    "State",
    "Reason",
  ],
  fills: [
    "Session",
    "Fill ID",
    "Order ID",
    "Instrument",
    "Side",
    "Shares",
    "Price",
    "Fees",
  ],
  positions: [
    "Instrument",
    "Symbol",
    "Held",
    "Settled",
    "Last close",
    "Market value",
  ],
  rejections: ["Session", "Order ID", "Instrument", "Side", "Shares", "Reason"],
};
export type Tab = keyof typeof heads;
const labels: Record<Tab, string> = {
  orders: "Orders",
  timeline: "Timeline",
  fills: "Fills",
  positions: "Positions",
  rejections: "Risk rejections",
};
const side = (s: string) => <span className={"side " + s}>{s}</span>;
const status = (s: string) => (
  <span className={"pill " + s}>
    {s === "ACK" ? "Open" : s.slice(0, 1) + s.slice(1).toLowerCase()}
  </span>
);
const reason = (s: string) => s.replaceAll("_", " ") || "—";
export function Activity({
  run,
  initial = "orders",
  only = false,
}: {
  run: Report;
  initial?: Tab;
  only?: boolean;
}) {
  const [tab, select] = useState<Tab>(initial),
    [page, setPage] = useState(0);
  const size = 8,
    count = run[tab].length;
  const start = Math.min(page, Math.max(0, Math.ceil(count / size) - 1)) * size;
  const rows = () => {
    if (tab === "fills")
      return run.fills
        .slice(start, start + size)
        .map((f) => [
          date(f.day),
          f.fill_id,
          f.order_id,
          f.instrument_id,
          side(f.side),
          f.qty,
          rupees(f.price),
          rupees(f.fee),
        ]);
    if (tab === "positions")
      return run.positions
        .slice(start, start + size)
        .map((p) => [
          p.instrument_id,
          p.symbol,
          p.qty,
          p.settled,
          rupees(p.close),
          rupees(p.value),
        ]);
    return run[tab]
      .slice(start, start + size)
      .map((o) =>
        tab === "rejections"
          ? [
              date(o.day),
              o.order_id,
              o.instrument_id,
              side(o.side),
              o.qty,
              reason(o.reason),
            ]
          : [
              date(o.day),
              ...(tab === "timeline" ? ["#" + o.seq] : []),
              o.order_id,
              o.instrument_id,
              side(o.side),
              o.filled + " / " + o.qty,
              ...(tab === "orders" ? [rupees(o.limit)] : []),
              status(o.state),
              reason(o.reason),
            ],
      );
  };
  return (
    <section className="card activity">
      <div className="tabs">
        {(only ? [tab] : (Object.keys(labels) as Tab[])).map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => {
              select(t);
              setPage(0);
            }}
          >
            {labels[t]} <small>{run[t].length}</small>
          </button>
        ))}
      </div>
      {!count ? (
        <div className="empty">
          <Inbox />
          No {labels[tab].toLowerCase()} for this simulation.
        </div>
      ) : (
        <>
          <div className="scroll">
            <table aria-label={labels[tab]}>
              <thead>
                <tr>
                  {heads[tab].map((x) => (
                    <th key={x}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows().map((cells, i) => (
                  <tr key={i}>
                    {cells.map((value, j) => (
                      <td key={j}>{value}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <footer>
            <span>
              {start + 1}–{Math.min(start + size, count)} of {count}
            </span>
            <button
              aria-label="Previous page"
              disabled={!start}
              onClick={() => setPage(start / size - 1)}
            >
              <ChevronLeft />
            </button>
            <button
              aria-label="Next page"
              disabled={start + size >= count}
              onClick={() => setPage(start / size + 1)}
            >
              <ChevronRight />
            </button>
          </footer>
        </>
      )}
    </section>
  );
}
