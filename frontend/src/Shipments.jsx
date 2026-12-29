import { useEffect, useState } from "react";
import { JobExtras } from "./Market.jsx";
import { Documents } from "./Extras.jsx";

export default function Shipments({ api, role }) {
  const [rows, setRows] = useState(null), [error, setError] = useState("");
  const load = () => api("/shipments").then(setRows).catch(e => { setError(e.message); setRows([]); });
  useEffect(() => { load(); }, []);
  return <section className="panel"><h2>Shipments</h2>{error && <p role="alert">{error}</p>}
    {rows === null ? <p>Loading…</p> : !rows.length ? <p>Shipments appear once an order is accepted.</p> : rows.map(x => <article key={x.id}>
      <h3>Order #{x.order} · {x.quantity} {x.product} · {x.business}</h3><p>Status: <strong>{x.status}</strong></p>
      {x.next && <button onClick={() => confirm(`Mark as "${x.next}"?`) && api(`/shipments/${x.id}/advance`, "POST").then(() => { setError(""); load(); }).catch(e => setError(e.message))}>Mark as {x.next}</button>}
      <JobExtras api={api} job={x} role={role} />
      <Documents api={api} id={x.id} />
    </article>)}</section>;
}
