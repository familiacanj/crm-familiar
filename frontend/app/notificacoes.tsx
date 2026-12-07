import { useState } from "react";
import { useRouter } from "expo-router";
import { RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useNotifications } from "@/src/contribution-notifications";
import { useAuth } from "@/src/auth";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, ErrorState, FONT, Loading } from "@/src/ui";

export default function Notifications() {
  const styles = useStyles();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const notices = useNotifications();
  const { user } = useAuth();
  const [marking, setMarking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const markRead = async (eventId: string) => {
    setMarking(eventId);
    setError(null);
    try {
      await api(`/notifications/${encodeURIComponent(eventId)}/read`, { method: "POST" });
      await notices.refetch();
    } catch {
      setError("Não foi possível marcar a notificação como lida. Tente novamente.");
    } finally {
      setMarking(null);
    }
  };

  return <View style={[styles.root, { paddingTop: insets.top + 12 }]} testID="notifications-screen">
    <View style={styles.header}><Text style={styles.title}>Notificações</Text></View>
    {notices.isLoading ? <Loading text="Carregando notificações..." /> : notices.isError ?
      <ErrorState text="Não conseguimos carregar as notificações." onRetry={() => void notices.refetch()} /> :
      <ScrollView contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 24 }]}
        refreshControl={<RefreshControl refreshing={notices.isRefetching} onRefresh={() => void notices.refetch()} tintColor={colors.brandPrimary} />}>
        <BigButton testID="notifications-back" title="Voltar ao início" icon="arrow-left" variant="ghost" onPress={() => router.back()} />
        {user?.family_role === "owner" || user?.family_role === "admin" ? <BigButton testID="family-announcement-create" title="Novo comunicado da família" icon="bullhorn" variant="secondary" onPress={() => router.push("../comunicado?scope=family")} /> : null}
        {error ? <Text style={styles.error} accessibilityRole="alert">{error}</Text> : null}
        {!notices.data?.length ? <Text style={styles.empty}>Você ainda não tem notificações nesta família.</Text> : null}
        {notices.data?.map((notice) => <View key={notice.notification_id} style={styles.card} testID={`notification-${notice.notification_id}`}>
          <Text style={styles.status}>{notice.read_at ? "Lida" : "Não lida"}</Text>
          <Text style={styles.status}>{notice.kind === "platform_announcement" ? "Comunicado geral" : notice.kind === "family_announcement" ? "Comunicado da família" : notice.kind === "bill_due" ? "Aviso de vencimento" : notice.kind === "financial_change" ? "Correção financeira" : "Movimentação"}</Text>
          <Text style={styles.titleText}>{notice.title}</Text>
          <Text style={styles.message}>{notice.body}</Text>
          <Text style={styles.date}>{new Date(notice.created_at).toLocaleString("pt-BR")}</Text>
          {!notice.read_at ? <BigButton testID={`mark-notification-read-${notice.notification_id}`} title="Marcar como lida" icon="check" variant="secondary" loading={marking === notice.notification_id} disabled={!!marking} onPress={() => void markRead(notice.notification_id)} /> : null}
        </View>)}
      </ScrollView>}
  </View>;
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: 16, paddingBottom: 10 },
  title: { fontFamily: FONT.xbold, fontSize: 26, color: c.onSurface },
  content: { paddingHorizontal: 16, gap: 12 },
  card: { borderRadius: 20, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border, padding: 16, gap: 8 },
  status: { fontFamily: FONT.bold, fontSize: 13, color: c.brandPrimary },
  message: { fontFamily: FONT.bold, fontSize: 16, color: c.onSurface },
  titleText: { fontFamily: FONT.xbold, fontSize: 18, color: c.onSurface },
  date: { fontFamily: FONT.regular, fontSize: 13, color: c.muted },
  empty: { fontFamily: FONT.regular, fontSize: 16, color: c.muted },
  error: { fontFamily: FONT.bold, fontSize: 14, color: c.error },
}));
