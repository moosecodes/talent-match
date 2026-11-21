import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, api, savedCode } from "./api";

type Status = "checking" | "in" | "out";

interface Auth {
  status: Status;
  code: string;
  admin: boolean;
  login: (code: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<Auth | null>(null);

// Log in once with an access code; every feature and /admin share it.
// Checking a recruiter code records a visit on the server (at most one per
// 30 minutes per IP), so returning logged-in recruiters show up too.
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [code, setCode] = useState(savedCode.get());
  const [admin, setAdmin] = useState(false);
  const [status, setStatus] = useState<Status>(code ? "checking" : "out");

  useEffect(() => {
    const remembered = savedCode.get();
    if (!remembered) return;
    api
      .checkCode(remembered)
      .then((r) => {
        setAdmin(r.admin);
        setStatus("in");
      })
      .catch((e) => {
        // Forget only codes the server rejects; keep it through outages and rate limits
        if (e instanceof ApiError && e.status === 401) {
          savedCode.clear();
          setCode("");
        }
        setStatus("out");
      });
  }, []);

  const login = useCallback(async (candidate: string) => {
    const trimmed = candidate.trim();
    const r = await api.checkCode(trimmed);
    savedCode.set(trimmed);
    setCode(trimmed);
    setAdmin(r.admin);
    setStatus("in");
  }, []);

  const logout = useCallback(() => {
    savedCode.clear();
    setCode("");
    setAdmin(false);
    setStatus("out");
  }, []);

  const value = useMemo(() => ({ status, code, admin, login, logout }), [status, code, admin, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside <AuthProvider>");
  return auth;
}
