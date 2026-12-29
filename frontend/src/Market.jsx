import { useEffect, useState } from "react";

export function Directory({ api }) {
  const [rows, setRows] = useState(null), [q, setQ] = useState(""), [error, setError] = useState("");
  useEffect(() => { api("/directory").then(setRows).catch(e => { setError(e.message); setRows([]); }); }, []);
  const shown = (rows || []).filter(b => `${b.name} ${b.product} ${b.location}`.toLowerCase().includes(q.toLowerCase()));
  return <section className="panel"><h2>Business directory</h2>{error && <p role="alert">{error}</p>}
    <label>Search by name, product or place<input value={q} onChange={e => setQ(e.target.value)} /></label>
    {rows === null ? <p>Loading…</p> : !shown.length ? <p>No matching businesses.</p> : shown.map(b => <article key={b.id}>
      <h3>{b.name} {b.verified && "✓ Verified"}</h3><p>{b.product} · {b.location} · {b.rating ? `★ ${b.rating} (${b.reviews})` : "No reviews yet"}</p></article>)}</section>;
}

export function JobExtras({ api, job, role }) {
  const [msgs, setMsgs] = useState(null), [note, setNote] = useState("");
  const load = () => api(`/messages/${job.id}`).then(setMsgs).catch(e => setNote(e.message));
  const send = (e, path, body, done) => { e.preventDefault(); const f = e.target; api(path, "POST", body(new FormData(f))).then(() => { f.reset(); done(); }).catch(x => setNote(x.message)); };
  return <div>
    <button onClick={load}>{msgs ? "Refresh messages" : "Messages"}</button>
    {msgs && <><ul>{msgs.map((m, i) => <li key={i}><strong>{m.sender}:</strong> {m.text}</li>)}</ul>
      <form onSubmit={e => send(e, `/messages/${job.id}`, f => ({ text: f.get("t") }), load)}><input name="t" aria-label="Message" required /><button>Send</button></form></>}
    {role === "buyer" && job.status === "Received by buyer" && <form onSubmit={e => send(e, `/reviews/${job.id}`, f => ({ rating: Number(f.get("r")), comment: f.get("c") }), () => setNote("Review saved"))}>
      <label>Rating<select name="r">{[5, 4, 3, 2, 1].map(n => <option key={n}>{n}</option>)}</select></label><label>Comment<input name="c" /></label><button>Submit review</button></form>}
    {note && <p role="status">{note}</p>}</div>;
}

export function Drafts({ api, text, onPick }) {
  const [data, setData] = useState({ drafts: [], previous: [] }), [note, setNote] = useState("");
  const load = () => api("/drafts").then(setData).catch(e => setNote(e.message));
  useEffect(() => { load(); }, []);
  const all = [...data.drafts.map(d => ["Draft", d]), ...data.previous.map(d => ["Previous", d])];
  return <div>
    <select aria-label="Reuse a request" value="" onChange={e => onPick(all[e.target.value][1].text)}>
      <option value="" disabled>Reuse a draft or previous request</option>
      {all.map(([kind, d], i) => <option key={i} value={i}>{kind}: {d.text.slice(0, 60)}</option>)}</select>
    <button type="button" disabled={!text.trim()} onClick={() => api("/drafts", "POST", { text }).then(() => { setNote("Draft saved"); load(); }).catch(e => setNote(e.message))}>Save draft</button>
    {note && <span role="status"> {note}</span>}</div>;
}
