import { Activity as Pulse, Play } from "lucide-react";
import { rupees, type Paper } from "./model";
import { Chart } from "./Chart";
import { Activity } from "./Activity";

export function Replay({
  paper,
  online,
  busy,
  command,
  kill,
}: {
  paper: Paper;
  online: boolean;
  busy: boolean;
  command: (action: string) => void;
  kill: () => void;
}) {
  return (
    <>
      <section className="card paper">
        <h2>
          <Pulse />
          {!online
            ? "Connection lost · Last known state"
            : paper.halt
              ? "Halted · " + paper.halt
              : "Ready for replay"}
        </h2>
        <p>
          Session {paper.cursor} of {paper.sessions} ·{" "}
          {paper.connected ? "Feed connected" : "Feed disconnected"} ·{" "}
          {paper.fresh ? "Fresh mark" : "No fresh mark"} · {paper.open_orders}{" "}
          open {paper.open_orders === 1 ? "order" : "orders"}
        </p>
        <p>
          Equity {rupees(paper.equity)} · Available {rupees(paper.available)}
        </p>
        <div className="actions">
          <button
            className="primary"
            disabled={
              busy ||
              !online ||
              !paper.connected ||
              paper.cursor === paper.sessions
            }
            onClick={() => command("step")}
          >
            <Play />
            {paper.halt ? "Advance while halted" : "Next session"}
          </button>
          <button
            className="secondary"
            disabled={busy || !online}
            onClick={() =>
              command(paper.connected ? "disconnect" : "reconnect")
            }
          >
            {paper.connected ? "Disconnect" : "Reconnect"}
          </button>
          {paper.halt ? (
            <button
              className="secondary"
              disabled={busy || !online || !paper.fresh}
              onClick={() => command("reset")}
            >
              Reset halt
            </button>
          ) : (
            <button className="danger" disabled={busy} onClick={kill}>
              Kill switch
            </button>
          )}
        </div>
        {paper.halt && (
          <p>
            Advancing while halted updates marks without trading. Reconnect if
            needed, advance to fresh data and review before resetting.
          </p>
        )}
      </section>
      {paper.cursor > 0 && <Chart run={paper.report} />}
      <Activity run={paper.report} />
    </>
  );
}
