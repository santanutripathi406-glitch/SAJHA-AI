import { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import Inventory from "./Inventory.jsx";
import Procurement from "./Procurement.jsx";
import Production from "./Production.jsx";
import Account from "./Account.jsx";
import Shipments from "./Shipments.jsx";
import Admin from "./Admin.jsx";
import { Directory, Drafts } from "./Market.jsx";
import { Catalogue, Insights } from "./Extras.jsx";
try { document.documentElement.dataset.theme = localStorage.getItem("sajha-theme") || "light"; } catch {}

const readSession = () => {
  try { return JSON.parse(sessionStorage.getItem("sajha-session") || "null"); }
  catch { return null; }
};
const money = value => value == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(Number(value));

async function api(path, method = "GET", body) {
  const session = readSession();
  const response = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", ...(session?.token ? { Authorization: "Bearer " + session.token } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.message || JSON.stringify(detail) || "Request failed");
  }
  return data;
}

function Notice({ children, tone = "info" }) {
  if (!children) return null;
  return <div className={`notice ${tone}`} role={tone === "error" ? "alert" : "status"}>{children}</div>;
}
function Button({ children, secondary = false, ...props }) {
  return <button className={secondary ? "button secondary" : "button"} {...props}>{children}</button>;
}
function Panel({ title, subtitle, children, action }) {
  return <section className="panel"><div className="panel-head"><div><h2>{title}</h2>{subtitle && <p className="muted">{subtitle}</p>}</div>{action}</div>{children}</section>;
}
function Metric({ label, value, detail }) {
  return <div className="metric"><span>{label}</span><strong>{value ?? "—"}</strong>{detail && <small>{detail}</small>}</div>;
}
function Status({ value }) {
  const tone = /accepted|confirmed|delivered|ready/i.test(value || "") ? "good" : /rejected|declined|cancelled/i.test(value || "") ? "bad" : "pending";
  return <span className={`status ${tone}`}>{value || "Unknown"}</span>;
}

function Auth({ onLogin }) {
  const [register, setRegister] = useState(false);
  const [form, setForm] = useState({ name: "", email: "buyer@demo.in", password: "demo1234", role: "buyer" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = key => event => setForm(current => ({ ...current, [key]: event.target.value }));
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const result = await api("/auth/" + (register ? "register" : "login"), "POST", form);
      sessionStorage.setItem("sajha-session", JSON.stringify(result)); onLogin(result);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <div className="auth-layout">
    <div className="auth-story">
      <div className="brand-mark">SAJHA <span>AI</span></div>
      <p className="eyebrow">COLLECTIVE COMMERCE & MARKET INTELLIGENCE</p>
      <h1>One network.<br/>Shared capabilities.<br/><em>Bigger opportunities.</em></h1>
      <p>Helping small businesses collaborate, combine capacity and respond to larger opportunities with transparent business intelligence.</p>
      <div className="story-tags"><span>Entrepreneurs</span><span>Buyers</span><span>Fulfilment partners</span></div>
    </div>
    <form className="auth-card" onSubmit={submit}>
      <p className="eyebrow">WELCOME TO SAJHA</p><h2>{register ? "Create your account" : "Sign in to your workspace"}</h2>
      {register && <><label>Your name<input required value={form.name} onChange={set("name")} /></label><label>Account type<select value={form.role} onChange={set("role")}><option value="buyer">Buyer</option><option value="entrepreneur">Entrepreneur</option><option value="partner">Partner / fulfilment</option></select></label></>}
      <label>Email address<input required type="email" value={form.email} onChange={set("email")} /></label>
      <label>Password<input required type="password" value={form.password} onChange={set("password")} /></label>
      <Notice tone="error">{error}</Notice>
      <Button disabled={busy}>{busy ? "Please wait…" : register ? "Create account" : "Sign in"}</Button>
      <button type="button" className="text-button" onClick={() => { setRegister(v => !v); setError(""); }}> {register ? "Already registered? Sign in" : "New to SAJHA? Create an account"}</button>
      <p className="demo-hint">Demo password: <b>demo1234</b>. Sample account emails are listed in the README.</p>
    </form>
  </div>;
}

function Dashboard({ user }) {
  const [data, setData] = useState(null), [notifications, setNotifications] = useState([]), [error, setError] = useState("");
  useEffect(() => { Promise.all([api("/dashboard"), api("/notifications")]).then(([d, n]) => { setData(d); setNotifications(n); }).catch(e => setError(e.message)); }, []);
  const roleTitle = user.role === "buyer" ? "Buyer workspace" : user.role === "entrepreneur" ? "Entrepreneur workspace" : "Partner workspace";
  if (!data) return <Panel title={roleTitle}><Notice tone="error">{error}</Notice><p>Loading workspace…</p></Panel>;
  return <div className="stack">
    <div className="welcome"><div><p className="eyebrow">YOUR SAJHA WORKSPACE</p><h1>Good to see you, {user.name.split(" ")[0]}.</h1><p>Manage your activity and collaborate through one shared network.</p></div><div className="role-chip">{user.role === "entrepreneur" ? "Entrepreneur" : user.role === "buyer" ? "Buyer" : "Fulfilment partner"}</div></div>
    <div className="metrics">
      {user.role === "buyer" ? <><Metric label="Requirements" value={data.requirements}/><Metric label="Proposals" value={data.proposals}/><Metric label="Confirmed orders" value={data.confirmed_orders}/></> : user.role === "entrepreneur" ? <><Metric label="Open opportunities" value={data.opportunities}/><Metric label="Collaboration requests" value={data.collaboration_requests}/><Metric label="Accepted allocations" value={data.accepted_allocations}/></> : <><Metric label="Active listings" value={data.listings}/><Metric label="Pending requests" value={data.pending_requests}/></>}
    </div>
    <Panel title="Recent notifications" subtitle="Updates about requirements, proposals and collaboration requests.">
      {notifications.length ? <div className="notification-list">{notifications.slice(0, 6).map(n => <div className="notification" key={n.id}><span className="notification-dot"/><div>{n.text}<small>{n.created ? new Date(n.created).toLocaleString() : "Recent update"}</small></div></div>)}</div> : <p className="empty">You are all caught up. New activity will appear here.</p>}
    </Panel>
  </div>;
}

function RequirementBuilder({ onComplete }) {
  const [text, setText] = useState("I need 500 reusable cotton bags delivered within 15 days.");
  const [analysis, setAnalysis] = useState(null);
  const [fields, setFields] = useState({ product: "cotton bag", quantity: "500", days: "15", location: "Madurai", specifications: "Reusable cotton fabric; consistent size and stitching." });
  const [message, setMessage] = useState(""); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  async function analyse(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const result = await api("/requirements/analyse", "POST", { text }); setAnalysis(result);
      setFields({ product: result.product || "", quantity: result.quantity || "", days: result.days || "", location: result.location || "", specifications: result.specifications || "" });
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  const [mode, setMode] = useState("lowest_cost");
  async function confirm(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const result = await api("/requirements/confirm", "POST", { text, product: fields.product, quantity: Number(fields.quantity), days: Number(fields.days), location: fields.location, specifications: fields.specifications, mode });
      setMessage(result.message + (result.feasible ? ` Collective capacity: ${result.combined_capacity} units. Proposal created.` : ` Capacity gap: ${result.gap} units.`));
      setAnalysis(null); onComplete?.();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <Panel title="Create a buyer requirement" subtitle="Describe the order in your own words. Review extracted details before matching begins.">
    <Drafts api={api} text={text} onPick={t => { setText(t); setAnalysis(null); }}/>
    <form onSubmit={analysis ? confirm : analyse}>
      <label>What do you need?<textarea rows="4" value={text} onChange={e => { setText(e.target.value); setAnalysis(null); }} placeholder="Describe product, quantity, specifications and delivery timeline…"/></label>
      {!analysis ? <div className="form-actions"><Button disabled={busy || text.trim().length < 10}>{busy ? "Understanding request…" : "Understand requirement"}</Button></div> : <>
        <div className="ai-source"><span className="pulse"/> Analysis source: <b>{analysis.source}</b>{analysis.model && ` · ${analysis.model}`}</div>
        {analysis.contradictions?.length > 0 && <Notice tone="warning">Potential conflicts: {analysis.contradictions.join("; ")}</Notice>}
        {analysis.questions?.length > 0 && <Notice>{analysis.questions.join(" · ")}</Notice>}
        <div className="form-grid">
          {[["product","Product"],["quantity","Quantity"],["days","Delivery time (days)"],["location","Delivery location"],["specifications","Quality / specifications"]].map(([key,label]) => <label key={key}>{label}<input required={key !== "location" && key !== "specifications"} type={key === "quantity" || key === "days" ? "number" : "text"} min={key === "quantity" || key === "days" ? 1 : undefined} value={fields[key]} onChange={e => setFields(v => ({...v,[key]:e.target.value}))}/></label>)}
        </div>
        <label>Matching mode<select value={mode} onChange={e => setMode(e.target.value)}><option value="lowest_cost">Lowest production cost</option><option value="fewest_businesses">Fewest businesses</option><option value="balanced">Balanced workload</option></select></label>
        <div className="form-actions"><Button disabled={busy}>{busy ? "Finding suitable businesses…" : "Confirm and find collaborators"}</Button><Button secondary type="button" onClick={() => setAnalysis(null)}>Edit original request</Button></div>
      </>}
    </form>
    <Notice>{message}</Notice><Notice tone="error">{error}</Notice>
  </Panel>;
}

function Proposals({ user, refreshKey }) {
  const [items, setItems] = useState([]), [error, setError] = useState(""), [message, setMessage] = useState("");
  const [revisions, setRevisions] = useState({});
  const load = () => api("/proposals").then(setItems).catch(e => setError(e.message));
  useEffect(() => { load(); }, [refreshKey]);
  async function action(path, body, success) {
    try { const result = await api(path, "PUT", body); setMessage(success || result.status || "Updated"); setError(""); load(); }
    catch (e) { setError(e.message); }
  }
  if (!items.length) return <Panel title="Proposals" subtitle="Collective proposals and participation decisions"><p className="empty">No proposals are available yet.</p><Notice tone="error">{error}</Notice></Panel>;
  return <div className="stack"><Notice>{message}</Notice><Notice tone="error">{error}</Notice>{items.map(item => <article className="proposal-card" key={item.id}>
    <div className="proposal-head"><div><p className="eyebrow">PROPOSAL #{item.id}</p><h3>{item.requirement.quantity} × {item.requirement.product} · {item.requirement.days} days</h3><p className="muted">{item.requirement.location || "Location to confirm"} {item.requirement.specifications ? `· ${item.requirement.specifications}` : ""}</p></div><Status value={item.status}/></div>
    {user.role === "buyer" ? <>
      <div className="table-wrap"><table><thead><tr><th>Entrepreneur</th><th>Proposed quantity</th><th>Decision</th></tr></thead><tbody>{item.participants.map(p => <tr key={p.business_id}><td>{p.name}</td><td>{p.quantity}</td><td><Status value={p.status}/></td></tr>)}</tbody></table></div>
      {item.quote && <><div className="quote-strip"><div><small>Suggested quotation</small><strong>{money(item.quote.selling_price)}</strong></div><div><small>Estimated unit price</small><strong>{money(item.quote.unit_price)}</strong></div><div><small>Estimated production cost</small><strong>{money(item.quote.production)}</strong></div></div><QuoteEditor quote={item.quote} onSave={body => action(`/proposals/${item.id}/quote`, body, "Proposal quotation updated.")}/></>}
      {item.status === "Accepted" && <div className="form-actions"><Button onClick={() => action(`/proposals/${item.id}/buyer`, {accept:true}, "Order confirmed.")}>Confirm proposal</Button><Button secondary onClick={() => action(`/proposals/${item.id}/buyer`, {accept:false}, "Proposal declined.")}>Decline</Button></div>}
      {item.status === "Needs revision" && <details className="revision"><summary>Revise requirement and recalculate</summary><RevisionForm item={item} onSave={body => action(`/proposals/${item.id}/revision`, body, "Revision submitted.")}/></details>}
    </> : <>
      <div className="maker-share"><span>Your proposed contribution</span><strong>{item.quantity} units</strong><span>Your decision: <Status value={item.mine}/></span></div>
      {item.mine === "Pending" && item.status === "Pending approval" && <div className="form-actions"><Button onClick={() => action(`/proposals/${item.id}/status`, {status:"Accepted"}, "Participation accepted.")}>Accept participation</Button><Button secondary onClick={() => action(`/proposals/${item.id}/status`, {status:"Rejected"}, "Participation declined; capacity will be recalculated.")}>Reject</Button><Button secondary onClick={() => action(`/proposals/${item.id}/status`, {status:"Needs revision"}, "Revision requested.")}>Request revision</Button></div>}
    </>}
  </article>)}</div>;
}

function QuoteEditor({ quote, onSave }) {
  const [f,setF]=useState({packaging_per_unit:quote.packaging_per_unit ?? 2,transport_total:quote.transport_total ?? quote.transport ?? 1500,margin_percent:quote.margin_percent ?? 15});
  return <details className="revision"><summary>Adjust quotation assumptions</summary><form onSubmit={e=>{e.preventDefault();onSave({packaging_per_unit:Number(f.packaging_per_unit),transport_total:Number(f.transport_total),margin_percent:Number(f.margin_percent)});}}><div className="form-grid">{[["packaging_per_unit","Packaging per unit (₹)"],["transport_total","Transport total (₹)"],["margin_percent","Target margin (%)"]].map(([k,label])=><label key={k}>{label}<input type="number" min="0" step="any" value={f[k]} onChange={e=>setF(v=>({...v,[k]:e.target.value}))}/></label>)}</div><p className="muted">Production cost is based on the entrepreneur allocation and profile costs. These inputs adjust the proposal estimate; they are not supplier quotations.</p><Button>Recalculate proposal quotation</Button></form></details>;
}

function RevisionForm({ item, onSave }) {
  const [f, setF] = useState({text:`Revised requirement for ${item.requirement.product}`, product:item.requirement.product, quantity:item.requirement.quantity, days:item.requirement.days, location:item.requirement.location || "", specifications:item.requirement.specifications || ""});
  return <form onSubmit={e => {e.preventDefault(); onSave({...f,quantity:Number(f.quantity),days:Number(f.days)});}}><div className="form-grid">{Object.keys(f).map(k => <label key={k}>{k}<input required type={k === "quantity" || k === "days" ? "number" : "text"} value={f[k]} onChange={e => setF(v => ({...v,[k]:e.target.value}))}/></label>)}</div><Button>Submit revised requirement</Button></form>;
}

function BusinessProfile() {
  const [f, setF] = useState({name:"",location:"",product:"cotton bag",daily_capacity:20,free_capacity:100,material_units:100,working_days:6,unit_cost:35,available:true});
  const [msg,setMsg]=useState(""); const [error,setError]=useState("");
  useEffect(()=>{api("/profile").then(x=>{if(x)setF(x)}).catch(e=>setError(e.message));},[]);
  const save=async e=>{e.preventDefault();try{await api("/profile","PUT",{...f,daily_capacity:Number(f.daily_capacity),free_capacity:Number(f.free_capacity),material_units:Number(f.material_units),working_days:Number(f.working_days),unit_cost:Number(f.unit_cost)});setMsg("Business capacity profile saved.");setError("");}catch(x){setError(x.message)}};
  return <Panel title="Business and capacity profile" subtitle="Keep production, product and cost information current so matching is meaningful."><form onSubmit={save}><div className="form-grid">{[["name","Business name"],["location","Location"],["product","Main product / product category"],["daily_capacity","Daily production capacity"],["free_capacity","Available capacity"],["material_units","Material stock (units)"],["working_days","Working days per week"],["unit_cost","Base production cost per unit (₹)"]].map(([k,l])=><label key={k}>{l}<input required type={ ["daily_capacity","free_capacity","material_units","working_days","unit_cost"].includes(k) ? "number":"text"} min="0" step="any" value={f[k] ?? ""} onChange={e=>setF(v=>({...v,[k]:e.target.value}))}/></label>)}</div><label className="check"><input type="checkbox" checked={!!f.available} onChange={e=>setF(v=>({...v,available:e.target.checked}))}/> Available for new collaborations</label><Button>Save business profile</Button></form><Notice>{msg}</Notice><Notice tone="error">{error}</Notice></Panel>;
}

function AccountProfile() {
  const [f,setF]=useState({organisation:"",location:"",phone:"",category:"",description:""}); const [msg,setMsg]=useState(""); const [error,setError]=useState("");
  useEffect(()=>{api("/account-profile").then(setF).catch(e=>setError(e.message));},[]);
  const save=async e=>{e.preventDefault();try{await api("/account-profile","PUT",f);setMsg("Account profile saved.");setError("");}catch(x){setError(x.message)}};
  return <Panel title="Organisation profile" subtitle="Add context that helps other network members understand your organisation."><form onSubmit={save}><div className="form-grid">{[["organisation","Organisation / business name"],["location","Location"],["phone","Contact phone"],["category","Business category / partner service"]].map(([k,l])=><label key={k}>{l}<input value={f[k]||""} onChange={e=>setF(v=>({...v,[k]:e.target.value}))}/></label>)}</div><label>About your organisation<textarea rows="4" value={f.description||""} onChange={e=>setF(v=>({...v,description:e.target.value}))}/></label><Button>Save profile</Button></form><Notice>{msg}</Notice><Notice tone="error">{error}</Notice></Panel>;
}

function Sourcing({ user }) {
  const [f,setF]=useState({product:"cotton fabric",quantity:500,location:"Madurai"}); const [result,setResult]=useState(null);const [error,setError]=useState("");
  async function search(e){e.preventDefault();try{setResult(await api("/intelligence/sourcing","POST",{...f,quantity:Number(f.quantity)}));setError("");}catch(x){setError(x.message)}}
  return <div className="stack"><Panel title="Smart sourcing assistant" subtitle="Find partner-entered material listings that match a product need."><form onSubmit={search}><div className="form-grid"><label>Material / product<input value={f.product} onChange={e=>setF(v=>({...v,product:e.target.value}))}/></label><label>Required quantity<input type="number" min="1" value={f.quantity} onChange={e=>setF(v=>({...v,quantity:e.target.value}))}/></label><label>Preferred location<input value={f.location} onChange={e=>setF(v=>({...v,location:e.target.value}))}/></label></div><Button>Find suppliers</Button></form><Notice tone="error">{error}</Notice></Panel>
    {result&&<Panel title="Sourcing recommendations" subtitle={result.analysis_source}><p>{result.summary}</p>{result.recommendations?.map((x,i)=><p className="insight-line" key={i}>{x}</p>)}{result.cautions?.map((x,i)=><Notice key={i} tone="warning">{x}</Notice>)}
      {result.matches?.length>0&&<div className="table-wrap"><table><thead><tr><th>Partner</th><th>Listing</th><th>Location</th><th>Price</th><th>Available</th><th>Status</th></tr></thead><tbody>{result.matches.map(x=><tr key={x.id}><td>{x.partner}</td><td>{x.item}</td><td>{x.location}</td><td>{money(x.price)}</td><td>{x.available_quantity}</td><td>{x.availability}</td></tr>)}</tbody></table></div>}</Panel>}
    </div>;
}

function Listings({ user }) {
  const [items,setItems]=useState([]),[filter,setFilter]=useState(""),[msg,setMsg]=useState(""),[error,setError]=useState("");
  const [f,setF]=useState({kind:"material",item:"",location:"Madurai",price:"",quantity:""});
  const [csvText,setCsvText]=useState("kind,item,location,price,quantity\nmaterial,Cotton fabric,Madurai,85,400");
  const load=()=>api("/listings").then(setItems).catch(e=>setError(e.message)); useEffect(()=>{load()},[]);
  const importCsv=async()=>{try{const r=await api("/market/prices/import-csv","POST",{csv_text:csvText});setMsg(r.message);setError("");load()}catch(e){setError(e.message)}};
  const add=async e=>{e.preventDefault();try{await api(f.id?`/listings/${f.id}`:"/listings",f.id?"PUT":"POST",{kind:f.kind,item:f.item,location:f.location,price:Number(f.price),quantity:Number(f.quantity)});setF({kind:"material",item:"",location:"Madurai",price:"",quantity:""});setMsg("Listing saved and a price snapshot recorded.");load();}catch(x){setError(x.message)}};
  const visible=items.filter(x=>x.item.toLowerCase().includes(filter.toLowerCase()));
  return <div className="stack">{user.role==="partner"&&<Panel title={f.id?"Edit fulfilment listing":"Publish a fulfilment listing"} subtitle="Keep the available quantity and asking price current."><form onSubmit={add}><div className="form-grid"><label>Type<select value={f.kind} onChange={e=>setF(v=>({...v,kind:e.target.value}))}><option value="material">Raw material</option><option value="logistics">Logistics / service</option></select></label><label>Item or service<input required value={f.item} onChange={e=>setF(v=>({...v,item:e.target.value}))}/></label><label>Location<input required value={f.location} onChange={e=>setF(v=>({...v,location:e.target.value}))}/></label><label>Price (₹)<input required type="number" min="0.01" step="any" value={f.price} onChange={e=>setF(v=>({...v,price:e.target.value}))}/></label><label>Available quantity<input required type="number" min="0" value={f.quantity} onChange={e=>setF(v=>({...v,quantity:e.target.value}))}/></label></div><div className="form-actions"><Button>{f.id?"Save changes":"Publish listing"}</Button>{f.id&&<Button secondary type="button" onClick={()=>setF({kind:"material",item:"",location:"Madurai",price:"",quantity:""})}>Cancel edit</Button>}</div></form><details className="revision"><summary>Import partner listings from CSV</summary><p className="muted">Required headers: kind,item,location,price,quantity. kind must be material or logistics.</p><textarea rows="4" value={csvText} onChange={e=>setCsvText(e.target.value)}/><Button type="button" onClick={importCsv}>Import CSV rows</Button></details><Notice>{msg}</Notice><Notice tone="error">{error}</Notice></Panel>}
    <Panel title="Supplier and partner listings" subtitle="Partner-entered prices and quantities; reconfirm before purchasing."><label>Filter listings<input value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Search material or service"/></label>{visible.length?<div className="table-wrap"><table><thead><tr><th>Item</th><th>Type</th><th>Partner</th><th>Location</th><th>Price</th><th>Available</th>{user.role==="partner"&&<th>Action</th>}</tr></thead><tbody>{visible.map(x=><tr key={x.id}><td>{x.item}</td><td>{x.kind}</td><td>{x.partner_name}</td><td>{x.location}</td><td>{money(x.price)}</td><td>{x.quantity}</td>{user.role==="partner"&&<td>{x.mine&&<button className="mini-button" onClick={()=>setF({id:x.id,kind:x.kind,item:x.item,location:x.location,price:x.price,quantity:x.quantity})}>Edit</button>}</td>}</tr>)}</tbody></table></div>:<p className="empty">No matching listings yet.</p>}</Panel></div>;
}

function Pricing() {
  const [f,setF]=useState({quantity:500,material:18,manufacturing:6,labour:9,packaging:2,transport:1500,other:0,margin:15}); const [result,setResult]=useState(null);const [error,setError]=useState("");
  async function calculate(e){e.preventDefault();try{setResult(await api("/pricing","POST",Object.fromEntries(Object.entries(f).map(([k,v])=>[k,Number(v)]))));setError("");}catch(x){setError(x.message)}}
  return <div className="stack"><Panel title="Smart pricing advisor" subtitle="Deterministic calculation from the costs you enter; no live market price is assumed."><form onSubmit={calculate}><div className="form-grid">{Object.keys(f).map(k=><label key={k}>{({quantity:"Order quantity",material:"Material cost / unit (₹)",manufacturing:"Manufacturing / unit (₹)",labour:"Labour / unit (₹)",packaging:"Packaging / unit (₹)",transport:"Transport total (₹)",other:"Other total (₹)",margin:"Target margin (%)"})[k]}<input type="number" min="0" step="any" value={f[k]} onChange={e=>{setF(v=>({...v,[k]:e.target.value}));setResult(null)}} required/></label>)}</div><Button>Calculate quotation estimate</Button></form><Notice tone="error">{error}</Notice></Panel>
    {result&&<Panel title="Cost estimate"><div className="metrics"><Metric label="Total cost" value={money(result.total_cost)}/><Metric label="Suggested selling price" value={money(result.selling_price)}/><Metric label="Unit selling price" value={money(result.unit_selling_price)}/><Metric label="Estimated profit" value={money(result.profit)}/></div><div className="table-wrap"><table><thead><tr><th>Cost component</th><th>Calculated total</th></tr></thead><tbody>{Object.entries(result.breakdown).map(([k,v])=><tr key={k}><td>{k}</td><td>{money(v)}</td></tr>)}</tbody></table></div><p className="muted">{result.assumptions}</p></Panel>}
    </div>;
}

function MarketInsights() {
  const [query,setQuery]=useState("cotton");const [location,setLocation]=useState("Madurai");const [result,setResult]=useState(null);const [history,setHistory]=useState([]);const [error,setError]=useState("");
  async function analyse(e){e.preventDefault();try{const [r,h]=await Promise.all([api("/intelligence/market-analysis","POST",{query,location}),api("/market/price-history?q="+encodeURIComponent(query))]);setResult(r);setHistory(h.records||[]);setError("")}catch(x){setError(x.message)}}
  return <div className="stack"><Panel title="Market and competitor intelligence" subtitle="Analysis is grounded only in partner-entered supplier listings stored in SAJHA."><form onSubmit={analyse}><div className="form-grid"><label>Product / material<input value={query} onChange={e=>setQuery(e.target.value)}/></label><label>Location<input value={location} onChange={e=>setLocation(e.target.value)}/></label></div><Button>Analyse available market records</Button></form><Notice tone="error">{error}</Notice></Panel>
    {result&&<><Panel title="Market summary" subtitle={result.analysis_source}><p>{result.summary}</p><div className="metrics"><Metric label="Matching records" value={result.statistics.record_count}/><Metric label="Lowest recorded price" value={money(result.statistics.minimum_price)}/><Metric label="Average recorded price" value={money(result.statistics.average_price)}/><Metric label="Highest recorded price" value={money(result.statistics.maximum_price)}/></div><p className="muted">{result.data_quality}. {result.llm_fallback_reason||""}</p></Panel><Panel title="Observations and opportunities"><div className="insight-columns"><div><h3>Observations</h3>{result.observations?.map((x,i)=><p className="insight-line" key={i}>{x}</p>)}</div><div><h3>Opportunities</h3>{result.opportunities?.map((x,i)=><p className="insight-line" key={i}>{x}</p>)}</div><div><h3>Risks</h3>{result.risks?.map((x,i)=><p className="insight-line" key={i}>{x}</p>)}</div></div></Panel><Panel title="Recorded price snapshots" subtitle="Snapshots are captured when partner listings are created or updated.">{history.length?<div className="table-wrap"><table><thead><tr><th>Date</th><th>Item</th><th>Location</th><th>Price</th><th>Quantity</th></tr></thead><tbody>{history.map(x=><tr key={x.id}><td>{new Date(x.recorded_at).toLocaleDateString()}</td><td>{x.item}</td><td>{x.location}</td><td>{money(x.price)}</td><td>{x.quantity}</td></tr>)}</tbody></table></div>:<p className="empty">No history snapshots for this search yet.</p>}</Panel></>}
  </div>;
}

function Opportunities() {
  const [items,setItems]=useState([]),[error,setError]=useState(""); useEffect(()=>{api("/opportunities").then(setItems).catch(e=>setError(e.message));},[]);
  return <Panel title="Opportunity Radar" subtitle="Open buyer requirements matched against your available product and capacity."><Notice tone="error">{error}</Notice>{items.length?<div className="opportunity-list">{items.map(x=><article className="opportunity" key={x.id}><div><p className="eyebrow">REQUIREMENT #{x.id}</p><h3>{x.quantity} × {x.product}</h3><p>{x.days} days · {x.location||"Location not specified"}</p><p className="muted">{x.why}</p></div><div><strong>{x.capacity}</strong><small>Your available capacity</small><Status value={x.status}/></div></article>)}</div>:<p className="empty">No current requirements match your saved product and available capacity.</p>}</Panel>;
}

function PartnerRequests() {
  const [items,setItems]=useState([]),[error,setError]=useState(""),[message,setMessage]=useState("");
  const load=()=>api("/partner-requests").then(setItems).catch(e=>setError(e.message)); useEffect(()=>{load()},[]);
  async function answer(id,accept){try{const r=await api(`/partner-requests/${id}`,"PUT",{accept});setMessage(`Request ${r.status.toLowerCase()}.`);load();}catch(e){setError(e.message)}}
  return <Panel title="Sourcing and fulfilment requests" subtitle="Respond to requests related to your published listings."><Notice>{message}</Notice><Notice tone="error">{error}</Notice>{items.length?<div className="request-list">{items.map(x=><article className="request" key={x.id}><div><strong>{x.item}</strong><p>Proposal #{x.proposal} · {x.units} × {x.product} · {x.days} days</p><small>Your listing: {money(x.listing_price)} · available {x.available_quantity}</small></div><div><Status value={x.status}/>{x.status==="Pending"&&<div className="form-actions"><Button onClick={()=>answer(x.id,true)}>Accept</Button><Button secondary onClick={()=>answer(x.id,false)}>Decline</Button></div>}</div></article>)}</div>:<p className="empty">No relevant partner requests. Publish accurate listings to receive matching requests.</p>}</Panel>;
}

function Orders({ user }) {
  const [items,setItems]=useState([]),[error,setError]=useState(""),[message,setMessage]=useState("");
  const load=()=>api("/orders").then(setItems).catch(e=>setError(e.message)); useEffect(()=>{load()},[]);
  async function update(id,status){try{await api(`/orders/${id}/status`,"PUT",{status});setMessage(`Order #${id} updated to ${status}.`);load();}catch(e){setError(e.message)}}
  return <Panel title="Order tracking" subtitle="Track orders confirmed through the collective proposal workflow."><Notice>{message}</Notice><Notice tone="error">{error}</Notice>{items.length?<div className="request-list">{items.map(x=><article className="request" key={x.id}><div><p className="eyebrow">ORDER #{x.id} · PROPOSAL #{x.proposal_id}</p><h3>{x.quantity} × {x.product}</h3><p>Buyer: {x.buyer} · Delivery target: {x.days} days</p></div><div><Status value={x.status}/><div className="form-actions"><select aria-label="Update order status" value={x.status} onChange={e=>update(x.id,e.target.value)}><option value={x.status}>{x.status}</option>{(user.role==="buyer"?["Cancelled","Delivered"]:user.role==="partner"?["Dispatched"]:["In production","Ready for dispatch"]).filter(v=>v!==x.status).map(v=><option key={v}>{v}</option>)}</select></div></div></article>)}</div>:<p className="empty">Confirmed orders will appear here.</p>}</Panel>;
}

function App() {
  const [session,setSession]=useState(readSession);const [tab,setTab]=useState("Overview");const [refresh,setRefresh]=useState(0);
  if(!session)return <Auth onLogin={setSession}/>;
  const role=session.user.role;
  const nav=role==="buyer"?["Overview","New requirement","Proposals","Orders","Production","Shipments","Directory","Catalogue","Insights","Market intelligence","Account","Sourcing","Profile"]:role==="entrepreneur"?["Overview","Inventory","Purchasing","Production","Shipments","Directory","Catalogue","Insights","Account","Opportunities","Proposals","Orders","Business profile","Pricing advisor","Market intelligence","Sourcing"]:["Overview","Partner requests","Quote requests","Listings","Orders","Account","Market intelligence","Profile"];
  const logout=()=>{sessionStorage.removeItem("sajha-session");setSession(null);setTab("Overview")};
  let view;
  if (session.user.role === "admin") return <Admin api={api} logout={logout}/>;
  switch(tab){
    case "Shipments": view=<Shipments api={api} role={session.user.role}/>; break;
    case "Catalogue": view=<Catalogue api={api} role={session.user.role}/>; break;
    case "Insights": view=<Insights api={api}/>; break;
    case "Directory": view=<Directory api={api}/>; break;
    case "Production": view=<Production api={api} role={session.user.role}/>; break;
    case "Account": view=<Account api={api}/>; break;
    case "Purchasing": case "Quote requests": view=<Procurement api={api} role={session.user.role}/>; break;
    case "Inventory": view=<Inventory api={api}/>; break;
    case "Overview": view=<Dashboard user={session.user}/>; break;
    case "New requirement": view=<RequirementBuilder onComplete={()=>setRefresh(v=>v+1)}/>; break;
    case "Proposals": view=<Proposals user={session.user} refreshKey={refresh}/>; break;
    case "Orders": view=<Orders user={session.user}/>; break;
    case "Business profile": view=<BusinessProfile/>; break;
    case "Profile": view=<AccountProfile/>; break;
    case "Opportunities": view=<Opportunities/>; break;
    case "Partner requests": view=<PartnerRequests/>; break;
    case "Listings": view=<Listings user={session.user}/>; break;
    case "Pricing advisor": view=<Pricing/>; break;
    case "Market intelligence": view=<MarketInsights/>; break;
    case "Sourcing": view=<Sourcing user={session.user}/>; break;
    default: view=<Dashboard user={session.user}/>;
  }
  return <div className="app-shell">
    <aside className="sidebar"><div className="brand-mark">SAJHA <span>AI</span></div><p className="side-caption">COLLECTIVE COMMERCE</p><nav className="side-nav">{nav.map(item=><button key={item} className={tab===item?"active":""} onClick={()=>setTab(item)}><span className="nav-icon">{({Overview:"⌂","New requirement":"＋",Proposals:"▤",Orders:"▣",Opportunities:"✧","Business profile":"◉",Profile:"◌","Partner requests":"⇄",Listings:"☷","Pricing advisor":"₹","Market intelligence":"⌁",Sourcing:"⌕"})[item]}</span>{item}</button>)}</nav><div className="sidebar-bottom"><div className="user-avatar">{session.user.name.slice(0,1).toUpperCase()}</div><div><strong>{session.user.name}</strong><small>{role}</small></div><button className="logout" onClick={logout}>↗</button></div></aside>
    <main className="main-area"><header className="topbar"><div><p className="eyebrow">SAJHA NETWORK</p><strong>{tab}</strong></div><div className="topbar-right"><span className="online-dot"/>Workspace active<button className="top-logout" onClick={logout}>Sign out</button></div></header><div className="page-content">{view}</div><footer>SAJHA AI · Shared capabilities for collective opportunity <span>Prototype · Sample data may be illustrative</span></footer></main>
  </div>;
}

createRoot(document.getElementById("root")).render(<App/>);
