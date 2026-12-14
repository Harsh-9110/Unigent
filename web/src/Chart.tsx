import { useId, useState } from "react";
import { date, pct, rupees, strategy, type Report } from "./model";

export function Chart({ run, other }: { run: Report; other?: Report }) {
  const [dd, setDD] = useState(false),
    [range, setRange] = useState(0),
    [hover, setHover] = useState<number | null>(null),
    [benchmark, show] = useState(true);
  const id = useId();
  const rows = run.curve.slice(-range);
  const second = other?.curve.slice(-range);
  if (!rows.length)
    return <div className="empty">Advance a session to see the curve.</div>;
  const nums = (points: typeof rows) =>
    points.map((p) => Number(dd ? p.drawdown : p.equity));
  const first = nums(rows),
    next = second && benchmark ? nums(second) : [];
  const all = [...first, ...next],
    low = Math.min(...all),
    high = Math.max(...all);
  const padding = Math.max((high - low) * 0.09, dd ? 0.04 : 200),
    top = dd ? Math.min(high + padding, 0) : high + padding,
    bottom = low - padding;
  const x = (i: number) =>
    rows.length === 1 ? 50 : (i / (rows.length - 1)) * 100;
  const y = (n: number) => ((top - n) / (top - bottom)) * 100;
  const path = (v: number[]) =>
    v.map((a, i) => (i ? "L" : "M") + x(i) + " " + y(a)).join(" ");
  const axis = Array.from(
    { length: 5 },
    (_, i) => top - ((top - bottom) * i) / 4,
  );
  const idx = hover != null ? Math.min(rows.length - 1, hover) : null;
  const tickCount = Math.min(6, rows.length);
  const color = dd ? "#db596a" : "#3864ed";
  return (
    <section className="card graph">
      <div className="charthead">
        <div className="segments">
          {["Equity", "Drawdown"].map((label, i) => (
            <button
              key={label}
              aria-pressed={dd === !!i}
              onClick={() => setDD(!!i)}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="ranges">
          {[20, 40, 0].map((n) => (
            <button
              key={n}
              aria-pressed={range === n}
              onClick={() => setRange(n)}
              title={n ? n + " recent sessions" : "Full run"}
            >
              {n ? n + "D" : "All"}
            </button>
          ))}
        </div>
      </div>
      <div className="legend">
        <span>
          <i style={{ background: color }} />
          {strategy(run)}
        </span>
        {other && (
          <button aria-pressed={benchmark} onClick={() => show(!benchmark)}>
            <i className="dashed" />
            {strategy(other)}
            {run.strategy === other.strategy ? " · B" : ""}
          </button>
        )}
      </div>
      <div
        className="plot"
        role="group"
        tabIndex={0}
        aria-label={
          (dd ? "Drawdown" : "Equity") +
          " by session. Use the arrow keys for values."
        }
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          setHover(
            Math.max(
              0,
              Math.round(((e.clientX - r.left) / r.width) * (rows.length - 1)),
            ),
          );
        }}
        onPointerLeave={() => setHover(null)}
        onBlur={() => setHover(null)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
            e.preventDefault();
            setHover(
              Math.max(
                0,
                Math.min(
                  rows.length - 1,
                  (idx ?? 0) + (e.key === "ArrowLeft" ? -1 : 1),
                ),
              ),
            );
          }
        }}
      >
        {axis.map((value, i) => (
          <div key={i} className="gridline" style={{ top: i * 25 + "%" }}>
            <span>
              {dd
                ? value.toFixed(2) + "%"
                : "₹" + Math.round(value / 100).toLocaleString("en-IN")}
            </span>
          </div>
        ))}
        <svg
          width="100%"
          height="100%"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity=".19" />
              <stop offset="100%" stopColor={color} stopOpacity=".01" />
            </linearGradient>
          </defs>
          <path
            d={first.length > 1 ? path(first) + " L100 100 L0 100 Z" : ""}
            fill={"url(#" + id + ")"}
          />
          {next.length > 0 && (
            <path
              d={path(next)}
              fill="none"
              stroke="#8594ad"
              strokeWidth="1.7"
              strokeDasharray="5 4"
              vectorEffect="non-scaling-stroke"
            />
          )}
          <path
            d={path(first)}
            fill="none"
            stroke={color}
            strokeWidth="2.5"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        <div
          className="endpoint"
          style={{
            left: x(first.length - 1) + "%",
            top: y(first.at(-1)!) + "%",
            background: color,
          }}
        />
        <div className="ticks">
          {Array.from({ length: tickCount }, (_, i) => {
            const index = Math.round(
              (i * (rows.length - 1)) / Math.max(1, tickCount - 1),
            );
            return (
              <span key={i} style={{ left: x(index) + "%" }}>
                {date(rows[index].day, false)}
              </span>
            );
          })}
        </div>
        {idx !== null && (
          <>
            <div className="cross" style={{ left: x(idx) + "%" }} />
            <div
              className="tip"
              style={{
                left: x(idx) > 52 ? "auto" : x(idx) + "%",
                right: x(idx) > 52 ? 100 - x(idx) + "%" : "auto",
              }}
            >
              {date(rows[idx].day)}
              <b>
                {strategy(run)}{" "}
                {dd ? pct(rows[idx].drawdown) : rupees(rows[idx].equity)}
              </b>
              {other && second && benchmark && (
                <b>
                  {strategy(other)}{" "}
                  {dd ? pct(second[idx].drawdown) : rupees(second[idx].equity)}
                </b>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}
