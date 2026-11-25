import { useState } from "react";
import { useAuth } from "../auth";

interface Props {
  eyebrow?: string;
  title?: string;
  intro?: React.ReactNode;
  onSuccess?: () => void;
}

export default function LoginForm({ eyebrow = "Log in", title = "Log in with your access code", intro, onSuccess }: Props) {
  const { login } = useAuth();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(code);
      onSuccess?.();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <form className="card stack" style={{ maxWidth: 520 }} onSubmit={submit}>
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1 style={{ fontSize: "1.6rem" }}>{title}</h1>
        {intro && (
          <p className="muted" style={{ margin: 0 }}>
            {intro}
          </p>
        )}
      </div>
      <div className="stack" style={{ gap: 6 }}>
        <label htmlFor="login-code">Access code</label>
        <input
          id="login-code"
          type="password"
          autoComplete="current-password"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          required
        />
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <div className="row" style={{ justifyContent: "space-between" }}>
        <button className="btn btn-primary" disabled={busy || !code.trim()}>
          {busy ? "Checking…" : "Log In"}
        </button>
        <span className="small muted">You stay logged in on this browser until you log out.</span>
      </div>
      <p className="small muted" style={{ margin: 0 }}>
        Codes are personal. Each use is recorded with the time and IP address.
      </p>
    </form>
  );
}
