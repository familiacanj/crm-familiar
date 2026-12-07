import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { brl, MONTHS } from "@/src/format";
import { useMonth } from "@/src/month";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, ErrorState, FONT, Loading } from "@/src/ui";

type StatementItem = {
  id: string;
  kind: string;
  date: string;
  amount: number;
  description: string;
  status: "confirmed" | "pending" | "corrected";
  personal_amount?: number;
  family_amount?: number;
};
type StatementPage = { year: number; month: number; items: StatementItem[]; next_offset: number | null };
type AuditItem = {
  audit_id: string;
  transaction_kind: "income" | "expense";
  action: "updated" | "deleted";
  created_at: string;
  before_data: Record<string, string | number> | null;
  after_data: Record<string, string | number> | null;
};
type AuditPage = { items: AuditItem[]; next_offset: number | null };
const PAGE_SIZE = 50;

function label(kind: string, status: StatementItem["status"]): string {
  if (status === "pending") return "Aguardando confirmação";
  if (status === "corrected") return "Corrigida administrativamente";
  switch (kind) {
    case "income": return "Entrada";
    case "expense": return "Despesa";
    case "personal_to_family":
    case "personal_to_family_transfer": return "Contribuição à família";
    case "family_to_personal": return "Transferência familiar";
    case "bill_payment": return "Conta paga";
    case "family_cash_expense": return "Despesa do caixa familiar";
    case "direct_family_expense": return "Despesa da família paga por integrante";
    case "cash_contribution": return "Contribuição recebida";
    default: return "Movimentação";
  }
}

export default function Statement() {
  const styles = useStyles();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const params = useLocalSearchParams<{ scope?: string }>();
  const familyScope = params.scope === "family";
  const { year, month } = useMonth();
  const statement = useInfiniteQuery({
    queryKey: [familyScope ? "family-statement" : "personal-statement", year, month],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api<StatementPage>(
      `/${familyScope ? "family" : "personal"}/statement/${year}/${month}?offset=${pageParam}&limit=${PAGE_SIZE}`,
    ),
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
  });
  const items = statement.data?.pages.flatMap((page) => page.items) ?? [];
  const audit = useQuery({
    queryKey: ["personal-transaction-audit"],
    queryFn: () => api<AuditPage>("/personal/audit?limit=10"),
    enabled: !familyScope,
  });

  return <View style={[styles.root, { paddingTop: insets.top + 12 }]} testID="financial-statement-screen">
    <View style={styles.header}>
      <Text style={styles.title}>Extrato {familyScope ? "da família" : "pessoal"}</Text>
      <Text style={styles.subtitle}>{MONTHS[month - 1]} de {year}</Text>
    </View>
    <ScrollView contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 24 }]}
      refreshControl={<RefreshControl refreshing={statement.isRefetching} onRefresh={() => void statement.refetch()} tintColor={colors.brandPrimary} />}>
      <View style={styles.switchRow}>
        <BigButton testID="statement-personal" title="Extrato pessoal" variant={familyScope ? "secondary" : "primary"} icon="account" onPress={() => router.setParams({ scope: "personal" })} />
        <BigButton testID="statement-family" title="Extrato familiar" variant={familyScope ? "primary" : "secondary"} icon="home-group" onPress={() => router.setParams({ scope: "family" })} />
      </View>
      {statement.isLoading ? <Loading text="Carregando movimentações..." /> : statement.isError ?
        <ErrorState text="Não foi possível carregar este extrato." onRetry={() => void statement.refetch()} /> :
        items.length === 0 ? <View style={styles.empty} testID="statement-empty"><Text style={styles.emptyText}>Não há movimentações neste mês.</Text></View> :
        <View style={styles.list} testID="statement-items">
          {items.map((item) => <View key={`${item.kind}:${item.id}`} style={styles.row} testID={`statement-item-${item.id}`}>
            <View style={styles.rowMain}>
              <Text style={styles.description}>{item.description}</Text>
              <Text style={styles.meta}>{new Date(`${item.date}T12:00:00`).toLocaleDateString("pt-BR")} · {label(item.kind, item.status)}</Text>
              {item.status === "pending" ? <Text style={styles.pending}>Este valor ainda não compõe os saldos efetivados.</Text> : null}
              {item.kind === "expense" && (item.personal_amount !== undefined || item.family_amount !== undefined) ?
                <Text style={styles.meta}>Pessoal {brl(item.personal_amount ?? 0)} · Família {brl(item.family_amount ?? 0)}</Text> : null}
              {!familyScope && item.status === "confirmed" && (item.kind === "income" || item.kind === "expense") ?
                <BigButton testID={`statement-edit-${item.id}`} title="Editar ou excluir" icon="pencil" variant="ghost" onPress={() => router.push(`../editar-lancamento?kind=${item.kind}&id=${encodeURIComponent(item.id)}`)} /> : null}
            </View>
            <Text style={[styles.amount, item.status === "pending" && styles.pendingAmount]}>{brl(item.amount)}</Text>
          </View>)}
          {statement.hasNextPage ? <BigButton testID="statement-load-more" title="Carregar mais" icon="chevron-down" variant="secondary" loading={statement.isFetchingNextPage} onPress={() => void statement.fetchNextPage()} /> : null}
        </View>}
      {!familyScope ? <View style={styles.audit} testID="statement-audit">
        <Text style={styles.auditTitle}>Alterações recentes</Text>
        {audit.isLoading ? <Loading text="Carregando auditoria..." /> : audit.isError ?
          <Text style={styles.meta}>Não foi possível carregar o histórico de alterações.</Text> :
          audit.data?.items.length ? audit.data.items.map((entry) => <View key={entry.audit_id} style={styles.auditRow} testID={`audit-${entry.audit_id}`}>
            <Text style={styles.description}>{entry.action === "updated" ? "Lançamento editado" : "Lançamento excluído"}</Text>
            <Text style={styles.meta}>{entry.transaction_kind === "income" ? "Entrada" : "Despesa"} · {new Date(entry.created_at).toLocaleString("pt-BR")}</Text>
            {entry.before_data?.description ? <Text style={styles.meta}>{entry.before_data.description}</Text> : null}
          </View>) : <Text style={styles.meta}>Nenhuma alteração registrada.</Text>}
      </View> : null}
      <BigButton testID="statement-return" title="Voltar" icon="arrow-left" variant="ghost" onPress={() => router.back()} />
    </ScrollView>
  </View>;
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: 16, paddingBottom: 12 },
  title: { fontFamily: FONT.xbold, fontSize: 26, color: c.onSurface },
  subtitle: { fontFamily: FONT.regular, fontSize: 16, color: c.muted },
  content: { paddingHorizontal: 16, gap: 12 },
  switchRow: { gap: 8 },
  list: { gap: 8 },
  audit: { gap: 8, paddingTop: 14 },
  auditTitle: { fontFamily: FONT.bold, fontSize: 18, color: c.onSurface },
  auditRow: { gap: 3, borderBottomWidth: 1, borderBottomColor: c.border, paddingVertical: 10 },
  row: { flexDirection: "row", alignItems: "flex-start", gap: 10, borderRadius: 16, borderWidth: 1, borderColor: c.border, backgroundColor: c.surfaceSecondary, padding: 14 },
  rowMain: { flex: 1, gap: 4 },
  description: { fontFamily: FONT.bold, fontSize: 16, color: c.onSurface },
  meta: { fontFamily: FONT.regular, fontSize: 13, color: c.muted },
  amount: { fontFamily: FONT.xbold, fontSize: 16, color: c.onSurface },
  pending: { fontFamily: FONT.regular, fontSize: 12, color: c.brandPrimary },
  pendingAmount: { color: c.brandPrimary },
  empty: { padding: 20, borderRadius: 16, backgroundColor: c.surfaceSecondary },
  emptyText: { fontFamily: FONT.regular, fontSize: 16, color: c.muted, textAlign: "center" },
}));
