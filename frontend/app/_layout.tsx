import { useFonts } from "expo-font";
import { QueryClientProvider } from "@tanstack/react-query";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { ActivityIndicator, LogBox, StyleSheet, View } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { KeyboardProvider } from "react-native-keyboard-controller";

import { AuthProvider, useAuth } from "@/src/auth";
import { ErrorBoundary } from "@/src/components/error-boundary";
import { FeedbackProvider } from "@/src/feedback";
import { LoginScreen } from "@/src/login-screen";
import { queryClient } from "@/src/query-client";
import { colors } from "@/src/theme";

LogBox.ignoreAllLogs(true);
SplashScreen.preventAutoHideAsync().catch(() => null);

function Gate() {
  const { user, loading } = useAuth();
  if (loading)
    return (
      <View style={[styles.root, styles.center]}>
        <ActivityIndicator color={colors.accent} />
      </View>
    );
  // Single auth gate: signed-out (or pending) users only ever see the login screen.
  if (!user || user.role === "pending") return <LoginScreen />;
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface }, animation: "slide_from_right" }} />;
}

export default function RootLayout() {
  const [loaded, error] = useFonts({
    "PJS-Regular": require("../assets/fonts/PJS-Regular.ttf"),
    "PJS-SemiBold": require("../assets/fonts/PJS-SemiBold.ttf"),
    "PJS-Bold": require("../assets/fonts/PJS-Bold.ttf"),
    "PJS-ExtraBold": require("../assets/fonts/PJS-ExtraBold.ttf"),
    Ionicons: require("@react-native-vector-icons/ionicons/fonts/Ionicons.ttf"),
  });
  useEffect(() => {
    if (loaded || error) SplashScreen.hideAsync().catch(() => null);
  }, [loaded, error]);
  if (!loaded && !error) return null;
  return (
    <GestureHandlerRootView style={styles.root}>
      <ErrorBoundary>
        <QueryClientProvider client={queryClient}>
          <KeyboardProvider>
            <AuthProvider>
              <FeedbackProvider>
                <StatusBar style="dark" />
                <Gate />
              </FeedbackProvider>
            </AuthProvider>
          </KeyboardProvider>
        </QueryClientProvider>
      </ErrorBoundary>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  center: { alignItems: "center", justifyContent: "center" },
});
