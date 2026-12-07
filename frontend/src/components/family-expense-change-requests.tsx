import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Text, TextInput, View } from "react-native";

import { api } from "@/src/api";
import { brl } from "@/src/format";
import { invalidateAll } from "@/src/queries";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, FONT, Loading } from "@/src/ui";

type ChangeRequest = {
  request_id: string;
  owner_user_id: string;
  owner_name: string;
  transaction_id: string;
  source_family_amount: number;
  requested_family_amount: number;
  reason: string;
  requested_at: string;
  occurred_on: string | null;
  category_name: string;
};

export function FamilyExpenseChangeRequests({ familyId }: { familyId: string }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const [busy, setBusy] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [reasonById, setReasonById] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const requests = useQuery({
    queryKey: ["family-expense-change-requests", familyId],
    queryFn: () => api<ChangeRequest[]>("/family/financial-change-requests"),
    enabled: !!familyId,
  });

  const decide = async (request: ChangeRequest, decision: "approved" | "rejected") => {
    const reason = (reasonById[request.request_id] ?? "").trim();
    if (decision === "approved" && confirming !== request.request_id) {
      setConfirming(request.request_id);
      return;
    }
    if (decision === "rejected" && !reason) {
      setError("Informe o motivo da recusa.");
      return;
    }
    setBusy(request.request_id);
    setConfirming(null);
    setError(null);
    try {
      await api(`/family/financial-change-requests/${request.request_id}/decision`, {
        method: "POST", body: { decision, reason: reason || null },
      });
      await requests.refetch();
      await invalidateAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível decidir a solicitação.");
    } finally {
      setBusy(null);
    }
  };

  if (requests.isLoading) return <Loading text="Verificando pedidos de correção..." />;
  if (requests.isError) return <View style={styles.card}><Text style={styles.error}>Não foi possível carregar as solicitações de correção.</Text><BigButton testID="family-expense-change-retry" title="Tentar novamente" variant="secondary" onPress={() => void requests.refetch()} /></View>;
  if (!requests.data?.length) return null;

  return <View style={styles.card} testID="family-expense-change-requests">
    <Text style={styles.title}>Correções aguardando aprovação</Text>
    <Text style={styles.hint}>Você verá somente a parcela da família. A parte pessoal e a descrição privada do lançamento não são compartilhadas.</Text>
    {error ? <Text style={styles.error} accessibilityRole="alert">{error}</Text> : null}
    {requests.data.map((request) => <View key={request.request_id} style={styles.request} testID={`family-expense-change-${request.request_id}`}>
      <Text style={styles.requestTitle}>{request.owner_name} · {request.category_name}</Text>
      <Text style={styles.meta}>{request.occurred_on ? new Date(`${request.occurred_on}T12:00:00`).toLocaleDateString("pt-BR") : "Data indisponível"} · Parcela familiar: {brl(request.source_family_amount)} → {brl(request.requested_family_amount)}</Text>
      <Text style={styles.reason}>Motivo: {request.reason}</Text>
      {request.requested_family_amount === 0 ? <Text style={styles.hint}>A aprovação preservará o gasto total pessoal e retirará apenas o vínculo familiar do realizado.</Text> : null}
      <TextInput
        testID={`family-expense-change-reason-${request.request_id}`}
        accessibilityLabel="Motivo da recusa"
        value={reasonById[request.request_id] ?? ""}
        onChangeText={(value) => setReasonById((previous) => ({ ...previous, [request.request_id]: value }))}
        maxLength={500}
        placeholder="Motivo obrigatório se recusar"
        placeholderTextColor={colors.muted}
        style={styles.input}
      />
      {confirming === request.request_id ? <Text style={styles.hint}>Confirme para alterar o valor realizado da família. A decisão ficará registrada.</Text> : null}
      <BigButton testID={`approve-family-expense-change-${request.request_id}`} title={confirming === request.request_id ? "Confirmar aprovação" : "Aprovar correção"} icon="check-circle" loading={busy === request.request_id} disabled={!!busy} onPress={() => void decide(request, "approved")} />
      <BigButton testID={`reject-family-expense-change-${request.request_id}`} title="Recusar correção" icon="close-circle" variant="secondary" loading={busy === request.request_id} disabled={!!busy} onPress={() => void decide(request, "rejected")} />
      {confirming === request.request_id ? <BigButton testID={`cancel-family-expense-change-approval-${request.request_id}`} title="Cancelar aprovação" variant="ghost" disabled={!!busy} onPress={() => setConfirming(null)} /> : null}
    </View>)}
  </View>;
}

const useStyles = makeStyles((c) => ({
  card: { borderRadius: 20, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border, padding: 16, gap: 12 },
  request: { gap: 8, paddingTop: 12, borderTopWidth: 1, borderTopColor: c.border },
  title: { fontFamily: FONT.xbold, fontSize: 20, color: c.onSurface },
  requestTitle: { fontFamily: FONT.bold, fontSize: 17, color: c.onSurface },
  meta: { fontFamily: FONT.regular, fontSize: 14, color: c.muted },
  reason: { fontFamily: FONT.regular, fontSize: 15, color: c.onSurface },
  hint: { fontFamily: FONT.regular, fontSize: 14, color: c.muted },
  error: { fontFamily: FONT.bold, fontSize: 14, color: c.error },
  input: { minHeight: 46, borderWidth: 1, borderColor: c.border, borderRadius: 12, paddingHorizontal: 12, color: c.onSurface, fontFamily: FONT.regular, fontSize: 15, backgroundColor: c.surface },
}));
