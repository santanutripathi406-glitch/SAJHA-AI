import { useEffect, useState } from "react";

export default function Admin({ api, logout }) {
  const [data, setData] = useState(null), [error, setError] = useState("");
  const load = () => api("/admin/overview").then(setData).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  const act = path => api(path, "POST").then(load).catch(e => setError(e.message));
  return <main style={{ maxWidth: 900, margin: "24px auto", padding: 16 }}>
    <section className="panel"><h2>SAJHA AI admin</h2><button onClick={logout}>Sign out</button>{error && <p role="alert">{error}</p>}</section>
    {data && <>
      <section className="panel"><h3>Users ({data.users.length})</h3><ul>{data.users.map(u => <li key={u.id}>{u.name} · {u.email} · {u.role}
        {u.role !== "admin" && <button onClick={() => confirm(`${u.suspended ? "Reactivate" : "Suspend"} ${u.email}?`) && act(`/admin/users/${u.id}/suspension`)}>{u.suspended ? "Reactivate" : "Suspend"}</button>}</li>)}</ul></section>
      <section className="panel"><h3>Businesses</h3><ul>{data.businesses.map(b => <li key={b.id}>{b.name} {b.verified && <strong>Verified</strong>}
        <button onClick={() => act(`/admin/businesses/${b.id}/verification`)}>{b.verified ? "Remove verification" : "Verify"}</button></li>)}</ul></section>
      <section className="panel"><h3>Audit log</h3><ul>{data.audit.map((a, i) => <li key={i}>{a}</li>)}</ul></section></>}
  </main>;
}
