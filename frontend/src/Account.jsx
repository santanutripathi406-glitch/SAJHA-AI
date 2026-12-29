import { useState } from "react";

export default function Account({ api }) {
  const [note, setNote] = useState(""), [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const theme = () => { const t = dark ? "light" : "dark"; document.documentElement.dataset.theme = t; try { localStorage.setItem("sajha-theme", t); } catch {} setDark(!dark); };
  const change = e => { e.preventDefault(); const form = e.target, f = new FormData(form);
    api("/account/password", "POST", { current: f.get("current"), new: f.get("new") })
      .then(() => { form.reset(); setNote("Password changed"); }).catch(x => setNote(x.message)); };
  return <section className="panel"><h2>Account</h2><button onClick={theme}>Use {dark ? "light" : "dark"} theme</button>
    <h3>Change password</h3><form onSubmit={change}>
      <label>Current password<input name="current" type="password" required /></label>
      <label>New password<input name="new" type="password" minLength="8" required /></label><button>Change</button></form>
    {note && <p role="status">{note}</p>}</section>;
}
