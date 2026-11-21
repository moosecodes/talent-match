import { NavLink, Link, Route, Routes } from "react-router";
import Home from "./pages/Home";
import DemoPage from "./pages/DemoPage";
import ScreenPage from "./pages/ScreenPage";
import ScreeningPage from "./pages/ScreeningPage";
import BuildPage from "./pages/BuildPage";
import BuildResultPage from "./pages/BuildResultPage";
import ExamplePage from "./pages/ExamplePage";
import AdminPage from "./pages/AdminPage";
import NotFound from "./pages/NotFound";

export default function App() {
  return (
    <>
      <header className="site-header">
        <div className="container">
          <Link to="/" className="brand" aria-label="Talent Match home">
            <img src="/favicon.svg" alt="" />
            <span>Talent Match</span>
          </Link>
          <nav className="nav" aria-label="Main">
            <NavLink to="/" end>
              Overview
            </NavLink>
            <NavLink to="/demo">Demo</NavLink>
            <NavLink to="/screen">Screen resumes</NavLink>
            <NavLink to="/build">Build Resume</NavLink>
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
        </div>
      </footer>
    </>
  );
}
