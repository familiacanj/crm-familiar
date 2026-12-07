import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { invalidateAll } from "@/src/queries";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, FONT } from "@/src/ui";

export default function AnnouncementComposer() {
  const styles = useStyles();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const params = useLocalSearchParams<{ scope?: string }>();
  const platform = params.scope === "platform";
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [isError, setIsError] = useState(false);

  const publish = async () => {
    if (!title.trim() || !body.trim()) {
      setIsError(true);
      setMessage("Informe o título e o texto do comunicado.");
      return;
    }
    setBusy(true);
    setIsError(false);
    setMessage(null);
    try {
      await api(platform ? "/platform-admin/announcements" : "/family/announcements", {
        method: "POST", body: { title: title.trim(), body: body.trim() },
      });
      await invalidateAll();
      setMessage("Comunicado publicado.");
      setTitle("");
      setBody("");
    } catch (e) {
      setIsError(true);
      setMessage(e instanceof Error ? e.message : "Não foi possível publicar o comunicado.");
    } finally {
      setBusy(false);
    }
  };

  return <View style={[styles.root, { paddingTop: insets.top + 12 }]} testID="announcement-composer">
    <View style={styles.header}><Text style={styles.title}>{platform ? "Comunicado geral" : "Comunicado da família"}</Text></View>
    <ScrollView contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 24 }]} keyboardShouldPersistTaps="handled">
      <Text style={styles.help}>{platform ? "O comunicado será mostrado na Central de Notificações de todas as famílias." : "O comunicado será visível somente às pessoas desta família."}</Text>
      <Text style={styles.label}>Título</Text>
      <TextInput testID="announcement-title" accessibilityLabel="Título do comunicado" value={title} onChangeText={setTitle} maxLength={160} style={styles.input} placeholder="Digite um título" placeholderTextColor={colors.muted} />
      <Text style={styles.label}>Comunicado</Text>
      <TextInput testID="announcement-body" accessibilityLabel="Texto do comunicado" value={body} onChangeText={setBody} maxLength={10000} multiline textAlignVertical="top" style={[styles.input, styles.body]} placeholder="Escreva a mensagem" placeholderTextColor={colors.muted} />
      {message ? <Text style={[styles.message, isError && styles.error]} accessibilityRole={isError ? "alert" : "text"}>{message}</Text> : null}
      <BigButton testID="announcement-publish" title="Publicar comunicado" icon="bullhorn" loading={busy} disabled={busy} onPress={() => void publish()} />
      <BigButton testID="announcement-cancel" title="Voltar" icon="arrow-left" variant="ghost" disabled={busy} onPress={() => router.back()} />
    </ScrollView>
  </View>;
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: 16, paddingBottom: 12 },
  title: { fontFamily: FONT.xbold, fontSize: 26, color: c.onSurface },
  content: { paddingHorizontal: 16, gap: 10 },
  help: { fontFamily: FONT.regular, fontSize: 15, color: c.muted, marginBottom: 8 },
  label: { fontFamily: FONT.bold, fontSize: 15, color: c.onSurface },
  input: { minHeight: 50, padding: 13, borderRadius: 14, borderWidth: 1, borderColor: c.border, backgroundColor: c.surfaceSecondary, color: c.onSurface, fontFamily: FONT.regular, fontSize: 16 },
  body: { minHeight: 220 },
  message: { fontFamily: FONT.bold, fontSize: 15, color: c.success },
  error: { color: c.error },
}));
