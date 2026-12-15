import { createContext, useContext, useEffect, useState } from "react";
import { authApi } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("ex_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("ex_access_token")));

  const [theme, setTheme] = useState(() => localStorage.getItem("ex_theme") || "dark");

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("ex_theme", theme);
  }, [theme]);

  useEffect(() => {
    const token = localStorage.getItem("ex_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    authApi
      .me()
      .then((res) => {
        setUser(res.data);
        localStorage.setItem("ex_user", JSON.stringify(res.data));
      })
      .catch(() => {
        localStorage.removeItem("ex_access_token");
        localStorage.removeItem("ex_refresh_token");
        localStorage.removeItem("ex_user");
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email, password) => {
    const res = await authApi.login({ email, password });
    localStorage.setItem("ex_access_token", res.data.access);
    localStorage.setItem("ex_refresh_token", res.data.refresh);
    localStorage.setItem("ex_user", JSON.stringify(res.data.user));
    setUser(res.data.user);
    return res.data.user;
  };

  const register = async (payload) => {
    const res = await authApi.register(payload);
    localStorage.setItem("ex_access_token", res.data.access);
    localStorage.setItem("ex_refresh_token", res.data.refresh);
    localStorage.setItem("ex_user", JSON.stringify(res.data.user));
    setUser(res.data.user);
    return res.data.user;
  };

  const logout = async () => {
    const refresh = localStorage.getItem("ex_refresh_token");
    try {
      if (refresh) await authApi.logout(refresh);
    } catch {
      // ignore blacklist errors on logout
    }
    localStorage.removeItem("ex_access_token");
    localStorage.removeItem("ex_refresh_token");
    localStorage.removeItem("ex_user");
    setUser(null);
  };

  const refreshUser = async () => {
    const res = await authApi.me();
    setUser(res.data);
    localStorage.setItem("ex_user", JSON.stringify(res.data));
    return res.data;
  };

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  const isAdmin = user?.role === "ADMIN";
  const isManagerOrAdmin = user?.role === "ADMIN" || user?.role === "MANAGER";

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        theme,
        toggleTheme,
        login,
        register,
        logout,
        refreshUser,
        isAdmin,
        isManagerOrAdmin,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
