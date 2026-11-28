import { Tabs } from "expo-router";
import { NativeTabs } from "expo-router/unstable-native-tabs";
import { Platform } from "react-native";

import { usesNativeTabs } from "@/src/navigation";
import { colors, fonts } from "@/src/theme";
import { Icon, IconName } from "@/src/ui";

const TABS: { name: string; title: string; icon: IconName; sf: string }[] = [
  { name: "index", title: "Home", icon: "aperture", sf: "camera.aperture" },
  { name: "calendar", title: "Calendar", icon: "calendar", sf: "calendar" },
  { name: "work", title: "Work", icon: "briefcase", sf: "briefcase.fill" },
  { name: "more", title: "More", icon: "grid", sf: "square.grid.2x2.fill" },
];

function TabsNav() {
  if (usesNativeTabs)
    return (
      <NativeTabs>
        {TABS.map((t) => (
          <NativeTabs.Trigger key={t.name} name={t.name}>
            <NativeTabs.Trigger.Icon sf={t.sf as any} />
            <NativeTabs.Trigger.Label>{t.title}</NativeTabs.Trigger.Label>
          </NativeTabs.Trigger>
        ))}
      </NativeTabs>
    );
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.brandPrimary,
        tabBarInactiveTintColor: colors.muted,
        tabBarStyle: { backgroundColor: colors.surfaceSecondary, borderTopColor: colors.border, ...(Platform.OS === "web" ? { height: 64 } : {}) },
        tabBarItemStyle: { alignSelf: "center" },
        tabBarLabelStyle: { fontFamily: fonts.semibold, fontSize: 11 },
      }}
    >
      {TABS.map((t) => (
        <Tabs.Screen
          key={t.name}
          name={t.name}
          options={{
            title: t.title,
            tabBarButtonTestID: `tab-${t.name}`,
            tabBarIcon: ({ color, focused }) => <Icon name={(focused ? t.icon : `${t.icon}-outline`) as IconName} color={color} size={22} />,
          }}
        />
      ))}
    </Tabs>
  );
}

export default function TabsLayout() {
  return <TabsNav />;
}
