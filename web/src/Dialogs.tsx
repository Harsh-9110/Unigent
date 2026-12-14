import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type FormEvent,
} from "react";
import { FlaskConical, LoaderCircle, Play, X } from "lucide-react";
import { rupees, source, type Report } from "./model";

export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div>
        <div className="dialoghead">
          <h2>{title}</h2>
          <button onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        <span className="sim">
          <FlaskConical /> SIMULATED
        </span>
        {children}
      </div>
    </dialog>
  );
}

export function Form({
  busy,
  submit,
  run,
}: {
  busy: boolean;
  submit: (e: FormEvent<HTMLFormElement>) => void;
  run: Report;
}) {
  const [kind, set] = useState(
    run.strategy === "MovingAverage" ? "ma" : "hold",
  );
  return (
    <form onSubmit={submit}>
      <p>
        {source(run)} · {run.curve.length} sessions · {rupees(run.initial)}{" "}
        capital
      </p>
      <label>
        Strategy
        <select
          name="strategy"
          value={kind}
          onChange={(e) => set(e.target.value)}
        >
          <option value="ma">Moving average crossover</option>
          <option value="hold">Buy &amp; hold</option>
        </select>
      </label>
      {kind === "ma" && (
        <div className="pair">
          <label>
            Fast window
            <input
              type="number"
              name="fast"
              min="1"
              max="249"
              defaultValue={run.parameters.fast ?? 3}
              required
            />
          </label>
          <label>
            Slow window
            <input
              type="number"
              name="slow"
              min="2"
              max="250"
              defaultValue={run.parameters.slow ?? 10}
              required
            />
          </label>
        </div>
      )}
      <div className="pair">
        <label>
          Target shares
          <input
            type="number"
            name="shares"
            min="1"
            max="100000"
            defaultValue={run.parameters.shares}
            required
          />
        </label>
        <label>
          Cost multiplier
          <select name="cost" defaultValue={run.cost}>
            {[0, 1, 2].map((n) => (
              <option value={n} key={n}>
                {n}×
              </option>
            ))}
          </select>
        </label>
      </div>
      <p>
        Applies estimated delivery fees, spread and slippage at the selected
        multiplier. Orders can fill from the next eligible close.
      </p>
      <button className="primary" disabled={busy}>
        {busy ? <LoaderCircle className="spin" /> : <Play />}Run backtest
      </button>
    </form>
  );
}
