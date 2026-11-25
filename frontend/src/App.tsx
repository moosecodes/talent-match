import { useEffect, useState } from "react";
import { NavLink, Link, Route, Routes, useLocation, useNavigate } from "react-router";
import { api, type AppConfig } from "./api";
import { useAuth } from "./auth";
import Home from "./pages/Home";
import DemoPage from "./pages/DemoPage";
import ScreenPage from "./pages/ScreenPage";
import ScreeningPage from "./pages/ScreeningPage";
import BuildPage from "./pages/BuildPage";
import BuildResultPage from "./pages/BuildResultPage";
import ExamplePage from "./pages/ExamplePage";
import AdminPage from "./pages/AdminPage";
import LoginPage from "./pages/LoginPage";
import NotFound from "./pages/NotFound";

export default function App() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [config, setConfig] = useState<AppConfig | null>(null);
  useEffect(() => {
    api.config().then(setConfig).catch(() => setConfig(null));
  }, []);
  const versionInfo = config && `Talent Match v${config.version} · screening model ${config.model} · Build Resume writer ${config.builder_model}`;
  const logOut = () => {
    auth.logout();
    if (location.pathname === "/admin") navigate("/");
  };

  return (
    <>
      <header className="site-header">
        <div className="container">
          <Link to="/" className="brand" aria-label="Talent Match home">
            <img src="/favicon.svg" alt="" />
            <span>Talent Match</span>
          </Link>
          {config && (
            <span className="app-meta" title={versionInfo ?? undefined}>
              <span className="app-version">v{config.version}</span>
              <span className="app-model">{config.model}</span>
            </span>
          )}
          <nav className="nav" aria-label="Main">
            <NavLink to="/" end>
              Overview
            </NavLink>
            <NavLink to="/demo">Demo</NavLink>
            <NavLink to="/screen">Screen Resumes</NavLink>
            <NavLink to="/build">Build Resume</NavLink>
            {auth.admin && <NavLink to="/admin">Admin</NavLink>}
            {auth.status === "in" ? (
              <button type="button" className="nav-button" onClick={logOut}>
                Log Out
              </button>
            ) : (
              <NavLink to={location.pathname === "/" || location.pathname === "/login" ? "/login" : `/login?next=${encodeURIComponent(location.pathname)}`}>
                Log In
              </NavLink>
            )}
          </nav>
        </div>
      </header>

      <main>
        <div className="container">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/demo" element={<DemoPage />} />
            <Route path="/demo/:demoId" element={<DemoPage />} />
            <Route path="/screen" element={<ScreenPage />} />
            <Route path="/screenings/:jobId" element={<ScreeningPage />} />
            <Route path="/build" element={<BuildPage />} />
            <Route path="/builds/:buildId" element={<BuildResultPage />} />
            <Route path="/build/examples/:exampleId" element={<ExamplePage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </div>
      </main>

      <footer className="site-footer">
        <div className="container">
          <span>
            Built by Moosecodes · Started as a Johns Hopkins University Applied Generative AI project
          </span>
          <span>AI scores support human review. They are not hiring decisions.</span>
          <span>Access codes are personal: each use is recorded with the time and IP address.</span>
          {versionInfo && <span className="footer-version">{versionInfo}</span>}
        </div>
      </footer>
    </>
  );
}
