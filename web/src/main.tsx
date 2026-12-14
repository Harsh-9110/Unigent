import { useEffect, useRef, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRightLeft,
  BriefcaseBusiness,
  CalendarDays,
  ChevronRight,
  CircleHelp,
  Columns2,
  FlaskConical,
  History,
  LayoutDashboard,
  LoaderCircle,
  Menu,
  OctagonX,
  Play,
  ShieldCheck,
  TriangleAlert,
  X,
} from "lucide-react";
import {
  date,
  name,
  source,
  type Report,
  type Paper,
  type Summary,
} from "./model";
import { Chart } from "./Chart";
import { Activity } from "./Activity";
import { Details, Metrics, Stats } from "./Performance";
import { Dialog, Form } from "./Dialogs";
import { Replay } from "./Replay";
import "./style.css";

const screens = [
  "Overview",
  "Compare runs",
  "Positions",
  "Order activity",
  "Risk review",
  "Paper replay",
] as const;
type Screen = (typeof screens)[number];
type Modal =
  | "Run backtest"
  | "Performance metrics"
  | "Kill switch"
  | "About this workspace"
  | null;
const icons = [
  LayoutDashboard,
  Columns2,
  BriefcaseBusiness,
  ArrowRightLeft,
  ShieldCheck,
  History,
];

function App() {
  const [screen, setScreen] = useState<Screen>("Overview"),
    [menu, toggle] = useState(false);
  const [modal, open] = useState<Modal>(null),
    [error, fail] = useState(""),
    [busy, working] = useState(false);
  const [runs, list] = useState<Summary[]>([]),
    [a, current] = useState<Report>(),
    [b, compare] = useState<Report>();
  const [paper, update] = useState<Paper>(),
    [online, link] = useState(false);
  const [notice, say] = useState("");
  const demo = useRef<Report[]>([]);
  const accept = (p: Paper) =>
    update((old) => (!old || p.seq >= old.seq ? p : old));
  function visit(s: Screen) {
    setScreen(s);
    toggle(false);
    fail("");
    say("");
    window.scrollTo(0, 0);
  }
  const load = async (id: string) =>
    __DEMO__
      ? demo.current.find((x) => x.id === id)!
      : (await import("./local")).report(id);
  async function task(fn: () => Promise<void>) {
    fail("");
    working(true);
    say("");
    try {
      await fn();
    } catch (e) {
      fail(e instanceof Error ? e.message : "Could not load the simulation.");
    } finally {
      working(false);
    }
  }
  useEffect(() => {
    let cleanup = () => {};
    let active = true;
    void task(async () => {
      let catalog: Summary[];
      if (__DEMO__) {
        const embedded =
          document.getElementById("simulated-results")?.textContent;
        if (!embedded) throw Error("Demo export unavailable.");
        const data = JSON.parse(embedded);
        if (
          data.mode !== "SIMULATED" ||
          data.runs.some(
            (r: Report) => r.source !== "synthetic" || r.mode !== "SIMULATED",
          )
        )
          throw Error("Invalid demo source.");
        demo.current = data.runs;
        catalog = data.runs;
      } else {
        const local = await import("./local");
        if (!active) return;
        cleanup = local.connect(accept, link);
        catalog = await local.list();
      }
      if (!catalog.length) throw Error("No simulation results available.");
      const primary = await load(catalog[0].id);
      const second =
        catalog.find((x) => x.strategy !== primary.strategy) ?? catalog[1];
      if (second) compare(await load(second.id));
      current(primary);
      list(catalog);
    });
    return () => {
      active = false;
      cleanup();
    };
  }, []);
  const choose = (id: string, other = false) =>
    task(async () => {
      const selection = await load(id);
      if (other) compare(selection);
      else {
        if (selection.id === b?.id) compare(a);
        current(selection);
      }
    });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const spec = Object.fromEntries(
      Array.from(new FormData(e.currentTarget), ([key, v]) => [
        key,
        key === "strategy" ? v : Number(v),
      ]),
    );
    if (spec.fast >= spec.slow) {
      fail("The fast window must be shorter than the slow window.");
      return;
    }
    if (!__DEMO__)
      void task(async () => {
        const local = await import("./local");
        const result = await local.write<Report>("runs", spec);
        const catalog = await local.list();
        if (result.id !== a?.id) compare(a);
        current(result);
        list(catalog);
        open(null);
        visit("Overview");
        say(
          "Backtest complete · " +
            result.id.slice(0, 10) +
            " · " +
            name(result),
        );
      });
  }
  function command(action: string) {
    if (__DEMO__ || !paper) return;
    void task(async () => {
      const local = await import("./local");
      const p = await local.write<Paper>("paper/" + action, { seq: paper.seq });
      accept(p);
      open(null);
      visit("Paper replay");
      if (action === "reset" && p.halt)
        fail(
          "Reset denied. Reconnect and advance to a fresh session before retrying.",
        );
    });
  }
  const show = (s: Modal) => {
    fail("");
    open(s);
    toggle(false);
  };
  const tab = (s: Screen, i: number) => {
    const Icon = icons[i];
    return (
      <button
        key={s}
        aria-current={s === screen ? "page" : undefined}
        onClick={() => visit(s)}
      >
        <Icon />
        {s}
      </button>
    );
  };
  const options = (other: boolean) => (
    <select
      aria-label={other ? "Comparison run" : "Selected run"}
      value={other ? b?.id : a?.id}
      disabled={busy}
      onChange={(e) => void choose(e.target.value, other)}
    >
      {runs
        .filter((x) => !other || x.id !== a?.id)
        .map((x) => (
          <option key={x.id} value={x.id}>
            {name(x)}
          </option>
        ))}
    </select>
  );
  const warning = error && (
    <div className="warning" role="alert">
      <TriangleAlert />
      {error}
      <button onClick={() => location.reload()}>Refresh</button>
    </div>
  );
  const replay = !__DEMO__ && screen === "Paper replay";
  return (
    <>
      {menu && (
        <button
          className="veil"
          aria-label="Close navigation"
          onClick={() => toggle(false)}
        />
      )}
      <aside className={menu ? "shown" : ""}>
        <div className="brand">
          <svg width="34" height="34" viewBox="0 0 34 34" fill="none">
            <path
              d="M3 5v13a13 13 0 0 0 26 0V4"
              stroke="#769aff"
              strokeWidth="5"
            />
            <path
              d="M12 6v12a4 4 0 0 0 8 0V9"
              stroke="#e8efff"
              strokeWidth="5"
            />
          </svg>
          Unigent
        </div>
        <nav>
          <h3>Research</h3>
          {screens.slice(0, 2).map(tab)}
          <h3>Execution</h3>
          {screens.slice(2, __DEMO__ ? 5 : 6).map((s, i) => tab(s, i + 2))}
        </nav>
        <div className="bottom">
          {!__DEMO__ && (
            <>
              <div className="connection">
                <i className={online ? "dot" : "dot off"} />
                {online ? "Engine connected" : "Reconnecting…"}
              </div>
              <button
                className="kill"
                disabled={!paper || busy || paper.halt === "KILL"}
                onClick={() => show("Kill switch")}
              >
                <OctagonX />
                {paper?.halt === "KILL" ? "Paper halted" : "Kill switch"}
              </button>
            </>
          )}
          {__DEMO__ && <span>Read-only demo</span>}
        </div>
      </aside>
      <div className="workspace">
        <header>
          <button
            className="mobile"
            aria-label="Open navigation"
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>
          <span className="crumb">
            {screens.indexOf(screen) < 2 ? "Research" : "Execution"}
            <ChevronRight />
          </span>
          <b>{screen}</b>
          <div className="spacer" />
          <span className="sim">
            <FlaskConical />
            SIMULATED
          </span>
          <button
            className="help"
            aria-label="About this workspace"
            onClick={() => show("About this workspace")}
          >
            <CircleHelp />
          </button>
        </header>
        <main>
          {!modal && warning}
          {notice && (
            <div className="notice" role="status">
              {notice}
              <button aria-label="Dismiss" onClick={() => say("")}>
                <X />
              </button>
            </div>
          )}
          {!__DEMO__ && paper?.halt && !replay && (
            <button className="warning" onClick={() => visit("Paper replay")}>
              Paper halted · {paper.halt} <ChevronRight />
            </button>
          )}
          {!a && !error && (
            <div className="empty" role="status">
              <LoaderCircle className="spin" />
              Loading simulated runs…
            </div>
          )}
          {a && (
            <>
              <div className="pagehead">
                <div>
                  <h1>
                    {screen === "Overview" ? "Backtest overview" : screen}
                  </h1>
                  {!replay ? (
                    <div className="subtitle">
                      <CalendarDays />
                      {date(a.curve[0].day, false)} –{" "}
                      {date(a.curve.at(-1)!.day)} <i /> NSE cash · Daily
                    </div>
                  ) : (
                    <div className="subtitle">
                      Separate paper account · Moving average 3/10 · 1× costs
                    </div>
                  )}
                </div>
                <div className="actions">
                  {screen === "Overview" && (
                    <button
                      className="secondary"
                      onClick={() => visit("Compare runs")}
                    >
                      <Columns2 />
                      Compare
                    </button>
                  )}
                  {!__DEMO__ && !replay && (
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() => show("Run backtest")}
                    >
                      <Play />
                      Run backtest
                    </button>
                  )}
                  {__DEMO__ && (
                    <span className="note">Read-only · Synthetic</span>
                  )}
                </div>
              </div>
              {busy && !modal && (
                <div role="status" className="notice">
                  <LoaderCircle className="spin" />
                  Updating simulation…
                </div>
              )}
              {screen === "Overview" ? (
                <>
                  {a.halts.length > 0 && (
                    <div className="warning">
                      Halted on {a.halts[0].day} · {a.halts[0].reason}
                    </div>
                  )}
                  <Stats run={a} />
                  <div className="insights">
                    <Chart run={a} other={b} />
                    <Details
                      run={a}
                      onMore={() => show("Performance metrics")}
                    />
                  </div>
                  <Activity key={a.id} run={a} />
                </>
              ) : screen === "Compare runs" ? (
                <>
                  <div className="card compare">
                    <div className="pair">
                      <label>Run A{options(false)}</label>
                      <label>Run B{options(true)}</label>
                    </div>
                    {b && (
                      <>
                        <Chart run={a} other={b} />
                        <Metrics a={a} b={b} />
                      </>
                    )}
                  </div>
                </>
              ) : replay ? (
                !paper ? (
                  <div className="empty">Waiting for the local account…</div>
                ) : (
                  <Replay
                    paper={paper}
                    online={online}
                    busy={busy}
                    command={command}
                    kill={() => show("Kill switch")}
                  />
                )
              ) : (
                <>
                  <div className="toolbar">
                    {options(false)}
                    <span>{source(a)}</span>
                  </div>
                  {screen === "Risk review" && (
                    <div className="card paper">
                      <h2>
                        <ShieldCheck />
                        Backtest risk events
                      </h2>
                      <p>
                        {a.rejections.length} rejected orders · {a.halts.length}{" "}
                        halts
                      </p>
                      {a.halts.map((h, i) => (
                        <p key={i}>
                          {h.day} · {h.reason}
                        </p>
                      ))}
                    </div>
                  )}
                  <Activity
                    key={screen + a.id}
                    run={a}
                    only={screen !== "Order activity"}
                    initial={
                      screen === "Positions"
                        ? "positions"
                        : screen === "Risk review"
                          ? "rejections"
                          : "timeline"
                    }
                  />
                </>
              )}
              <div className="footnote">
                SIMULATED · {source(a)} ·{" "}
                {replay ? "Paper account" : "Full-sample backtest"} ·{" "}
                {a.source === "synthetic"
                  ? "Fictional instruments"
                  : "Missing delistings can bias returns"}{" "}
                · No live orders
              </div>
            </>
          )}
        </main>
      </div>
      {modal && (
        <Dialog title={modal} close={() => show(null)}>
          {warning}
          {!__DEMO__ && modal === "Run backtest" && a && (
            <Form submit={submit} busy={busy} run={a} />
          )}
          {modal === "Performance metrics" && a && <Metrics a={a} />}
          {!__DEMO__ && modal === "Kill switch" && (
            <>
              <p>
                Halt the simulated paper account and cancel all its open orders?
                Existing holdings and completed fills stay in the ledger.
                Historical backtests are unaffected.
              </p>
              <div className="actions">
                <button className="secondary" onClick={() => show(null)}>
                  Cancel
                </button>
                <button
                  disabled={busy}
                  className="danger"
                  onClick={() => command("kill")}
                >
                  Halt paper trading
                </button>
              </div>
            </>
          )}
          {modal === "About this workspace" && (
            <>
              <p>
                Unigent is a daily research workspace for simulated Indian cash
                equities. No live orders can be placed.
              </p>
              <p>
                Equity includes cash, receivables and marked positions. Drawdown
                measures the decline from the highest equity so far. The 20D and
                40D views count trading sessions.
              </p>
              <p>
                {__DEMO__
                  ? "Read-only demonstration using synthetic prices."
                  : "The paper account advances one recorded session at a time. The kill switch affects only this account."}
              </p>
            </>
          )}
        </Dialog>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
