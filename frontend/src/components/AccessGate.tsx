import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, savedCode, type AppConfig } from "../api";

interface Props {
  feature: string; // e.g. "Live screening"
  children: (config: AppConfig, code: string) => React.ReactNode;
  locked?: React.ReactNode; // shown under the code form, e.g. examples
}

// Loads the config, then asks for the access code (remembered for this tab)
// before showing features that call the paid model API.
export default function AccessGate({ feature, children, locked }: Props) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [code, setCode] = useState(savedCode.get());
  const [unlocked, setUnlocked] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .config()
      .then(setConfig)
      .catch((e) => setError(e.message));
  }, []);

  // Re-validate a code remembered from earlier in this tab
  useEffect(() => {
    const remembered = savedCode.get();
    if (!remembered || !config?.live_enabled) return;
    api
      .checkCode(remembered)
      .then(() => setUnlocked(true))
      .catch(() => savedCode.clear());
  }, [config?.live_enabled]);

  if (!config)
    return error ? <div className="alert alert-error">{error}</div> : null;

  if (!config.live_enabled) {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>{feature} is off</h1>
        <p className="muted">
          This deployment only shows pre-computed results.
        </p>
        <Link to="/demo" className="btn btn-primary">
          See the demo
        </Link>
      </div>
    );
  }

  if (!unlocked) {
    const submit = async (e: React.FormEvent) => {
      e.preventDefault();
      setChecking(true);
      setError(null);
      try {
        await api.checkCode(code);
        savedCode.set(code.trim());
        setUnlocked(true);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setChecking(false);
      }
    };
    return (
      <div className="stack" style={{ gap: 40 }}>
        <form
          className="card stack"
          style={{ maxWidth: 520 }}
          onSubmit={submit}
        >
          <div>
            <div className="eyebrow">{feature}</div>
            <h1 style={{ fontSize: "1.6rem" }}>Enter your access code</h1>
            <p className="muted" style={{ margin: 0 }}>
              {feature} calls a paid model API, so it needs an access code. If
              you don't have one, the <Link to="/demo">demo</Link> shows real
              results for sample data.
            </p>
            <p className="small muted" style={{ margin: "8px 0 0" }}>
              Codes are personal. Each use is recorded with the time and IP address.
            </p>
          </div>
          <div className="stack" style={{ gap: 6 }}>
            <label htmlFor="code">Access code</label>
            <input
              id="code"
              type="password"
              autoComplete="off"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
            />
          </div>
          {error && <div className="alert alert-error">{error}</div>}
          <div>
            <button
              className="btn btn-primary"
              disabled={checking || !code.trim()}
            >
              {checking ? "Checking…" : "Continue"}
            </button>
          </div>
        </form>
        {locked}
      </div>
    );
  }

  return <>{children(config, savedCode.get() || code.trim())}</>;
}
