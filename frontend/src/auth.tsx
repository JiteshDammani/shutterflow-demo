import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Platform } from "react-native";

import { api, setApiToken, setUnauthorizedHandler } from "@/src/api";
import { queryClient } from "@/src/query-client";
import { storage } from "@/src/utils/storage";

WebBrowser.maybeCompleteAuthSession();
const TOKEN_KEY = "auth_token";
const AUTH_URL = "https://auth.emergentagent.com/";

export type User = { user_id: string; email: string; name: string; picture?: string; role: "owner" | "staff" | "pending" };
type Ctx = { user: User | null; loading: boolean; signIn: () => Promise<void>; signOut: () => Promise<void>; refresh: () => Promise<void>; error: string };
const AuthContext = createContext<Ctx>({} as Ctx);
export const useAuth = () => useContext(AuthContext);
export const useIsOwner = () => useAuth().user?.role === "owner";

const extractSessionId = (url?: string | null) => url?.match(/[?#&]session_id=([^&#]+)/)?.[1] ?? null;

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const sent = useRef(new Set<string>());
  const lastUrl = useRef<string | null>(null);

  const clear = useCallback(async () => {
    await storage.secureRemove(TOKEN_KEY);
    setApiToken(null);
    queryClient.clear();
    setUser(null);
  }, []);

  const exchange = useCallback(async (sessionId: string) => {
    if (sent.current.has(sessionId)) return false;
    sent.current.add(sessionId);
    try {
      const res = await api<{ session_token: string; user: User }>("/auth/session", { method: "POST", body: { session_id: sessionId } });
      await storage.secureSet(TOKEN_KEY, res.session_token);
      setApiToken(res.session_token);
      setUser(res.user);
      setError("");
      if (Platform.OS === "web") {
        const u = new URL(window.location.href);
        u.searchParams.delete("session_id");
        u.hash = u.hash.replace(/[#&]?session_id=[^&#]+/, "");
        window.history.replaceState(window.history.state, "", u.toString());
      }
      return true;
    } catch (e: any) {
      setError(e.message ?? "Sign-in failed");
      return false;
    }
  }, []);

  const refresh = useCallback(async () => {
    try {
      setUser(await api<User>("/auth/me"));
    } catch (e: any) {
      if (e.status === 401) await clear();
    }
  }, [clear]);

  useEffect(() => {
    setUnauthorizedHandler(() => void clear());
    const sub = Linking.addEventListener("url", ({ url }) => {
      lastUrl.current = url;
      const sid = extractSessionId(url);
      if (sid) void exchange(sid);
    });
    (async () => {
      const fromUrl =
        Platform.OS === "web" ? extractSessionId(window.location.href) : extractSessionId(await Linking.getInitialURL());
      if (fromUrl && (await exchange(fromUrl))) return setLoading(false);
      const saved = await storage.secureGet(TOKEN_KEY, null);
      if (typeof saved === "string" && saved) {
        setApiToken(saved);
        await refresh();
      }
      setLoading(false);
    })();
    return () => sub.remove();
  }, [clear, exchange, refresh]);

  const signIn = useCallback(async () => {
    setError("");
    if (Platform.OS === "web") {
      window.location.href = `${AUTH_URL}?redirect=${encodeURIComponent(window.location.origin + "/")}`;
      return;
    }
    const redirect = Linking.createURL("");
    const result = await WebBrowser.openAuthSessionAsync(`${AUTH_URL}?redirect=${encodeURIComponent(redirect)}`, redirect);
    const url = (result.type === "success" ? result.url : null) ?? lastUrl.current ?? (await Linking.getInitialURL());
    const sid = extractSessionId(url);
    if (sid) await exchange(sid);
    else if (result.type !== "success") setError("");
  }, [exchange]);

  const signOut = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => null);
    await clear();
  }, [clear]);

  return <AuthContext.Provider value={{ user, loading, signIn, signOut, refresh, error }}>{children}</AuthContext.Provider>;
}
