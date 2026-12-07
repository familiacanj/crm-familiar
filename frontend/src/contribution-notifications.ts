import { useQuery } from "@tanstack/react-query";
import { api } from "@/src/api";
import { useAuth } from "@/src/auth";

export type AppNotification = {
  notification_id: string;
  kind: "contribution" | "platform_announcement" | "family_announcement" | "bill_due" | "financial_change";
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
};

export function useNotifications() {
  const { user } = useAuth();
  return useQuery({
    queryKey: ["notifications", user?.family_id, user?.user_id],
    queryFn: () => api<AppNotification[]>("/notifications"),
    enabled: !!user?.family_id && !!user?.user_id,
  });
}

export const useContributionNotifications = useNotifications;
