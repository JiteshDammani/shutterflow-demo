import { Image } from "expo-image";
import { useState } from "react";
import { View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { makeStyles, spacing, useTheme } from "@/src/theme";
import { Button, T } from "@/src/ui";

export function LoginScreen() {
  const { signIn, error, user, signOut } = useAuth();
  const insets = useSafeAreaInsets();
  const s = useStyles();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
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
          <T>{user?.email} is signed in but not yet added as staff. Ask the studio owner to add this email in Settings → Staff access, then sign in again.</T>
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
        The first account to sign in becomes the studio owner.
      </T>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surfaceInverse, paddingHorizontal: spacing.xl, gap: spacing.md },
  notice: { backgroundColor: c.surface, borderRadius: 12, padding: spacing.lg, gap: spacing.sm },
}));
