import { useEffect, useState } from "react";

export default function Procurement({ api, role }) {
  const supplier = role === "partner";
  const [rows, setRows] = useState(null), [items, setItems] = useState([]), [error, setError] = useState("");
  const load = () => api("/rfqs").then(setRows).catch(e => { setError(e.message); setRows([]); });
  useEffect(() => { load(); if (!supplier) api("/inventory").then(setItems).catch(e => setError(e.message)); }, []);
  const run = (path, body) => api(path, "POST", body).then(() => { setError(""); load(); }).catch(e => setError(e.message));
  const submit = fn => e => { e.preventDefault(); fn(new FormData(e.target)); };
  return <section className="panel">
    <h2>{supplier ? "Quote requests" : "Material purchasing"}</h2>
    {error && <p role="alert">{error}</p>}
    {!supplier && (items.length ? <form onSubmit={submit(f => run("/rfqs", { item_id: Number(f.get("item")), quantity: Number(f.get("q")) }))}>
      <label>Material<select name="item">{items.map(i => <option key={i.id} value={i.id}>{i.name} ({i.unit})</option>)}</select></label>
      <label>Quantity<input name="q" type="number" min="1" required /></label><button>Request quotes</button>
    </form> : <p>Add an item in Inventory first.</p>)}
    {rows === null ? <p>Loading…</p> : !rows.length ? <p>No requests yet.</p> : rows.map(x => <article key={x.id}>
      <h3>#{x.id} · {x.quantity} {x.unit} {x.item} · {x.status}</h3>
      <ul>{x.quotes.map(q => <li key={q.id}>₹{q.unit_price} per {x.unit}, total ₹{q.total}, {q.lead_days} days {q.chosen && <strong>Selected</strong>}
        {!supplier && x.status === "Open" && <button onClick={() => confirm("Place a purchase order with this quote?") && run(`/rfqs/${x.id}/accept/${q.id}`)}>Order</button>}</li>)}</ul>
      {supplier && x.status === "Open" && !x.quotes.length && <form onSubmit={submit(f => run(`/rfqs/${x.id}/quotes`, { unit_price: f.get("p"), lead_days: Number(f.get("d")) }))}>
        <label>Unit price (₹)<input name="p" type="number" min="0.01" step="0.01" required /></label>
        <label>Lead time (days)<input name="d" type="number" min="0" required /></label><button>Send quote</button></form>}
      {supplier && x.status === "Ordered" && <button onClick={() => run(`/rfqs/${x.id}/dispatch`)}>Mark dispatched</button>}
      {!supplier && x.status === "Dispatched" && <button onClick={() => run(`/rfqs/${x.id}/receive`)}>Confirm receipt</button>}
    </article>)}
  </section>;
}
