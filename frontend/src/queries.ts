import { useQuery } from "@tanstack/react-query";

import { api, Bill, Family, FamilyFinancialSummary, FamilyMembership, FamilyReimbursement, Goal, MonthData, PeopleData } from "@/src/api";
import { queryClient } from "@/src/query-client";

export const useMonthData = (year: number, month: number) =>
  useQuery({ queryKey: ["month", year, month], queryFn: () => api<MonthData>(`/month/${year}/${month}`) });

export const useFamily = () => useQuery({ queryKey: ["family"], queryFn: () => api<Family>("/family") });
export const useMyFamilies = () => useQuery({ queryKey: ["families"], queryFn: () => api<FamilyMembership[]>("/families/mine") });

export const useFamilyFinancialSummary = (year: number, month: number) =>
  useQuery({ queryKey: ["family-financial-summary", year, month], queryFn: () => api<FamilyFinancialSummary>(`/family/financial-summary/${year}/${month}`) });

export const useFamilyReimbursements = (enabled = true) =>
  useQuery({ queryKey: ["family-reimbursements"], queryFn: () => api<FamilyReimbursement[]>("/family/reimbursements"), enabled });

export type YearData = {
  year: number;
  months: { month: number; income: number; expenses: number; planned_expenses: number; actual_expenses: number; fixed: number; variable: number; balance: number; actual_balance: number; status: string }[];
  totals: { income: number; expenses: number; planned_expenses: number; actual_expenses: number; balance: number; actual_balance: number; pct: number | null; actual_pct: number | null };
  breakdown: { id: string; name: string; icon: string; kind: string; value: number; actual_value: number; pct: number; actual_pct: number }[];
};
export type PersonalYearData = YearData;

export const useYearData = (year: number, enabled = true) =>
  useQuery({ queryKey: ["year", year], queryFn: () => api<YearData>(`/year/${year}`), enabled });

export const usePeople = (year: number) =>
  useQuery({ queryKey: ["people", year], queryFn: () => api<PeopleData>(`/people/${year}`) });

export const useGoals = () => useQuery({ queryKey: ["goals"], queryFn: () => api<Goal[]>("/goals") });

export function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export const useBills = () => {
  const date = todayISO();
  return useQuery({
    queryKey: ["bills", date],
    queryFn: () => api<{ has_due_days: boolean; bills: Bill[] }>(`/bills/upcoming?date=${date}&days=7`),
  });
};

export const invalidateAll = () =>
  Promise.all(
    ["month", "year", "family", "families", "people", "goals", "categories", "bills", "family-financial-summary", "family-reimbursements"].map((k) => queryClient.invalidateQueries({ queryKey: [k] })),
  );
