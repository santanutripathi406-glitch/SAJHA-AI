import { useEffect, useState } from "react";

export default function Production({ api, role }) {
  const [rows, setRows] = useState(null), [note, setNote] = useState("");
  const load = () => api("/production").then(setRows).catch(e => { setNote(e.message); setRows([]); });
  useEffect(() => { load(); }, []);
  const save = (e, id) => { e.preventDefault(); const f = new FormData(e.target);
    api(`/production/${id}`, "PUT", Object.fromEntries(["produced", "passed", "rejected"].map(k => [k, Number(f.get(k))])))
      .then(() => { setNote("Saved"); load(); }).catch(x => setNote(x.message)); };
  return <section className="panel"><h2>Production and quality</h2>{note && <p role="status">{note}</p>}
    {rows === null ? <p>Loading…</p> : !rows.length ? <p>Jobs appear here once an order is accepted.</p> : rows.map(j => <article key={j.id}>
      <h3>Order #{j.order} · {j.product} · {j.business}</h3>
      <progress max={j.quantity} value={j.passed} /> {j.passed} of {j.quantity} passed, {j.produced} produced, {j.rejected} rejected
      {role === "entrepreneur" && <form onSubmit={e => save(e, j.id)}>{["produced", "passed", "rejected"].map(k =>
        <label key={k}>Total {k}<input name={k} type="number" min="0" max={j.quantity} defaultValue={j[k]} required /></label>)}<button>Update</button></form>}
    </article>)}</section>;
}
