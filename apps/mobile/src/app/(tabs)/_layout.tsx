import { Tabs } from 'expo-router/js-tabs';
import { FlaskConical, ListChecks, Sparkles, Sun, UserRound } from 'lucide-react-native';

import { colors, fonts } from '@/theme/tokens';

/** Bottom tabs from docs/plan/08_UX_UI_GUIDELINES.md: Today, Log, Suggest, Twin Lab, Me. */
export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.twin,
        tabBarInactiveTintColor: colors.inkSoft,
        tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.border },
        tabBarLabelStyle: { fontFamily: fonts.bodyMedium, fontSize: 12 },
      }}>
      <Tabs.Screen
        name="index"
        options={{ title: 'Today', tabBarIcon: ({ color, size }) => <Sun color={color} size={size} strokeWidth={2} /> }}
      />
      <Tabs.Screen
        name="log"
        options={{
          title: 'Log',
          tabBarIcon: ({ color, size }) => <ListChecks color={color} size={size} strokeWidth={2} />,
        }}
      />
      <Tabs.Screen
        name="suggest"
        options={{
          title: 'Suggest',
          tabBarIcon: ({ color, size }) => <Sparkles color={color} size={size} strokeWidth={2} />,
        }}
      />
      <Tabs.Screen
        name="lab"
        options={{
          title: 'Twin Lab',
          tabBarIcon: ({ color, size }) => <FlaskConical color={color} size={size} strokeWidth={2} />,
        }}
      />
      <Tabs.Screen
        name="me"
        options={{
          title: 'Me',
          tabBarIcon: ({ color, size }) => <UserRound color={color} size={size} strokeWidth={2} />,
        }}
      />
    </Tabs>
  );
}
