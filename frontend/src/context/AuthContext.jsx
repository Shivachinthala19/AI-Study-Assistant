import React, { createContext, useContext, useEffect, useState } from "react";
import { api, getStoredToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("study_doctor_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [aiMode, setAiMode] = useState("demo");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function verifySession() {
      try {
        const health = await api.health();
        if (health?.ai_mode) setAiMode(health.ai_mode);
      } catch {
        // Backend might still be starting
      }

      const token = getStoredToken();
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const profile = await api.me();
        setUser(profile);
        localStorage.setItem("study_doctor_user", JSON.stringify(profile));
      } catch {
        setUser(null);
      } finally {
        setLoading(false);
      }
    }
    verifySession();
  }, []);

  const login = async (email, password) => {
    const res = await api.login(email, password);
    localStorage.setItem("study_doctor_token", res.access_token);
    localStorage.setItem("study_doctor_user", JSON.stringify(res.user));
    setUser(res.user);
    if (res.ai_mode) setAiMode(res.ai_mode);
    return res;
  };

  const register = async (name, email, password) => {
    const res = await api.register(name, email, password);
    localStorage.setItem("study_doctor_token", res.access_token);
    localStorage.setItem("study_doctor_user", JSON.stringify(res.user));
    setUser(res.user);
    if (res.ai_mode) setAiMode(res.ai_mode);
    return res;
  };

  const logout = () => {
    localStorage.removeItem("study_doctor_token");
    localStorage.removeItem("study_doctor_user");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, aiMode, setAiMode, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
