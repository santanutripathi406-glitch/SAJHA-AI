import { useEffect, useState } from "react";

export function Catalogue({ api, role }) {
  const [rows, setRows] = useState(null), [q, setQ] = useState(""), [error, setError] = useState("");
  const load = () => api("/catalogue").then(setRows).catch(e => { setError(e.message); setRows([]); });
  useEffect(() => { load(); }, []);
  const add = e => { e.preventDefault(); const form = e.target, f = Object.fromEntries(new FormData(form));
    api("/catalogue", "POST", { ...f, price: Number(f.price), moq: Number(f.moq) }).then(() => { form.reset(); setError(""); load(); }).catch(x => setError(x.message)); };
  const shown = (rows || []).filter(p => `${p.name} ${p.details} ${p.business}`.toLowerCase().includes(q.toLowerCase()));
  return <section className="panel"><h2>Product catalogue</h2>{error && <p role="alert">{error}</p>}
    {role === "entrepreneur" && <form onSubmit={add}><label>Product<input name="name" required minLength="2" /></label><label>Details<input name="details" /></label>
      <label>Price (₹)<input name="price" type="number" min="0.01" step="0.01" required /></label><label>Minimum order<input name="moq" type="number" min="1" required /></label><button>Add product</button></form>}
    <label>Search<input value={q} onChange={e => setQ(e.target.value)} /></label>
    {rows === null ? <p>Loading…</p> : !shown.length ? <p>No products found.</p> : shown.map(p => <article key={p.id}><h3>{p.name} · ₹{p.price}</h3>
      <p>{p.business} · minimum {p.moq} · {p.details}</p>{p.mine && <button onClick={() => confirm(`Remove ${p.name}?`) && api(`/catalogue/${p.id}`, "DELETE").then(load).catch(e => setError(e.message))}>Remove</button>}</article>)}</section>;
}

export function Documents({ api, id }) {
  const [files, setFiles] = useState(null), [note, setNote] = useState("");
  const load = () => api(`/documents/${id}`).then(setFiles).catch(e => setNote(e.message));
  const pick = e => { const file = e.target.files[0]; e.target.value = ""; if (!file) return;
    if (file.size > 1000000) return setNote("File must be 1 MB or smaller");
    const reader = new FileReader(); reader.onload = () => api(`/documents/${id}`, "POST", { name: file.name, content: reader.result.split(",")[1] }).then(() => { setNote("Uploaded"); load(); }).catch(x => setNote(x.message)); reader.readAsDataURL(file); };
  return <div><button onClick={load}>Files</button> <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={pick} aria-label="Upload file" />
    {files && <ul>{files.length ? files.map(f => <li key={f.id}><a download={f.name} href={`data:application/octet-stream;base64,${f.content}`}>{f.name}</a></li>) : <li>No files yet</li>}</ul>}{note && <p role="status">{note}</p>}</div>;
}

export function Insights({ api }) {
  const [charts, setCharts] = useState(null), [error, setError] = useState("");
  useEffect(() => { api("/insights").then(setCharts).catch(e => { setError(e.message); setCharts([]); }); }, []);
  return <section className="panel"><h2>Insights</h2>{error && <p role="alert">{error}</p>}{charts === null ? <p>Loading…</p> : charts.map(c => { const max = Math.max(1, ...c.bars.map(b => b.value));
    return <article key={c.title}><h3>{c.title}</h3>{!c.bars.length ? <p>No data yet.</p> : c.bars.map(b => <div key={b.label}><span>{b.label}: {b.value}</span>
      <div style={{ height: 10, borderRadius: 5, background: "var(--brand)", width: `${100 * b.value / max}%` }} /></div>)}</article>; })}</section>;
}
