import { useRouter } from "expo-router";
import { useRef, useState } from "react";
import { ScrollView, Text, View, useWindowDimensions, type ScrollViewInstance } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ScreenHeader } from "@/src/components/screen-header";
import { makeStyles, useTheme } from "@/src/theme";
import { BigButton, FONT, Icon } from "@/src/ui";

type GuideProfile = "administrator" | "member";
type PreviewKind = "login" | "family-setup" | "home" | "accounts" | "family" | "year" | "invite" | "contribution" | "personal-pending" | "statement" | "correction" | "notifications" | "closing";
type GuideStep = { number: string; title: string; body: string; tip: string; preview: PreviewKind };

const ADMIN_STEPS: GuideStep[] = [
  { number: "01", title: "Entre no aplicativo", body: "Na tela de entrada, toque em Entrar com Google e escolha a conta que usará no CRM Familiar.", tip: "Cada pessoa deve entrar com a própria conta Google.", preview: "login" },
  { number: "02", title: "Crie sua família", body: "No primeiro acesso, informe o nome da família e toque em Criar família. Você poderá adicionar pessoas ou convidá-las depois.", tip: "A criação da família não obriga você a convidar alguém na mesma hora.", preview: "family-setup" },
  { number: "03", title: "Conheça a tela inicial", body: "No Início, escolha o mês e alterne entre Finanças da Família e Minhas Finanças para consultar os resumos disponíveis.", tip: "O saldo disponível da família considera o dinheiro efetivamente recebido e as despesas pagas pelo caixa.", preview: "home" },
  { number: "04", title: "Gerencie os integrantes", body: "Na aba Família, confira quem participa e, como proprietário ou administrador, gere um convite individual para outra pessoa entrar.", tip: "O convite é de uso único e vale por 24 horas.", preview: "family" },
  { number: "05", title: "Registre entradas e despesas", body: "Em Contas, escolha entrada ou saída, informe valor e data. Nas despesas, selecione se o gasto é pessoal, da casa ou dividido entre os dois.", tip: "Para uma despesa dividida, informe quanto pertence à família.", preview: "accounts" },
  { number: "06", title: "Confirme contribuições recebidas", body: "Quando alguém informar uma transferência para a família, ela fica pendente. Na aba Família, você pode confirmar ou recusar. Se recebeu dinheiro diretamente, registre quem contribuiu e o valor.", tip: "Só a confirmação registra a contribuição nos saldos efetivados.", preview: "contribution" },
  { number: "07", title: "Acompanhe o extrato", body: "Abra o extrato pessoal ou familiar para consultar as movimentações do mês e diferenciar itens pendentes dos valores já efetivados.", tip: "O extrato familiar não mostra as descrições privadas dos gastos pessoais de cada pessoa.", preview: "statement" },
  { number: "08", title: "Revise pedidos de correção", body: "Se um integrante pedir para corrigir a parte familiar de uma despesa, confira o motivo e os valores apresentados antes de aprovar ou recusar.", tip: "A decisão fica registrada e respeita o período financeiro aberto.", preview: "correction" },
  { number: "09", title: "Leia notificações e comunicados", body: "No ícone de notificações, acompanhe avisos de movimentações, vencimentos, decisões e comunicados. Proprietários e administradores também podem publicar comunicados da família.", tip: "Comunicados gerais são publicados pela administração do CRM.", preview: "notifications" },
  { number: "10", title: "Feche o mês e consulte relatórios", body: "Na área de orçamento familiar, o proprietário ou administrador pode fechar o mês. Na aba Ano, consulte o resumo anual e gere os relatórios disponíveis.", tip: "O fechamento do mês não pode ser desfeito. Confira os valores antes de confirmar.", preview: "closing" },
];

const MEMBER_STEPS: GuideStep[] = [
  { number: "01", title: "Entre com sua conta Google", body: "Toque em Entrar com Google e escolha a sua conta. Use uma conta própria, diferente da conta de outros integrantes.", tip: "Se recebeu um convite, abra o link antes de entrar.", preview: "login" },
  { number: "02", title: "Participe da família", body: "Abra o convite individual enviado pelo administrador, entre com Google e confirme sua participação. Depois, complete os dados solicitados no cadastro.", tip: "O convite vale por 24 horas e pode ser usado uma vez.", preview: "invite" },
  { number: "03", title: "Veja seu resumo", body: "No Início, alterne entre Finanças da Família e Minhas Finanças para consultar cada resumo. Você também pode escolher o mês que deseja ver.", tip: "O resumo familiar mostra os dados compartilhados da família.", preview: "home" },
  { number: "04", title: "Anote suas entradas e despesas pessoais", body: "Na aba Contas, escolha Entrada ou Saída, informe o valor e a data e registre os detalhes necessários para organizar suas finanças.", tip: "Lançamentos pessoais são separados das despesas da casa.", preview: "accounts" },
  { number: "05", title: "Registre quando pagar algo da casa", body: "Ao lançar uma despesa, escolha Despesa da casa ou divida o valor entre sua parte pessoal e a parte familiar.", tip: "Uma despesa paga por você aparece como gasto familiar, mas não aumenta o saldo em dinheiro do caixa.", preview: "family" },
  { number: "06", title: "Informe uma contribuição", body: "Se transferir dinheiro para o caixa familiar, registre a contribuição no aplicativo. Ela ficará aguardando o administrador confirmar o recebimento.", tip: "Enquanto estiver pendente, o valor ainda não entra no saldo efetivado da família.", preview: "contribution" },
  { number: "07", title: "Acompanhe pendências e saldo projetado", body: "No resumo de Minhas Finanças, os valores aguardando confirmação aparecem separados do saldo atual. O saldo projetado considera esses valores caso sejam confirmados.", tip: "Uma contribuição recusada não passa a compor os saldos efetivados.", preview: "personal-pending" },
  { number: "08", title: "Consulte seu extrato", body: "No extrato pessoal, confira as movimentações do mês, veja quais contribuições estão pendentes e consulte alterações recentes nos seus lançamentos.", tip: "Use o seletor para alternar entre o extrato pessoal e o familiar.", preview: "statement" },
  { number: "09", title: "Peça uma correção quando necessário", body: "Se a parte familiar de uma despesa que você registrou estiver incorreta, envie um pedido com o novo valor e uma explicação. O administrador decidirá o pedido.", tip: "O lançamento original continua igual até a decisão do administrador.", preview: "correction" },
  { number: "10", title: "Acompanhe notificações", body: "Consulte a Central de Notificações para ver atualizações de contribuições, decisões sobre correções, avisos de vencimento e comunicados da família ou do CRM.", tip: "Você pode marcar avisos como lidos.", preview: "notifications" },
];

const PROFILE_CONTENT: Record<GuideProfile, { title: string; description: string; steps: GuideStep[] }> = {
  administrator: { title: "Passo a passo do administrador", description: "Veja como organizar a família, acompanhar o caixa e cuidar das decisões administrativas.", steps: ADMIN_STEPS },
  member: { title: "Passo a passo do integrante", description: "Veja como participar da família, registrar seus movimentos e acompanhar contribuições e avisos.", steps: MEMBER_STEPS },
};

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
  const [profile, setProfile] = useState<GuideProfile | null>(null);
  const scrollRef = useRef<ScrollViewInstance | null>(null);
  const activeGuide = profile ? PROFILE_CONTENT[profile] : null;

  const chooseProfile = (nextProfile: GuideProfile) => {
    setProfile(nextProfile);
    scrollRef.current?.scrollTo({ y: 0, animated: true });
  };

  const returnToProfiles = () => {
    setProfile(null);
    scrollRef.current?.scrollTo({ y: 0, animated: true });
  };

  return (
    <View style={styles.root} testID="guide-screen">
      <ScreenHeader title="Conheça o Aplicativo" testID="guide" />
      <ScrollView
        ref={scrollRef}
        style={styles.scroll}
        contentContainerStyle={[styles.scrollContent, { paddingBottom: insets.bottom + 28 }]}
        showsVerticalScrollIndicator={false}
      >
        <View style={[styles.content, { maxWidth: wide ? 940 : 560 }]}>
          <View style={styles.hero}>
            <View style={styles.heroIcon}>
              <Icon name="home-heart" size={32} color={colors.brandPrimary} />
            </View>
            <Text style={styles.kicker}>GUIA DO CRM FAMILIAR</Text>
            <Text style={styles.heroTitle}>{activeGuide?.title ?? "Conheça o CRM Familiar"}</Text>
            <Text style={styles.heroBody}>
              {activeGuide?.description ?? "Aprenda como organizar as finanças da família de forma simples e prática."}
            </Text>
            {!activeGuide ? <Text style={styles.heroBody}>Escolha abaixo como você vai usar o aplicativo para ver o passo a passo ideal para o seu perfil.</Text> : null}
          </View>

          {!activeGuide ? (
            <View style={[styles.profileOptions, wide && styles.profileOptionsWide]} testID="guide-profile-options">
              <View style={styles.profileCard}>
                <View style={styles.profileIcon}><Icon name="shield-account" size={27} color={colors.brandPrimary} /></View>
                <Text style={styles.profileTitle}>Sou Administrador</Text>
                <Text style={styles.profileBody}>Criar a família, gerenciar integrantes e acompanhar o orçamento compartilhado.</Text>
                <BigButton testID="guide-select-administrator" title="Ver guia do administrador" icon="arrow-right" onPress={() => chooseProfile("administrator")} />
              </View>
              <View style={styles.profileCard}>
                <View style={styles.profileIcon}><Icon name="account-group" size={27} color={colors.brandPrimary} /></View>
                <Text style={styles.profileTitle}>Sou Integrante da Família</Text>
                <Text style={styles.profileBody}>Entrar pelo convite, registrar seus movimentos e acompanhar a família.</Text>
                <BigButton testID="guide-select-member" title="Ver guia do integrante" icon="arrow-right" variant="secondary" onPress={() => chooseProfile("member")} />
              </View>
            </View>
          ) : (
            <>
              <BigButton testID="guide-back-to-profiles" title="Escolher outro perfil" icon="arrow-left" variant="ghost" onPress={returnToProfiles} />
              <View style={styles.intro}>
                <Icon name="gesture-tap" size={24} color={colors.brandPrimary} />
                <Text style={styles.introText}>Siga os passos no seu ritmo. As telas abaixo são exemplos ilustrativos, sem dados reais.</Text>
              </View>
              <View style={styles.steps} testID={`guide-steps-${profile}`}>
                {activeGuide.steps.map((step) => (
                  <View key={step.number} style={[styles.stepCard, wide && styles.stepCardWide]} testID={`guide-step-${profile}-${step.number}`}>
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
              {profile === "administrator" ? <View style={styles.noteCard}>
                <View style={styles.noteHeading}>
                  <Icon name="scale-balance" size={25} color={colors.brandPrimary} />
                  <Text style={styles.noteTitle}>Planejado e realizado são diferentes</Text>
                </View>
                <Text style={styles.noteBody}>
                  O planejado é uma previsão. O realizado soma as despesas registradas. Se alguém pagou a conta de luz, ela aparece como gasto realizado; não é necessário lançá-la outra vez no orçamento.
                </Text>
              </View> : null}
              <BigButton testID="guide-back-to-profiles-bottom" title="Escolher outro perfil" icon="arrow-left" variant="secondary" onPress={returnToProfiles} />
            </>
          )}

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

          <Text style={styles.disclaimer}>As imagens e valores desta página são ilustrações fictícias. O guia não acessa dados de nenhuma família.</Text>
        </View>
      </ScrollView>
    </View>
  );
}

function MiniAppPreview({ kind }: { kind: PreviewKind }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const hasTabs = !["login", "family-setup", "invite"].includes(kind);
  const screenTitles: Record<PreviewKind, string> = {
    login: "Acesse sua conta",
    "family-setup": "Criar família",
    home: "Resumo de novembro",
    accounts: "Contas",
    family: "Minha família",
    year: "Resumo do ano",
    invite: "Convite para a família",
    contribution: "Contribuição familiar",
    "personal-pending": "Meu orçamento",
    statement: "Extrato do mês",
    correction: "Pedido de correção",
    notifications: "Notificações",
    closing: "Organização do mês",
  };
  const activeTab: Partial<Record<PreviewKind, string>> = {
    home: "Início",
    accounts: "Contas",
    family: "Família",
    year: "Ano",
    contribution: "Família",
    "personal-pending": "Início",
    statement: "Início",
    correction: "Contas",
    notifications: "Início",
    closing: "Ano",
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

  if (kind === "invite") {
    return (
      <View style={styles.previewStack}>
        <Text style={styles.previewMemberName}>Família Exemplo</Text>
        <Text style={styles.previewMuted}>Convite individual · válido por 24 horas</Text>
        <View style={styles.previewAction}><Text style={styles.previewActionText}>Entrar e completar cadastro</Text></View>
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

  if (kind === "contribution") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMember}><View style={styles.previewAvatar}><Text style={styles.previewAvatarText}>A</Text></View><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Ana Exemplo · R$ 280</Text><Text style={styles.previewMuted}>Aguardando confirmação</Text></View></View>
        <View style={styles.previewAction}><Icon name="check-circle" size={17} color={colors.onBrandPrimary} /><Text style={styles.previewActionText}>Confirmar recebimento</Text></View>
        <Text style={styles.previewMuted}>Exemplo fictício</Text>
      </View>
    );
  }

  if (kind === "personal-pending") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMetrics}>
          <Metric label="Saldo atual" value="R$ 1.240" />
          <Metric label="Aguardando" value="R$ 280" />
        </View>
        <View style={styles.previewScope}><Icon name="chart-timeline-variant" size={15} color={colors.brandPrimary} /><Text style={styles.previewScopeText}>Projetado após confirmação: R$ 960</Text></View>
      </View>
    );
  }

  if (kind === "statement") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMember}><Icon name="arrow-down-circle" size={20} color={colors.brandPrimary} /><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Salário</Text><Text style={styles.previewMuted}>Entrada · 05/11</Text></View><Text style={styles.previewMemberName}>R$ 2.400</Text></View>
        <View style={styles.previewMember}><Icon name="clock-outline" size={20} color={colors.brandSecondary} /><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Contribuição à família</Text><Text style={styles.previewMuted}>Aguardando confirmação</Text></View><Text style={styles.previewMemberName}>R$ 280</Text></View>
      </View>
    );
  }

  if (kind === "correction") {
    return (
      <View style={styles.previewStack}>
        <Text style={styles.previewLabel}>Despesa da casa · Mercado</Text>
        <View style={styles.previewMetrics}>
          <Metric label="Parte atual" value="R$ 180" />
          <Metric label="Solicitada" value="R$ 150" />
        </View>
        <Text style={styles.previewMuted}>Aguardando decisão do administrador</Text>
      </View>
    );
  }

  if (kind === "notifications") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMember}><Icon name="bell-outline" size={20} color={colors.brandPrimary} /><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Contribuição confirmada</Text><Text style={styles.previewMuted}>Movimentação familiar</Text></View></View>
        <View style={styles.previewMember}><Icon name="bullhorn-outline" size={20} color={colors.brandSecondary} /><View style={styles.previewMemberCopy}><Text style={styles.previewMemberName}>Aviso da família</Text><Text style={styles.previewMuted}>Comunicado</Text></View></View>
      </View>
    );
  }

  if (kind === "closing") {
    return (
      <View style={styles.previewStack}>
        <View style={styles.previewMonth}><Icon name="calendar-month" size={15} color={colors.onBrandSecondary} /><Text style={styles.previewMonthText}>NOVEMBRO · FAMÍLIA</Text></View>
        <View style={styles.previewMetrics}>
          <Metric label="Entradas" value="R$ 4.200" />
          <Metric label="Despesas" value="R$ 1.180" />
        </View>
        <Text style={styles.previewMuted}>Relatórios anuais em Ano</Text>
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
  profileOptions: { gap: 12 },
  profileOptionsWide: { flexDirection: "row", alignItems: "stretch" },
  profileCard: { flex: 1, borderRadius: 22, padding: 18, gap: 10, backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.border },
  profileIcon: { width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", backgroundColor: c.successSoft },
  profileTitle: { fontFamily: FONT.xbold, fontSize: 21, lineHeight: 27, color: c.onSurface },
  profileBody: { flex: 1, fontFamily: FONT.regular, fontSize: 15, lineHeight: 22, color: c.muted },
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
