import { Fragment, useCallback, useEffect, useState } from "react";
import { api, savedCode, type RecruiterCode, type RecruiterCodeDetail } from "../api";

const ADMIN_KEY = "talent-match:admin-code";
const store = {
  get: () => {
    try {
      return sessionStorage.getItem(ADMIN_KEY) ?? "";
    } catch {
      return "";
    }
  },
  set: (v: string) => {
    try {
      sessionStorage.setItem(ADMIN_KEY, v);
    } catch {
      /* storage unavailable */
    }
  },
  clear: () => {
    try {
      sessionStorage.removeItem(ADMIN_KEY);
    } catch {
      /* storage unavailable */
    }
  },
};

export default function AdminPage() {
  const [code, setCode] = useState(store.get());
  const [admin, setAdmin] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  // silent: an automatic attempt with a remembered code; don't show its error
  const unlock = useCallback(async (candidate: string, silent = false) => {
    setChecking(true);
    setError(null);
    try {
      await api.admin.check(candidate.trim());
      store.set(candidate.trim());
      setAdmin(candidate.trim());
    } catch (e) {
      store.clear();
      if (!silent) setError((e as Error).message);
    } finally {
      setChecking(false);
    }
  }, []);

  // Try a remembered admin code, or the access code entered elsewhere on the
  // site in this tab (it may be the admin's)
  useEffect(() => {
    const remembered = store.get() || savedCode.get();
    if (remembered) unlock(remembered, true);
  }, [unlock]);

  if (admin) return <CodeManager admin={admin} onSignOut={() => (store.clear(), setAdmin(null), setCode(""))} />;

  return (
    <form
      className="card stack"
      style={{ maxWidth: 520 }}
      onSubmit={(e) => {
        e.preventDefault();
        unlock(code);
      }}
    >
      <div>
        <div className="eyebrow">Admin</div>
        <h1 style={{ fontSize: "1.6rem" }}>Recruiter codes</h1>
        <p className="muted" style={{ margin: 0 }}>
          Enter the admin access code to create and track recruiter codes.
        </p>
      </div>
      <div className="stack" style={{ gap: 6 }}>
        <label htmlFor="admin-code">Admin code</label>
        <input id="admin-code" type="password" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} required />
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <div>
        <button className="btn btn-primary" disabled={checking || !code.trim()}>
          {checking ? "Checking…" : "Open"}
        </button>
      </div>
    </form>
  );
}

function CodeManager({ admin, onSignOut }: { admin: string; onSignOut: () => void }) {
  const [codes, setCodes] = useState<RecruiterCode[] | null>(null);
  const [persistent, setPersistent] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [created, setCreated] = useState<RecruiterCode | null>(null);

  const refresh = useCallback(() => {
    api.admin
      .list(admin)
      .then((r) => {
        setCodes(r.codes);
        setPersistent(r.persistent);
      })
      .catch((e) => setError(e.message));
  }, [admin]);

  useEffect(refresh, [refresh]);

  const toggle = async (c: RecruiterCode) => {
    try {
      await api.admin.update(admin, c.id, { active: !c.active });
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const remove = async (c: RecruiterCode) => {
    if (!window.confirm(`Delete the code for “${c.note}” and its usage history? This can't be undone.`)) return;
    try {
      await api.admin.remove(admin, c.id);
      if (openId === c.id) setOpenId(null);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const totals = (codes ?? []).reduce(
    (t, c) => ({ visits: t.visits + c.visits, used: t.used + (c.uses > 0 ? 1 : 0) }),
    { visits: 0, used: 0 },
  );

  return (
    <div className="stack" style={{ gap: 24 }}>
      <div className="section-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="eyebrow">Admin</div>
          <h1 style={{ marginBottom: 0 }}>Recruiter codes</h1>
        </div>
        <div className="row">
          <button type="button" className="btn btn-secondary" onClick={refresh}>
            Refresh
          </button>
          <button type="button" className="btn btn-ghost" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>

      {!persistent && (
        <div className="alert alert-warn">
          Codes are kept in memory only and will be lost when the server restarts. Set <code>DATA_DIR</code> to keep
          them.
        </div>
      )}
      {error && <div className="alert alert-error">{error}</div>}

      <CreateCode admin={admin} onCreated={(c) => (setCreated(c), refresh())} />
      {created && <NewCodeNotice code={created} onDismiss={() => setCreated(null)} />}

      {codes && (
        <div className="stats">
          <div className="stat">
            <div className="stat-label">Codes</div>
            <div className="stat-value">{codes.length}</div>
          </div>
          <div className="stat">
            <div className="stat-label">Used at least once</div>
            <div className="stat-value">{totals.used}</div>
          </div>
          <div className="stat">
            <div className="stat-label">Visits</div>
            <div className="stat-value">{totals.visits}</div>
          </div>
        </div>
      )}

      {codes && codes.length === 0 && <div className="alert alert-info">No recruiter codes yet. Create one above.</div>}

      {codes && codes.length > 0 && (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table className="table admin-table">
              <thead>
                <tr>
                  <th>Note</th>
                  <th>Code</th>
                  <th>Visits</th>
                  <th className="hide-sm">Screenings</th>
                  <th className="hide-sm">Builds</th>
                  <th>Last used</th>
                  <th className="hide-sm">Last IP</th>
                  <th>Status</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {codes.map((c) => (
                  <Fragment key={c.id}>
                    <tr className={c.active ? "" : "inactive"}>
                      <td>
                        <button type="button" className="link-button" onClick={() => setOpenId(openId === c.id ? null : c.id)}>
                          {c.note}
                        </button>
                        <div className="file">created {formatDate(c.created)}</div>
                      </td>
                      <td>
                        <code>{c.code}</code>
                        <div className="row" style={{ gap: 4, marginTop: 4 }}>
                          <CopyButton text={c.code} label="Copy" />
                          <CopyButton text={inviteLink(c.code)} label="Copy link" />
                        </div>
                      </td>
                      <td className="num">{c.visits}</td>
                      <td className="num hide-sm">{c.screenings}</td>
                      <td className="num hide-sm">{c.builds}</td>
                      <td title={c.last_used ? formatDate(c.last_used) : undefined}>
                        {c.last_used ? timeAgo(c.last_used) : <span className="muted">Never</span>}
                      </td>
                      <td className="hide-sm">
                        <code>{c.last_ip ?? "—"}</code>
                        {c.distinct_ips > 1 && <div className="file">{c.distinct_ips} IPs</div>}
                      </td>
                      <td>
                        <button type="button" className={`badge ${c.active ? "badge-yes" : "badge-no"} badge-button`} onClick={() => toggle(c)}>
                          {c.active ? "Active" : "Disabled"}
                        </button>
                      </td>
                      <td>
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => remove(c)} aria-label={`Delete code for ${c.note}`}>
                          Delete
                        </button>
                      </td>
                    </tr>
                    {openId === c.id && (
                      <tr className="detail">
                        <td colSpan={9}>
                          <CodeDetail admin={admin} id={c.id} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <p className="small muted">
        A visit is counted when a code is entered or an invite link is opened; repeat visits from the same IP within 30
        minutes count once. IP addresses can belong to an office, VPN or mobile network, so treat them as a hint.
      </p>
    </div>
  );
}

function CreateCode({ admin, onCreated }: { admin: string; onCreated: (c: RecruiterCode) => void }) {
  const [note, setNote] = useState("");
  const [custom, setCustom] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const made = await api.admin.create(admin, { note: note.trim(), code: custom.trim() || undefined });
      setNote("");
      setCustom("");
      onCreated(made);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card stack" style={{ gap: 12 }} onSubmit={submit}>
      <h3 style={{ margin: 0 }}>New recruiter code</h3>
      <div className="create-grid">
        <div className="stack" style={{ gap: 6 }}>
          <label htmlFor="note">Note</label>
          <input id="note" type="text" maxLength={200} placeholder="Jane Doe, Acme Corp (sent Nov 21)" value={note} onChange={(e) => setNote(e.target.value)} required />
        </div>
        <div className="stack" style={{ gap: 6 }}>
          <label htmlFor="custom">
            Code <span className="muted small">(optional)</span>
          </label>
          <input id="custom" type="text" maxLength={64} placeholder="Leave empty to generate one" value={custom} onChange={(e) => setCustom(e.target.value)} />
        </div>
        <button className="btn btn-primary" disabled={busy || !note.trim()}>
          {busy ? "Creating…" : "Create code"}
        </button>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
    </form>
  );
}

function NewCodeNotice({ code, onDismiss }: { code: RecruiterCode; onDismiss: () => void }) {
  return (
    <div className="alert alert-info stack" style={{ gap: 8 }}>
      <div>
        Created <code>{code.code}</code> for <strong>{code.note}</strong>. Send them the invite link: it opens the site and
        records the visit, even if they only look at the demo.
      </div>
      <div className="row">
        <code className="invite-link">{inviteLink(code.code)}</code>
        <CopyButton text={inviteLink(code.code)} label="Copy link" primary />
        <button type="button" className="btn btn-ghost btn-sm" onClick={onDismiss}>
          Dismiss
        </button>
      </div>
    </div>
  );
}

function CodeDetail({ admin, id }: { admin: string; id: number }) {
  const [detail, setDetail] = useState<RecruiterCodeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.admin.get(admin, id).then(setDetail).catch((e) => setError(e.message));
  }, [admin, id]);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!detail) return <div className="skeleton" style={{ height: 80 }} />;
  if (!detail.events.length) return <p className="muted" style={{ margin: "8px 0" }}>Not used yet.</p>;

  return (
    <div className="admin-detail">
      <div>
        <h4>IP addresses</h4>
        <table className="table compact">
          <tbody>
            {detail.ips.map((ip) => (
              <tr key={ip.ip ?? "unknown"}>
                <td>
                  <code>{ip.ip ?? "unknown"}</code>
                </td>
                <td className="num">{ip.uses}×</td>
                <td className="small muted">last {timeAgo(ip.last_seen)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <h4>Activity{detail.events.length >= 200 ? " (latest 200)" : ""}</h4>
        <table className="table compact">
          <tbody>
            {detail.events.map((e, i) => (
              <tr key={i}>
                <td className="small" style={{ whiteSpace: "nowrap" }}>
                  {formatDate(e.at)}
                </td>
                <td>
                  <span className={`chip${e.event === "visit" ? "" : " chip-good"}`}>{e.event}</span>
                </td>
                <td>
                  <code>{e.ip ?? "—"}</code>
                </td>
                <td className="small muted ua">{browserName(e.user_agent)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function CopyButton({ text, label, primary }: { text: string; label: string; primary?: boolean }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={`btn btn-sm ${primary ? "btn-primary" : "btn-secondary"}`}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          window.prompt("Copy this:", text);
        }
      }}
    >
      {copied ? "Copied" : label}
    </button>
  );
}

// ----------------------------------------------------------------- helpers
function inviteLink(code: string) {
  return `${window.location.origin}/?code=${encodeURIComponent(code)}`;
}

function formatDate(unixSeconds: number) {
  return new Date(unixSeconds * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function timeAgo(unixSeconds: number) {
  const s = Math.max(0, Date.now() / 1000 - unixSeconds);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)} d ago`;
  return formatDate(unixSeconds);
}

function browserName(ua: string | null) {
  if (!ua) return "—";
  const browser = /Edg\//.test(ua)
    ? "Edge"
    : /OPR\//.test(ua)
      ? "Opera"
      : /Chrome\//.test(ua)
        ? "Chrome"
        : /Firefox\//.test(ua)
          ? "Firefox"
          : /Safari\//.test(ua)
            ? "Safari"
            : "Other";
  const os = /iPhone|iPad/.test(ua)
    ? "iOS"
    : /Android/.test(ua)
      ? "Android"
      : /Mac OS X/.test(ua)
        ? "macOS"
        : /Windows/.test(ua)
          ? "Windows"
          : /Linux/.test(ua)
            ? "Linux"
            : "";
  return os ? `${browser} · ${os}` : browser;
}
