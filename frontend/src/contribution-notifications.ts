import { useQuery } from "@tanstack/react-query";
import { api } from "@/src/api";
import { useAuth } from "@/src/auth";

export type ContributionNotification = {
  event_id: string;
  contribution_id: string;
  event_type: "requested" | "confirmed" | "rejected";
  created_at: string;
  read_at: string | null;
};

export function useContributionNotifications() {
  const { user } = useAuth();
  return useQuery({
    queryKey: ["contribution-notices", user?.family_id, user?.user_id],
    queryFn: () => api<ContributionNotification[]>("/family/contributions/notifications"),
    enabled: !!user?.family_id && !!user?.user_id,
  });
}

export function contributionNotificationMessage(type: ContributionNotification["event_type"]): string {
  switch (type) {
    case "requested": return "Uma contribuição aguarda confirmação.";
    case "confirmed": return "Uma contribuição foi confirmada.";
    case "rejected": return "Uma contribuição foi recusada.";
    default: return "Atualização de contribuição.";
  }
}
