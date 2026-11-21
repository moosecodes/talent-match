import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, type AppConfig } from "../api";
import { useAuth } from "../auth";
import LoginForm from "./LoginForm";

interface Props {
  feature: string; // e.g. "Live screening"
  children: (config: AppConfig, code: string) => React.ReactNode;
  locked?: React.ReactNode; // shown under the login form, e.g. examples
}

// Shows a feature that calls the paid model API to logged-in users, and the
// login form to everyone else.
export default function AccessGate({ feature, children, locked }: Props) {
  const auth = useAuth();
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.config().then(setConfig).catch((e) => setError(e.message));
  }, []);

  if (!config) return error ? <div className="alert alert-error">{error}</div> : null;

  if (!config.live_enabled) {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>{feature} is off</h1>
        <p className="muted">This deployment only shows pre-computed results.</p>
        <Link to="/demo" className="btn btn-primary">
          See the demo
        </Link>
      </div>
    );
  }

  if (auth.status === "checking") return null;

  if (auth.status !== "in") {
    return (
      <div className="stack" style={{ gap: 40 }}>
        <LoginForm
          eyebrow={feature}
          intro={
            <>
              {feature} calls a paid model API, so it needs an access code. If you don't have one, the{" "}
              <Link to="/demo">demo</Link> shows real results for sample data.
            </>
          }
        />
        {locked}
      </div>
    );
  }

  return <>{children(config, auth.code)}</>;
}
