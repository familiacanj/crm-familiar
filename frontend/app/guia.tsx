import { useRouter } from "expo-router";
import { ScrollView, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "@/src/components/screen-header";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, FONT, Icon } from "@/src/ui";

type PreviewKind = "login" | "family-setup" | "home" | "accounts" | "family" | "year";

const GUIDE_STEPS: {
  number: string;
  title: string;
  body: string;
  tip: string;
  preview: PreviewKind;
}[] = [
  {
    number: "01",
    title: "Entre no aplicativo",
    body: "Toque em Entrar com Google e escolha sua conta. Se você recebeu um convite da família, abra o link do convite antes de entrar.",
    tip: "Cada pessoa usa a própria conta Google.",
    preview: "login",
  },
  {
    number: "02",
    title: "Crie ou acesse sua família",
    body: "No primeiro acesso sem convite, informe o nome da família e toque em Criar família. Quem recebeu um convite entra pelo link enviado pelo administrador.",
    tip: "Depois, confira os integrantes na aba Família.",
    preview: "family-setup",
  },
  {
    number: "03",
    title: "Comece pelo Início",
    body: "Escolha o mês e alterne entre Finanças da Família e Minhas Finanças. Essa tela mostra um resumo do dinheiro e das despesas daquele período.",
    tip: "Use as setas do calendário para mudar o mês.",
    preview: "home",
  },
  {
    number: "04",
    title: "Anote o que entrou e saiu",
    body: "Na aba Contas, escolha Entrada ou Saída e informe valor e data. Para uma despesa, selecione se foi pessoal, da casa ou dividida entre os dois.",
    tip: "Se a despesa foi compartilhada, indique quanto corresponde à casa.",
    preview: "accounts",
  },
  {
    number: "05",
    title: "Organize as contas da casa",
    body: "Na aba Família, o proprietário ou administrador pode gerenciar o orçamento da casa e convidar integrantes. Os pagamentos lançados em Contas aparecem como realizados.",
    tip: "Planejado é a previsão; realizado é o que já foi anotado como gasto.",
    preview: "family",
  },
  {
    number: "06",
    title: "Acompanhe o ano",
    body: "Na aba Ano, veja entradas, saídas e a evolução mês a mês. Você também pode abrir os relatórios e baixar arquivos quando precisar.",
    tip: "Se aparecer uma tela de proteção, siga as instruções para criar ou informar a senha dos relatórios.",
    preview: "year",
  },
];

const TABS = [
  { label: "Início", icon: "home" },
  { label: "Contas", icon: "cash-multiple" },
  { label: "Ano", icon: "chart-bar" },
  { label: "Família", icon: "account-group" },
] as const;

export default function Guide() {
  const styles = useStyles();
  const { colors } = useTheme();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const wide = width >= 760;

  return (
    <View style={styles.root} testID="guide-screen">
      <ScreenHeader title="Conheça o Aplicativo" testID="guide" />
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={[styles.scrollContent, { paddingBottom: insets.bottom + 28 }]}
        showsVerticalScrollIndicator={false}
      >
        <View style={[styles.content, { maxWidth: wide ? 940 : 560 }]}>
          <View style={styles.hero}>
            <View style={styles.heroIcon}>
              <Icon name="home-heart" size={32} color={colors.brandPrimary} />
            </View>
            <Text style={styles.kicker}>GUIA RÁPIDO</Text>
            <Text style={styles.heroTitle}>Organize as finanças da família, um passo de cada vez.</Text>
            <Text style={styles.heroBody}>
              Não precisa conhecer termos complicados. Este guia mostra onde tocar e o que fazer em cada parte do CRM.
            </Text>
          </View>

          <View style={styles.intro}>
            <Icon name="gesture-tap" size={24} color={colors.brandPrimary} />
            <Text style={styles.introText}>Siga os passos no seu ritmo. Você pode voltar a esta página sempre que surgir uma dúvida.</Text>
          </View>

          <View style={styles.steps} testID="guide-steps">
            {GUIDE_STEPS.map((step) => (
              <View key={step.number} style={[styles.stepCard, wide && styles.stepCardWide]} testID={`guide-step-${step.number}`}>
                <View style={[styles.previewColumn, wide && styles.previewColumnWide]}>
                  <MiniAppPreview kind={step.preview} />
                </View>
                <View style={styles.stepCopy}>
                  <Text style={styles.stepNumber}>PASSO {step.number}</Text>
                  <Text style={styles.stepTitle}>{step.title}</Text>
                  <Text style={styles.stepBody}>{step.body}</Text>
                  <View style={styles.tip}>
                    <Icon name="lightbulb-on-outline" size={20} color={colors.brandPrimary} />
                    <Text style={styles.tipText}>{step.tip}</Text>
                  </View>
                </View>
              </View>
            ))}
          </View>

          <View style={styles.noteCard}>
            <View style={styles.noteHeading}>
              <Icon name="scale-balance" size={25} color={colors.brandPrimary} />
              <Text style={styles.noteTitle}>Planejado e realizado são diferentes</Text>
            </View>
            <Text style={styles.noteBody}>
              O valor planejado é uma previsão para o mês. O realizado soma os gastos que as pessoas registraram. Um pagamento da conta de luz, por exemplo, entra no realizado; não precisa ser lançado de novo no orçamento.
            </Text>
          </View>

          <View style={styles.finishCard}>
            <Text style={styles.finishTitle}>Pronto para começar?</Text>
            <Text style={styles.finishBody}>Volte à tela de entrada e acesse o CRM Familiar.</Text>
            <BigButton
              testID="guide-back-to-login"
              title="Voltar para entrar"
              icon="arrow-left"
              onPress={() => router.replace("/login")}
            />
          </View>

          <Text style={styles.disclaimer}>As telas desta página são ilustrações. Os nomes e valores mostrados são apenas exemplos.</Text>
        </View>
      </ScrollView>
    </View>
  );
}

function MiniAppPreview({ kind }: { kind: PreviewKind }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const hasTabs = kind !== "login" && kind !== "family-setup";
  const screenTitles: Record<PreviewKind, string> = {
    login: "Acesse sua conta",
    "family-setup": "Criar família",
    home: "Resumo de novembro",
    accounts: "Contas",
    family: "Minha família",
    year: "Resumo do ano",
  };
  const activeTab: Partial<Record<PreviewKind, string>> = {
    home: "Início",
    accounts: "Contas",
    family: "Família",
    year: "Ano",
  };

  return (
    <View style={styles.preview} accessibilityLabel={`Ilustração da tela ${screenTitles[kind]}, com dados fictícios`}>
      <View style={styles.previewTop}>
        <View style={styles.previewBrandMark}><Icon name="home-heart" size={17} color={colors.onBrandPrimary} /></View>
        <Text style={styles.previewBrand}>CRM FAMILIAR</Text>
        <View style={styles.previewTopSpacer} />
        <Icon name="dots-horizontal" size={22} color={colors.muted} />
      </View>
      <Text style={styles.previewTitle}>{screenTitles[kind]}</Text>
      <PreviewContent kind={kind} />
      {hasTabs ? (
        <View style={styles.previewTabs}>
          {TABS.map((tab) => {
            const selected = activeTab[kind] === tab.label;
            return (
              <View key={tab.label} style={[styles.previewTab, selected && styles.previewTabSelected]}>
                <Icon name={tab.icon} size={16} color={selected ? colors.brandPrimary : colors.muted} />
                <Text style={[styles.previewTabLabel, selected && styles.previewTabLabelSelected]}>{tab.label}</Text>
              </View>
            );
          })}
        </View>
      ) : null}
      <Text style={styles.previewCaption}>EXEMPLO ILUSTRATIVO</Text>
    </View>
  );
}

function PreviewContent({ kind }: { kind: PreviewKind }) {
  const styles = useStyles();
  const { colors } = useTheme();

  if (kind === "login") {
    return (
      <View style={styles.previewStack}>
        <Text style={styles.previewMuted}>Organização financeira para a sua família</Text>
        <View style={styles.previewAction}>
          <Icon name="google" size={18} color={colors.onBrandPrimary} />
          <Text style={styles.previewActionText}>Entrar com Google</Text>
        </View>
      </View>
    );
  }

  if (kind === "family-setup") {
    return (
      <View style={styles.previewStack}>
        <Text style={styles.previewLabel}>Nome da família</Text>
        <View style={styles.previewInput}><Text style={styles.previewInputText}>Família Exemplo</Text></View>
        <View style={styles.previewAction}><Text style={styles.previewActionText}>Criar família</Text></View>
      </View>
    );
  }

  if (kind === "home") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMonth}><Icon name="calendar-month" size={15} color={colors.onBrandSecondary} /><Text style={styles.previewMonthText}>NOVEMBRO 2026</Text></View>
        <View style={styles.previewSwitch}>
          <Text style={styles.previewSwitchOn}>Finanças da Família</Text>
          <Text style={styles.previewSwitchOff}>Minhas Finanças</Text>
        </View>
        <View style={styles.previewMetrics}>
          <Metric label="Entrou" value="R$ 4.200" />
          <Metric label="Saiu" value="R$ 1.180" />
        </View>
      </View>
    );
  }

  if (kind === "accounts") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewSwitch}>
          <Text style={styles.previewSwitchOff}>Entrada</Text>
          <Text style={styles.previewSwitchOn}>Saída</Text>
        </View>
        <View style={styles.previewInput}><Text style={styles.previewLabel}>Valor · R$ 280,00</Text></View>
        <View style={styles.previewScope}><Icon name="home-outline" size={15} color={colors.brandPrimary} /><Text style={styles.previewScopeText}>Despesa da casa</Text></View>
      </View>
    );
  }

  if (kind === "family") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMember}><View style={styles.previewAvatar}><Text style={styles.previewAvatarText}>A</Text></View><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Ana Exemplo</Text><Text style={styles.previewMuted}>Proprietária</Text></View></View>
        <View style={styles.previewAction}><Icon name="account-plus" size={17} color={colors.onBrandPrimary} /><Text style={styles.previewActionText}>Gerar convite</Text></View>
        <Text style={styles.previewLinkText}>Gerenciar orçamento familiar</Text>
      </View>
    );
  }

  return (
    <View style={styles.previewStack}>
      <Text style={styles.previewMuted}>Entradas e saídas ao longo do ano</Text>
      <View style={styles.chart}>
        {[42, 68, 52, 88, 60, 76, 48, 92].map((height, index) => (
          <View key={index} style={styles.chartGroup}>
            <View style={[styles.chartBar, { height, backgroundColor: index % 2 === 0 ? colors.brandPrimary : colors.brandSecondary }]} />
            <View style={[styles.chartBarSmall, { height: Math.max(14, height * 0.55) }]} />
          </View>
        ))}
      </View>
      <View style={styles.previewMetrics}>
        <Metric label="Entradas" value="R$ 24.600" />
        <Metric label="Despesas" value="R$ 8.350" />
      </View>
    </View>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  const styles = useStyles();
  return (
    <View style={styles.metric}>
      <Text style={styles.metricLabel}>{label}</Text>
      <Text style={styles.metricValue}>{value}</Text>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  scroll: { flex: 1 },
  scrollContent: { paddingHorizontal: 16, paddingTop: 8 },
  content: { width: "100%", alignSelf: "center", gap: 16 },
  hero: { borderRadius: 28, padding: 22, backgroundColor: c.brandPrimary, gap: 8 },
  heroIcon: { width: 54, height: 54, borderRadius: 27, alignItems: "center", justifyContent: "center", backgroundColor: c.onBrandPrimary },
  kicker: { fontFamily: FONT.xbold, fontSize: 13, letterSpacing: 1.3, color: c.onBrandPrimary, opacity: 0.86 },
  heroTitle: { fontFamily: FONT.xbold, fontSize: 30, lineHeight: 36, color: c.onBrandPrimary },
  heroBody: { fontFamily: FONT.regular, fontSize: 17, lineHeight: 24, color: c.onBrandPrimary },
  intro: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 4 },
  introText: { flex: 1, fontFamily: FONT.regular, fontSize: 16, lineHeight: 22, color: c.onSurface },
  steps: { gap: 14 },
  stepCard: { borderRadius: 24, padding: 14, gap: 12, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  stepCardWide: { flexDirection: "row", alignItems: "center", padding: 18, gap: 20 },
  previewColumn: { width: "100%" },
  previewColumnWide: { flex: 0.85, maxWidth: 340 },
  stepCopy: { flex: 1, gap: 7 },
  stepNumber: { fontFamily: FONT.xbold, fontSize: 13, letterSpacing: 1, color: c.brandPrimary },
  stepTitle: { fontFamily: FONT.xbold, fontSize: 23, lineHeight: 29, color: c.onSurface },
  stepBody: { fontFamily: FONT.regular, fontSize: 16, lineHeight: 23, color: c.onSurface },
  tip: { flexDirection: "row", alignItems: "flex-start", gap: 7, marginTop: 3, padding: 10, borderRadius: 14, backgroundColor: c.successSoft },
  tipText: { flex: 1, fontFamily: FONT.bold, fontSize: 14, lineHeight: 20, color: c.onSurface },
  preview: { borderRadius: 18, padding: 12, gap: 8, backgroundColor: c.surface, borderWidth: 1, borderColor: c.border, overflow: "hidden" },
  previewTop: { flexDirection: "row", alignItems: "center", gap: 6 },
  previewBrandMark: { width: 24, height: 24, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: c.brandPrimary },
  previewBrand: { fontFamily: FONT.xbold, fontSize: 10, letterSpacing: 0.8, color: c.muted },
  previewTopSpacer: { flex: 1 },
  previewTitle: { fontFamily: FONT.xbold, fontSize: 20, color: c.onSurface, marginTop: 2 },
  previewStack: { gap: 8, minHeight: 96 },
  previewMuted: { fontFamily: FONT.regular, fontSize: 12, lineHeight: 17, color: c.muted },
  previewLabel: { fontFamily: FONT.bold, fontSize: 12, color: c.onSurface },
  previewAction: { minHeight: 38, borderRadius: 20, paddingHorizontal: 12, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 7, backgroundColor: c.brandPrimary },
  previewActionText: { fontFamily: FONT.xbold, fontSize: 12, color: c.onBrandPrimary },
  previewInput: { minHeight: 38, borderRadius: 12, justifyContent: "center", paddingHorizontal: 10, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.borderStrong },
  previewInputText: { fontFamily: FONT.bold, fontSize: 13, color: c.onSurface },
  previewMonth: { minHeight: 34, borderRadius: 18, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 5, backgroundColor: c.brandSecondary },
  previewMonthText: { fontFamily: FONT.xbold, fontSize: 11, color: c.onBrandSecondary },
  previewSwitch: { flexDirection: "row", alignItems: "center", gap: 6 },
  previewSwitchOn: { flex: 1, overflow: "hidden", textAlign: "center", fontFamily: FONT.bold, fontSize: 10, color: c.onBrandPrimary, backgroundColor: c.brandPrimary, borderRadius: 12, paddingHorizontal: 6, paddingVertical: 7 },
  previewSwitchOff: { flex: 1, overflow: "hidden", textAlign: "center", fontFamily: FONT.bold, fontSize: 10, color: c.onSurface, backgroundColor: c.surfaceTertiary, borderRadius: 12, paddingHorizontal: 6, paddingVertical: 7 },
  previewMetrics: { flexDirection: "row", gap: 7 },
  metric: { flex: 1, gap: 2, padding: 8, borderRadius: 12, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  metricLabel: { fontFamily: FONT.regular, fontSize: 11, color: c.muted },
  metricValue: { fontFamily: FONT.xbold, fontSize: 14, color: c.onSurface },
  previewScope: { minHeight: 34, flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 10, borderRadius: 12, backgroundColor: c.successSoft },
  previewScopeText: { fontFamily: FONT.bold, fontSize: 12, color: c.onSurface },
  previewMember: { flexDirection: "row", alignItems: "center", gap: 8, padding: 8, borderRadius: 12, backgroundColor: c.surfaceSecondary },
  previewAvatar: { width: 30, height: 30, borderRadius: 15, alignItems: "center", justifyContent: "center", backgroundColor: c.brandSecondary },
  previewAvatarText: { fontFamily: FONT.xbold, fontSize: 14, color: c.onBrandSecondary },
  previewMemberCopy: { flex: 1 },
  previewMemberName: { fontFamily: FONT.xbold, fontSize: 12, color: c.onSurface },
  previewLinkText: { fontFamily: FONT.bold, fontSize: 12, textAlign: "center", color: c.brandPrimary },
  chart: { height: 80, paddingHorizontal: 8, paddingBottom: 2, flexDirection: "row", alignItems: "flex-end", justifyContent: "space-around", gap: 5, borderBottomWidth: 1, borderBottomColor: c.border },
  chartGroup: { height: "100%", flex: 1, flexDirection: "row", alignItems: "flex-end", justifyContent: "center", gap: 2 },
  chartBar: { width: 7, borderTopLeftRadius: 4, borderTopRightRadius: 4 },
  chartBarSmall: { width: 7, borderTopLeftRadius: 4, borderTopRightRadius: 4, backgroundColor: c.brandSecondary },
  previewTabs: { flexDirection: "row", justifyContent: "space-between", borderTopWidth: 1, borderTopColor: c.border, paddingTop: 7, marginTop: 1 },
  previewTab: { alignItems: "center", justifyContent: "center", gap: 2, minWidth: 46, paddingHorizontal: 3, paddingVertical: 3, borderRadius: 8 },
  previewTabSelected: { backgroundColor: c.successSoft },
  previewTabLabel: { fontFamily: FONT.bold, fontSize: 9, color: c.muted },
  previewTabLabelSelected: { color: c.brandPrimary },
  previewCaption: { alignSelf: "flex-end", fontFamily: FONT.xbold, fontSize: 9, letterSpacing: 0.6, color: c.muted },
  noteCard: { padding: 18, borderRadius: 22, gap: 10, backgroundColor: c.warningSoft, borderWidth: 1, borderColor: c.border },
  noteHeading: { flexDirection: "row", alignItems: "center", gap: 8 },
  noteTitle: { flex: 1, fontFamily: FONT.xbold, fontSize: 20, color: c.onSurface },
  noteBody: { fontFamily: FONT.regular, fontSize: 16, lineHeight: 23, color: c.onSurface },
  finishCard: { padding: 18, borderRadius: 24, gap: 10, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  finishTitle: { fontFamily: FONT.xbold, fontSize: 24, color: c.onSurface },
  finishBody: { fontFamily: FONT.regular, fontSize: 16, color: c.muted },
  disclaimer: { fontFamily: FONT.regular, fontSize: 13, lineHeight: 19, textAlign: "center", color: c.muted, paddingHorizontal: 12 },
}));
