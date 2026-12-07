export const HOMOLOGATION_SUPABASE_URL = "https://bnsfkddqdcjctcjllkxc.supabase.co";

export function isHomologationAuthEnabled() {
  const configured = process.env.EXPO_PUBLIC_HOMOLOGATION_AUTH?.trim().toLowerCase() === "true";
  const configuredUrl = process.env.EXPO_PUBLIC_SUPABASE_URL?.replace(/\/$/, "");
  // Local password login is explicitly opt-in and limited to loopback.
  const local = configuredUrl === "http://127.0.0.1:54321" || configuredUrl === "http://localhost:54321";
  return configured && (configuredUrl === HOMOLOGATION_SUPABASE_URL || local);
}
