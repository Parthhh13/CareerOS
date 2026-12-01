import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, clearToken, getToken, setToken, type User } from "../lib/api";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, password: string, fullName?: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (getToken()) {
      api
        .me()
        .then(setUser)
        .catch(() => clearToken())
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
    const onUnauthorized = () => setUser(null);
    window.addEventListener("careeros:unauthorized", onUnauthorized);
    return () => window.removeEventListener("careeros:unauthorized", onUnauthorized);
  }, []);

  async function login(username: string, password: string) {
    const res = await api.login(username, password);
    setToken(res.token);
    setUser({ user_id: res.user_id, username: res.username, full_name: res.full_name });
  }

  async function register(username: string, password: string, fullName?: string) {
    const res = await api.register(username, password, fullName);
    setToken(res.token);
    setUser({ user_id: res.user_id, username: res.username, full_name: res.full_name });
  }

  function logout() {
    clearToken();
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
