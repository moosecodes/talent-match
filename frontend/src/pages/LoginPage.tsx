import { Link, useNavigate, useSearchParams } from "react-router";
import { useAuth } from "../auth";
import LoginForm from "../components/LoginForm";

export default function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next")?.startsWith("/") ? params.get("next")! : null;

  if (auth.status === "checking") return null;

  if (auth.status === "in") {
    return (
      <div className="card stack" style={{ maxWidth: 520 }}>
        <div>
          <div className="eyebrow">{auth.admin ? "Admin" : "Logged in"}</div>
          <h1 style={{ fontSize: "1.6rem" }}>You're logged in</h1>
          <p className="muted" style={{ margin: 0 }}>
            Live screening and Build Resume are unlocked on this browser.
          </p>
        </div>
        <div className="row">
          <Link to="/screen" className="btn btn-primary">
            Screen resumes
          </Link>
          <Link to="/build" className="btn btn-secondary">
            Build Resume
          </Link>
          {auth.admin && (
            <Link to="/admin" className="btn btn-secondary">
              Admin
            </Link>
          )}
          <button type="button" className="btn btn-ghost" onClick={auth.logout}>
            Log out
          </button>
        </div>
      </div>
    );
  }

  return (
    <LoginForm
      intro={
        <>
          Access codes unlock live screening and Build Resume. No code? The <Link to="/demo">demo</Link> and the{" "}
          <Link to="/build">Build Resume examples</Link> are open to everyone.
        </>
      }
      onSuccess={() => navigate(next ?? "/")}
    />
  );
}
