import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Platform } from "react-native";

import { api, setApiToken, setUnauthorizedHandler } from "@/src/api";
import { queryClient } from "@/src/query-client";
import { storage } from "@/src/utils/storage";

WebBrowser.maybeCompleteAuthSession();
const TOKEN_KEY = "auth_token";
const SUPABASE_URL = (process.env.EXPO_PUBLIC_SUPABASE_URL ?? "").replace(/\/+$/, "");
// Google sign-in runs through Supabase Auth; after login Supabase returns to `redirect` with #access_token=...
const googleAuthUrl = (redirect: string) =>
  `${SUPABASE_URL}/auth/v1/authorize?provider=google&redirect_to=${encodeURIComponent(redirect)}`;

export type User = { user_id: string; email: string; name: string; picture?: string; role: "owner" | "staff" | "pending" };
type Ctx = { user: User | null; loading: boolean; signIn: () => Promise<void>; signOut: () => Promise<void>; refresh: () => Promise<void>; error: string };
const AuthContext = createContext<Ctx>({} as Ctx);
export const useAuth = () => useContext(AuthContext);
export const useIsOwner = () => useAuth().user?.role === "owner";

const extractAccessToken = (url?: string | null) => url?.match(/[?#&]access_token=([^&#]+)/)?.[1] ?? null;
const extractAuthError = (url?: string | null) => {
  const m = url?.match(/[?#&]error_description=([^&#]+)/)?.[1];
  return m ? decodeURIComponent(m.replace(/\+/g, " ")) : null;
};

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

  const exchange = useCallback(async (accessToken: string) => {
    if (sent.current.has(accessToken)) return false;
    sent.current.add(accessToken);
    try {
      const res = await api<{ session_token: string; user: User }>("/auth/session", { method: "POST", body: { access_token: accessToken } });
      await storage.secureSet(TOKEN_KEY, res.session_token);
      setApiToken(res.session_token);
      setUser(res.user);
      setError("");
      if (Platform.OS === "web") {
        const u = new URL(window.location.href);
        u.hash = ""; // drop #access_token=... from the address bar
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
      const tok = extractAccessToken(url);
      if (tok) void exchange(tok);
      else if (extractAuthError(url)) setError(extractAuthError(url) as string);
    });
    (async () => {
      const fromUrl =
        Platform.OS === "web" ? extractAccessToken(window.location.href) : extractAccessToken(await Linking.getInitialURL());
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
    if (!SUPABASE_URL) {
      setError("EXPO_PUBLIC_SUPABASE_URL is missing in frontend/.env");
      return;
    }
    if (Platform.OS === "web") {
      window.location.href = googleAuthUrl(window.location.origin + "/");
      return;
    }
    // Open the phone's normal browser (more reliable than the in-app login window). When Google/Supabase
    // return to the app's link, the "url" listener above picks up the token and finishes sign-in.
    const redirect = Linking.createURL("");
    try {
      await Linking.openURL(googleAuthUrl(redirect));
    } catch {
      setError("Could not open the browser for Google sign-in.");
    }
  }, []);

  const signOut = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => null);
    await clear();
  }, [clear]);

  return <AuthContext.Provider value={{ user, loading, signIn, signOut, refresh, error }}>{children}</AuthContext.Provider>;
}
