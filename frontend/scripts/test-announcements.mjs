import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(path, "utf8");
const api = read("../backend/server.py");
const migration = read("../supabase/migrations/20261207135757_scoped_announcements_and_reads.sql");
const feed = read("src/contribution-notifications.ts");
const screen = read("app/notificacoes.tsx");
const composer = read("app/comunicado.tsx");
const platform = read("app/platform-admin.tsx");
const layout = read("app/_layout.tsx");
const changeRequests = read("src/components/family-expense-change-requests.tsx");
const editScreen = read("app/editar-lancamento.tsx");
const familyScreen = read("app/(tabs)/familia.tsx");

assert.match(api, /@api_router\.get\("\/notifications"\)/);
assert.match(api, /@api_router\.post\("\/notifications\/\{notification_id\}\/read"\)/);
assert.match(api, /@api_router\.post\("\/family\/announcements"\)/);
assert.match(api, /@api_router\.post\("\/platform-admin\/announcements"\)/);
assert.match(api, /family_id": family_id/);
assert.match(migration, /publish_family_announcement/);
assert.match(migration, /publish_platform_announcement/);
assert.match(migration, /revoke all on public\.notification_reads from public,anon,authenticated,service_role/);
assert.match(feed, /api<AppNotification\[]>\("\/notifications"\)/);
assert.match(screen, /notifications\/\$\{encodeURIComponent\(eventId\)\}\/read/);
assert.match(screen, /family-announcement-create/);
assert.match(screen, /Aviso de vencimento/);
assert.match(composer, /announcement-title/);
assert.match(composer, /announcement-body/);
assert.match(platform, /platform-admin-announcements-open/);
assert.match(layout, /Stack\.Screen name="comunicado"/);
assert.match(editScreen, /family-expense-correction-request/);
assert.match(editScreen, /change-requests/);
assert.match(familyScreen, /FamilyExpenseChangeRequests/);
assert.match(changeRequests, /Aprovar correção/);
assert.match(changeRequests, /Recusar correção/);
assert.match(changeRequests, /parte pessoal e a descrição privada/);

console.log("Central, comunicados e pedidos de correção familiar verificados.");
