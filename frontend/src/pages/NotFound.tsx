import { Link } from "react-router";

export default function NotFound() {
  return (
    <div className="card" style={{ maxWidth: 560 }}>
      <h1 style={{ fontSize: "1.6rem" }}>Page not found</h1>
      <p className="muted">That page doesn't exist.</p>
      <Link to="/" className="btn btn-primary">
        Go home
      </Link>
    </div>
  );
}
