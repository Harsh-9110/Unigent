import type { Paper, Report, Summary } from "./model";
async function read<T>(path: string, options?: RequestInit): Promise<T> {
  const r = await fetch("/api/" + path, options);
  if (!r.ok) {
    const detail = (await r.json().catch(() => null))?.detail;
    throw Error(
      typeof detail === "string"
        ? detail
        : (detail?.[0]?.msg ??
            "Request failed. Check the local service and refresh."),
    );
  }
  const data = await r.json();
  if (data.mode !== "SIMULATED")
    throw Error("Unexpected server mode. Access blocked.");
  return data;
}
export async function list() {
  return (await read<{ runs: Summary[] }>("runs")).runs;
}
export const report = (id: string) => read<Report>("runs/" + id);
export async function write<T>(path: string, body: object) {
  const { token } = await read<{ token: string }>("session");
  return read<T>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session": token,
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify(body),
  });
}
export function connect(
  accept: (p: Paper) => void,
  status: (up: boolean) => void,
) {
  let closed = false,
    timer: number,
    socket: WebSocket;
  function open() {
    socket = new WebSocket("ws://" + location.host + "/api/stream");
    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.mode !== "SIMULATED" || data.paper?.mode !== "SIMULATED") {
        socket.close();
        return;
      }
      if (!closed) {
        accept(data.paper);
        status(true);
      }
    };
    socket.onclose = () => {
      if (!closed) {
        status(false);
        timer = window.setTimeout(open, 1500);
      }
    };
  }
  open();
  return () => {
    closed = true;
    clearTimeout(timer);
    socket.close();
  };
}
