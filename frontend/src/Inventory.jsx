import { useEffect, useState } from "react";

export default function Inventory({ api }) {
  const [items, setItems] = useState(null), [error, setError] = useState("");
  const [log, setLog] = useState(null);
  const load = () => api("/inventory").then(setItems).catch(e => { setError(e.message); setItems([]); });
  useEffect(() => { load(); }, []);
  async function send(e, path, body) {
    e.preventDefault(); const form = e.target;
    try { await api(path, "POST", body(new FormData(form))); form.reset(); setError(""); setLog(null); load(); }
    catch (x) { setError(x.message); }
  }
  return <section className="panel">
    <h2>Inventory</h2>
    {items?.length > 0 && <button onClick={() => {
      const cell = v => `"${String(v).replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`;
      const csv = [["Item", "Unit", "On hand", "Reserved", "Available"], ...items.map(i => [i.name, i.unit, i.on_hand, i.reserved, i.available])].map(r => r.map(cell).join(",")).join("\n");
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "inventory.csv"; a.click(); URL.revokeObjectURL(a.href);
    }}>Export CSV</button>}
    {error && <p role="alert">{error}</p>}
    <form onSubmit={e => send(e, "/inventory", f => ({ name: f.get("name"), unit: f.get("unit"), low_at: Number(f.get("low")) }))}>
      <label>Item<input name="name" required minLength="2" /></label>
      <label>Unit<input name="unit" required /></label>
      <label>Low-stock level<input name="low" type="number" min="0" defaultValue="0" /></label>
      <button>Add item</button>
    </form>
    {items === null ? <p>Loading…</p> : !items.length ? <p>No stock items yet.</p> :
      <div className="table-wrap"><table><thead><tr><th>Item</th><th>On hand</th><th>Reserved</th><th>Available</th><th>Movement</th></tr></thead>
        <tbody>{items.map(i => <tr key={i.id}>
          <td>{i.name} {i.low && <strong>Low stock</strong>}</td><td>{i.on_hand} {i.unit}</td><td>{i.reserved}</td><td>{i.available}</td>
          <td><form onSubmit={e => send(e, `/inventory/${i.id}/movements`, f => ({ kind: f.get("kind"), quantity: Number(f.get("q")) }))}>
            <select name="kind" aria-label="Type">{["receive", "consume", "reserve", "release"].map(k => <option key={k}>{k}</option>)}</select>
            <input name="q" type="number" min="1" required aria-label="Quantity" /><button>Save</button>
            <button type="button" onClick={() => api(`/inventory/${i.id}/movements`).then(rows => setLog({ name: i.name, rows })).catch(x => setError(x.message))}>History</button>
          </form></td></tr>)}</tbody></table></div>}
    {log && <><h3>{log.name}: history</h3><ul>{log.rows.map((r, n) => <li key={n}>{r.kind} {r.quantity} · {new Date(r.created + (r.created.endsWith("Z") ? "" : "Z")).toLocaleString()}</li>)}</ul></>}
  </section>;
}
