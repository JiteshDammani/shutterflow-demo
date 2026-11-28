import { Image } from "expo-image";
import { useState } from "react";
import { View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { makeStyles, spacing, useTheme } from "@/src/theme";
import { Button, T } from "@/src/ui";

export function LoginScreen() {
  const { signIn, error, user, signOut, refresh } = useAuth();
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);
  const [still, setStill] = useState(false);
  const pending = user?.role === "pending";
  return (
    <View style={[s.root, { paddingTop: insets.top + spacing.xxxl, paddingBottom: insets.bottom + spacing.xl }]} testID="login-screen">
      <View style={{ flex: 1, justifyContent: "center", gap: spacing.lg }}>
        <Image source={require("../assets/images/logo.png")} style={{ width: 96, height: 96 }} />
        <T v="h1" color={colors.onSurfaceInverse} style={{ fontSize: 40 }}>ShutterFlow</T>
        <T color={colors.borderStrong} style={{ fontSize: 16, lineHeight: 24 }}>
          Quotes, bookings, team, payments and deliveries for your photography studio — in one flow.
        </T>
      </View>
      {pending ? (
        <View style={s.notice} testID="login-pending-notice">
          <T v="h3">Access pending</T>
          <T>{user?.email} is signed in but not yet added as staff. Ask the studio owner to add this email in Settings → Staff access, then tap “Check access again”.</T>
          <Button title="Check access again" loading={checking} testID="login-recheck-button" onPress={async () => {
            setChecking(true);
            try { await refresh(); setStill(true); } finally { setChecking(false); }
          }} />
          {still ? <T v="caption" testID="login-still-pending">Still waiting for access. Ask the owner to add this email, then check again.</T> : null}
          <Button variant="secondary" title="Use another account" onPress={signOut} testID="login-switch-account-button" />
        </View>
      ) : null}
      {error ? <T color={colors.accent} testID="login-error">{error}</T> : null}
      <Button
        variant="accent"
        icon="logo-google"
        title="Continue with Google"
        loading={busy}
        testID="login-google-button"
        onPress={async () => { setBusy(true); try { await signIn(); } finally { setBusy(false); } }}
      />
      <T v="caption" color={colors.muted} style={{ textAlign: "center", marginTop: spacing.md }}>
        Staff need the studio owner to add their Google email before they can sign in.
      </T>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surfaceInverse, paddingHorizontal: spacing.xl, gap: spacing.md },
  notice: { backgroundColor: c.surface, borderRadius: 12, padding: spacing.lg, gap: spacing.sm },
}));
