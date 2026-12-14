import {
  ArrowLeftRight,
  ChartNoAxesCombined,
  ChevronRight,
  Coins,
  TrendingDown,
  Wallet,
} from "lucide-react";
import { fmt, pct, rupees, source, strategy, type Report } from "./model";

export function Stats({ run: r }: { run: Report }) {
  const m = r.metrics;
  const stats = [
    {
      title: "Portfolio equity",
      icon: Wallet,
      value: rupees(r.curve.at(-1)!.equity),
      note: "Started at " + rupees(r.initial),
      tone: "blue",
    },
    {
      title: "Net P&L",
      icon: Coins,
      value: rupees(m.net_paise, true),
      note:
        (Number(m.return_pct) > 0 ? "+" : "") + pct(m.return_pct) + " return",
      tone: "green",
    },
    {
      title: "Max drawdown",
      icon: TrendingDown,
      value: pct(m.drawdown_pct),
      note: "Peak to trough",
      tone: "red",
    },
    {
      title: "Total trades",
      icon: ArrowLeftRight,
      value: m.trades,
      note:
        r.fills.length +
        (r.fills.length === 1 ? " fill · " : " fills · ") +
        m.pending_orders +
        (m.pending_orders === 1 ? " open order" : " open orders"),
      tone: "violet",
    },
  ];
  return (
    <div className="stats">
      {stats.map(({ title, icon: Icon, value, note, tone }, i) => (
        <section className="card stat" key={title}>
          <div>
            <span className={"tile " + tone}>
              <Icon />
            </span>
            {title}
          </div>
          <strong
            className={
              i === 1 ? (BigInt(m.net_paise) < 0 ? "negative" : "positive") : ""
            }
          >
            {value}
          </strong>
          <span>{note}</span>
        </section>
      ))}
    </div>
  );
}
export function Details({
  run: r,
  onMore,
}: {
  run: Report;
  onMore: () => void;
}) {
  return (
    <section className="card details">
      <h2>
        <ChartNoAxesCombined /> Run summary
      </h2>
      <dl>
        <dt>Strategy</dt>
        <dd>{strategy(r)}</dd>
        {r.parameters.fast && (
          <>
            <dt>Fast / slow</dt>
            <dd>
              {r.parameters.fast} / {r.parameters.slow} days
            </dd>
          </>
        )}
        <dt>Target size</dt>
        <dd>{r.parameters.shares} shares</dd>
        <dt>Market data</dt>
        <dd>{source(r)}</dd>
        <dt>Trading sessions</dt>
        <dd>{r.curve.length}</dd>
        <dt>Cost multiplier</dt>
        <dd>{r.cost}×</dd>
        <dt>Total fees</dt>
        <dd>{rupees(r.metrics.fees_paise)}</dd>
      </dl>
      <button className="more" onClick={onMore}>
        View all metrics <ChevronRight />
      </button>
    </section>
  );
}
export function Metrics({ a, b }: { a: Report; b?: Report }) {
  const fields: [string, (r: Report) => string][] = [
    ["Starting capital", (r) => rupees(r.initial)],
    ["Net P&L", (r) => rupees(r.metrics.net_paise, true)],
    ["Total return", (r) => pct(r.metrics.return_pct)],
    ["Annualised return", (r) => pct(r.metrics.annualized_pct)],
    ["Annual volatility", (r) => pct(r.metrics.volatility_pct)],
    ["Sharpe ratio", (r) => fmt(r.metrics.sharpe)],
    ["Max drawdown", (r) => pct(r.metrics.drawdown_pct)],
    ["Turnover", (r) => pct(r.metrics.turnover_pct)],
    ["Trades", (r) => String(r.metrics.trades)],
    ["Fees", (r) => rupees(r.metrics.fees_paise)],
    ["Closing cash", (r) => rupees(r.cash)],
    ["Risk rejections", (r) => String(r.rejections.length)],
  ];
  return (
    <div className="metrics">
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>
                {b ? "A · " : ""}
                {strategy(a)}
              </th>
              {b && <th>B · {strategy(b)}</th>}
            </tr>
          </thead>
          <tbody>
            {fields.map(([k, value]) => (
              <tr key={k}>
                <td>{k}</td>
                <td>{value(a)}</td>
                {b && <td>{value(b)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        {a.metrics.annual_sessions} sessions/year · {a.metrics.risk_free_annual}
        % annual risk-free rate.{" "}
        {a.metrics.short_sample
          ? "Short sample. Annualised figures can be misleading. "
          : ""}
        A dash indicates insufficient observations or zero variance.
      </p>
      <p className="note">
        Run A · {a.id.slice(0, 12)} {b ? " / Run B · " + b.id.slice(0, 12) : ""}{" "}
        · {a.fee_model}
      </p>
    </div>
  );
}
