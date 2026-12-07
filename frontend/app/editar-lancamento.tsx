import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { brl } from "@/src/format";
import { invalidateAll } from "@/src/queries";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, ErrorState, FONT, Loading } from "@/src/ui";

type Kind = "income" | "expense";
type Transaction = {
  transaction_id: string;
  kind: Kind;
  occurred_on: string;
  description: string;
  category_id: string | null;
  amount?: number;
  scope?: "personal" | "family" | "mixed";
  total_amount?: number;
  personal_amount?: number;
  family_amount?: number;
};

export default function EditTransaction() {
  const styles = useStyles();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const params = useLocalSearchParams<{ kind?: string; id?: string }>();
  const kind: Kind | null = params.kind === "income" || params.kind === "expense" ? params.kind : null;
  const id = typeof params.id === "string" ? params.id : "";
  const transaction = useQuery({
    queryKey: ["personal-transaction", kind, id],
    queryFn: () => api<Transaction>(`/personal/transactions/${kind}/${encodeURIComponent(id)}`),
    enabled: !!kind && !!id,
  });

  return <View style={[styles.root, { paddingTop: insets.top + 12 }]} testID="edit-transaction-screen">
    <View style={styles.header}><Text style={styles.title}>Editar lançamento</Text></View>
    {!kind || !id ? <ErrorState text="Lançamento inválido." onRetry={() => router.back()} /> :
      transaction.isLoading ? <Loading text="Carregando lançamento..." /> :
      transaction.isError || !transaction.data ? <ErrorState text="Não foi possível carregar este lançamento." onRetry={() => void transaction.refetch()} /> :
      <ScrollView contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 24 }]}>
        <Text style={styles.hint}>Edite somente lançamentos pessoais abertos. Transferências e contribuições confirmadas não podem ser alteradas nem excluídas.</Text>
        {transaction.data.kind === "expense" && Number(transaction.data.family_amount ?? 0) > 0 ?
          <FamilyCorrectionForm transaction={transaction.data} /> :
          <TransactionForm transaction={transaction.data} onDone={() => { void invalidateAll(); router.back(); }} />}
        <BigButton testID="edit-transaction-back" title="Voltar sem salvar" icon="arrow-left" variant="ghost" onPress={() => router.back()} />
      </ScrollView>}
  </View>;
}

function FamilyCorrectionForm({ transaction }: { transaction: Transaction }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const [familyAmount, setFamilyAmount] = useState(String(transaction.family_amount ?? 0));
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const request = async () => {
    const amount = Number(familyAmount.trim().replace(",", "."));
    if (!Number.isFinite(amount) || amount < 0 || amount >= Number(transaction.total_amount ?? transaction.amount ?? 0) || !reason.trim()) {
      setError("Informe uma parcela familiar menor que o total e explique a correção."); return;
    }
    setBusy(true); setError(null);
    try {
      await api(`/personal/transactions/expense/${encodeURIComponent(transaction.transaction_id)}/change-requests`, {
        method: "POST", body: { requested_family_amount: amount, reason: reason.trim() },
      });
      await invalidateAll();
      setSent(true);
    } catch (e: any) { setError(e?.message ?? "Não foi possível enviar a solicitação."); }
    finally { setBusy(false); }
  };

  return <View style={styles.form} testID="family-expense-correction-request">
    <Text style={styles.hint}>A parcela familiar precisa ser revisada por um administrador. A parte pessoal não será enviada; o lançamento continua igual até a decisão.</Text>
    <Text style={styles.fieldLabel}>Nova parcela da família (R$)</Text>
    <TextInput testID="correction-family-amount" accessibilityLabel="Nova parcela da família" value={familyAmount} onChangeText={setFamilyAmount} keyboardType="decimal-pad" style={styles.input} placeholder="0,00" placeholderTextColor={colors.muted} />
    <Text style={styles.fieldLabel}>Motivo da correção</Text>
    <TextInput testID="correction-reason" accessibilityLabel="Motivo da correção" value={reason} onChangeText={setReason} maxLength={500} multiline style={[styles.input, { minHeight: 100 }]} placeholder="Explique o que precisa ser corrigido" placeholderTextColor={colors.muted} />
    {error ? <Text style={styles.error} accessibilityRole="alert">{error}</Text> : null}
    {sent ? <Text style={styles.hint} testID="correction-request-sent">Solicitação enviada. O lançamento só mudará após a decisão do administrador.</Text> : null}
    {!sent ? <BigButton testID="correction-request-send" title="Solicitar correção" icon="send" loading={busy} disabled={busy} onPress={() => void request()} /> : null}
  </View>;
}

function TransactionForm({ transaction, onDone }: { transaction: Transaction; onDone: () => void }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const [description, setDescription] = useState(transaction.description);
  const [occurredOn, setOccurredOn] = useState(String(transaction.occurred_on).slice(0, 10));
  const [amount, setAmount] = useState(String(transaction.amount ?? transaction.total_amount ?? ""));
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    const number = (value: string) => {
      const normalized = value.trim();
      return Number(normalized.includes(",") ? normalized.replace(/\./g, "").replace(",", ".") : normalized);
    };
    const parsedAmount = number(amount);
    if (!description.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(occurredOn) || !Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setError("Confira a descrição, a data (AAAA-MM-DD) e o valor."); return;
    }
    setBusy(true); setError(null);
    try {
      await api(`/personal/transactions/${transaction.kind}/${encodeURIComponent(transaction.transaction_id)}`, {
        method: "PUT",
        body: {
          description: description.trim(), occurred_on: occurredOn, amount: parsedAmount,
          category_id: transaction.category_id,
          ...(transaction.kind === "expense" ? { scope: "personal", personal_amount: parsedAmount, family_amount: 0 } : {}),
        },
      });
      onDone();
    } catch (e: any) { setError(e?.message ?? "Não foi possível atualizar o lançamento."); }
    finally { setBusy(false); }
  };

  const remove = async () => {
    setBusy(true); setError(null);
    try {
      await api(`/personal/transactions/${transaction.kind}/${encodeURIComponent(transaction.transaction_id)}`, { method: "DELETE" });
      onDone();
    } catch (e: any) { setError(e?.message ?? "Não foi possível excluir o lançamento."); }
    finally { setBusy(false); }
  };

  return <View style={styles.form}>
    <Text style={styles.fieldLabel}>Descrição</Text>
    <TextInput testID="transaction-edit-description" accessibilityLabel="Descrição" value={description} onChangeText={setDescription} maxLength={240} style={styles.input} placeholderTextColor={colors.muted} />
    <Text style={styles.fieldLabel}>Data</Text>
    <TextInput testID="transaction-edit-date" accessibilityLabel="Data no formato AAAA-MM-DD" value={occurredOn} onChangeText={setOccurredOn} maxLength={10} style={styles.input} placeholder="AAAA-MM-DD" placeholderTextColor={colors.muted} />
    <Text style={styles.fieldLabel}>Valor total (R$)</Text>
    <TextInput testID="transaction-edit-amount" accessibilityLabel="Valor total" value={amount} onChangeText={setAmount} keyboardType="decimal-pad" style={styles.input} placeholder="0,00" placeholderTextColor={colors.muted} />
    {transaction.kind === "expense" ? <>
      <Text style={styles.hint}>A despesa não tem parcela familiar vinculada. Esta edição permanece somente no seu orçamento pessoal.</Text>
    </> : null}
    {error ? <Text style={styles.error} accessibilityRole="alert">{error}</Text> : null}
    <BigButton testID="transaction-edit-save" title="Salvar alterações" icon="content-save" loading={busy} disabled={busy} onPress={() => void save()} />
    {confirmDelete ? <View style={styles.confirm} testID="transaction-delete-confirmation">
      <Text style={styles.confirmText}>Excluir este lançamento de {brl(transaction.amount ?? transaction.total_amount ?? 0)}? Essa ação ficará registrada na auditoria.</Text>
      <BigButton testID="transaction-delete-confirm" title="Sim, excluir" icon="delete" variant="danger" loading={busy} disabled={busy} onPress={() => void remove()} />
      <BigButton testID="transaction-delete-cancel" title="Cancelar" variant="ghost" disabled={busy} onPress={() => setConfirmDelete(false)} />
    </View> : <BigButton testID="transaction-delete-start" title="Excluir lançamento" icon="delete" variant="danger" disabled={busy} onPress={() => setConfirmDelete(true)} />}
  </View>;
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: 16, paddingBottom: 12 },
  title: { fontFamily: FONT.xbold, fontSize: 26, color: c.onSurface },
  content: { paddingHorizontal: 16, gap: 12 },
  hint: { fontFamily: FONT.regular, fontSize: 14, color: c.muted },
  form: { gap: 10 },
  fieldLabel: { fontFamily: FONT.bold, fontSize: 15, color: c.onSurface },
  input: { minHeight: 48, borderWidth: 1, borderColor: c.border, borderRadius: 12, paddingHorizontal: 12, color: c.onSurface, fontFamily: FONT.regular, fontSize: 16, backgroundColor: c.surfaceSecondary },
  scopeOptions: { gap: 8 },
  error: { fontFamily: FONT.bold, fontSize: 14, color: c.error },
  confirm: { borderRadius: 16, padding: 14, gap: 8, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  confirmText: { fontFamily: FONT.bold, fontSize: 15, color: c.onSurface },
}));
