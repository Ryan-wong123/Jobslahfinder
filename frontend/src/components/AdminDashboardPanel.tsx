"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  apiFetch,
  formatDateTime,
  type AdminAuditLog,
  type AdminAuditLogListResponse,
  type AdminHealth,
  type AdminUserListResponse,
  type User
} from "@/lib/api";
import { FormMessage } from "./FormControls";

type UserActionState = Record<number, boolean>;
const SUMMARY_USERS = 8;
const SUMMARY_AUDIT = 10;
const FULL_PAGE_SIZE = 50; // the API's maximum page size
const auditEventOptions = [
  { value: "auth.2fa_setup", label: "2FA setup" },
  { value: "auth.2fa_verify", label: "2FA verification" },
  { value: "auth.login", label: "Login" },
  { value: "auth.logout", label: "Logout" },
  { value: "auth.password_change", label: "Password change" },
  { value: "auth.password_reset_request", label: "Password reset request" },
  { value: "auth.password_reset_confirm", label: "Password reset complete" },
  { value: "account.update", label: "Account update" },
  { value: "account.profile_update", label: "Profile update" },
  { value: "account.deletion_request", label: "Account deletion request" },
  { value: "account.deletion", label: "Account deletion" },
  { value: "authorization.denied", label: "Access denied" },
  { value: "admin.user.update", label: "Admin user update" }
] as const;
const auditEventValues = new Set<string>(auditEventOptions.map((option) => option.value));

function statusClass(status: string): string {
  if (status === "SUCCESS" || status === "ok") {
    return "border-teal-200 bg-teal-50 text-teal-800";
  }
  if (status === "FAILED" || status === "FAILURE" || status === "DENIED" || status === "unavailable") {
    return "border-red-200 bg-red-50 text-red-700";
  }
  return "border-zinc-200 bg-zinc-50 text-zinc-700";
}

// An erased account stays as an anonymised placeholder until retention removes it; it can no longer be changed.
function isErased(email: string): boolean {
  return email.endsWith("@deleted.invalid");
}

function pill(label: string, tone: string) {
  return <span className={`rounded border px-2 py-1 text-xs font-medium ${statusClass(tone)}`}>{label}</span>;
}

function formatAuditEventLabel(eventType: string): string {
  return eventType
    .split(".")
    .map((part) => part.replace(/_/g, " "))
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatAuditDetailKey(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function formatAuditTargetType(targetType: string): string {
  return targetType.replace(/_/g, " ").replace(/\b\w/g, (character) => character.toUpperCase());
}

function isAuditDetailObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function auditValueToText(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "None";
  }
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (Array.isArray(value)) {
    return value.map((item) => auditValueToText(item)).join(", ");
  }
  if (isAuditDetailObject(value)) {
    return Object.entries(value)
      .map(([key, nestedValue]) => `${formatAuditDetailKey(key)}: ${auditValueToText(nestedValue)}`)
      .join(", ");
  }
  return String(value);
}

function formatAuditActor(log: AdminAuditLog): string {
  const adminEmail = log.details_json?.admin_email;
  if (typeof adminEmail === "string" && adminEmail) {
    return adminEmail;
  }
  if (log.user_id) {
    return `User ${log.user_id}`;
  }
  return "System";
}

function formatAuditTarget(log: AdminAuditLog): string {
  if (!log.target_type) {
    return "Platform";
  }
  const targetType = formatAuditTargetType(log.target_type);
  return log.target_id ? `${targetType} #${log.target_id}` : targetType;
}

function formatAuditAction(log: AdminAuditLog): string {
  if (log.event_type === "authorization.denied") {
    return "Access denied";
  }
  if (log.event_type === "account.update") {
    return "Account updated";
  }
  if (log.event_type === "account.profile_update") {
    return "Profile updated";
  }
  if (log.event_type.startsWith("auth.")) {
    return formatAuditEventLabel(log.event_type.replace("auth.", ""));
  }
  if (log.event_type.startsWith("admin.")) {
    return formatAuditEventLabel(log.event_type.replace("admin.", ""));
  }
  return formatAuditEventLabel(log.event_type);
}

function auditContextItems(log: AdminAuditLog): Array<{ label: string; value: string }> {
  const details = log.details_json ?? {};
  const hiddenKeys = new Set(["admin_email", "admin_role", "auth_source", "change_count", "changes"]);
  const items = Object.entries(details)
    .filter(([key, value]) => !hiddenKeys.has(key) && value !== null && value !== undefined && value !== "")
    .map(([key, value]) => ({ label: formatAuditDetailKey(key), value: auditValueToText(value) }));

  if (log.details_json?.admin_role && typeof log.details_json.admin_role === "string") {
    items.unshift({ label: "Role", value: log.details_json.admin_role });
  }
  return items;
}

function auditChangeSummaries(details: Record<string, unknown> | null): string[] {
  const changes = details?.changes;
  if (!Array.isArray(changes)) {
    return [];
  }
  return changes
    .map((change) => {
      if (isAuditDetailObject(change) && typeof change.summary === "string") {
        return change.summary;
      }
      return auditValueToText(change);
    })
    .filter(Boolean)
    .slice(0, 5);
}

function AuditDetails({ log }: { log: AdminAuditLog }) {
  const contextItems = auditContextItems(log);
  const changeSummaries = auditChangeSummaries(log.details_json);
  if (contextItems.length === 0 && changeSummaries.length === 0) {
    return null;
  }

  return (
    <details className="group rounded border border-zinc-200 bg-white">
      <summary className="cursor-pointer list-none px-3 py-2 text-xs font-medium text-zinc-700 transition hover:bg-zinc-50">
        <span className="inline-flex items-center gap-2">
          <span className="text-zinc-950">View Details</span>
          <span className="text-zinc-400 group-open:hidden">+</span>
          <span className="hidden text-zinc-400 group-open:inline">-</span>
        </span>
      </summary>
      <div className="grid gap-3 border-t border-zinc-200 bg-zinc-50 p-3">
        {changeSummaries.length ? (
          <ul className="grid gap-1 text-xs text-zinc-700">
            {changeSummaries.map((summary, index) => (
              <li key={`${summary}-${index}`} className="rounded border border-zinc-200 bg-white px-2 py-1">
                {summary}
              </li>
            ))}
          </ul>
        ) : null}
        {contextItems.length ? (
          <dl className="grid gap-2 sm:grid-cols-2">
            {contextItems.slice(0, 6).map((item) => (
              <div key={item.label} className="min-w-0">
                <dt className="text-[11px] font-medium uppercase text-zinc-500">{item.label}</dt>
                <dd className={`mt-0.5 text-xs text-zinc-800 ${item.label === "Error" ? "break-words" : "truncate"}`} title={item.value}>{item.value}</dd>
              </div>
            ))}
          </dl>
        ) : null}
      </div>
    </details>
  );
}

async function fetchAdminData() {
  const [currentUser, currentHealth, currentUsers, currentAuditLogs] = await Promise.all([
    apiFetch<User>("/me"),
    apiFetch<AdminHealth>("/admin/health"),
    apiFetch<AdminUserListResponse>("/admin/users?page=1&page_size=8"),
    apiFetch<AdminAuditLogListResponse>("/admin/audit-logs?page=1&page_size=10")
  ]);
  return { currentUser, currentHealth, currentUsers, currentAuditLogs };
}

export function AdminDashboardPanel() {
  const [user, setUser] = useState<User | null>(null);
  const [health, setHealth] = useState<AdminHealth | null>(null);
  const [users, setUsers] = useState<AdminUserListResponse | null>(null);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogListResponse | null>(null);
  const [usersFull, setUsersFull] = useState(false);
  const [usersPage, setUsersPage] = useState(1);
  const [auditFull, setAuditFull] = useState(false);
  const [auditPage, setAuditPage] = useState(1);
  const [auditEventFilter, setAuditEventFilter] = useState("");
  const [auditOutcomeFilter, setAuditOutcomeFilter] = useState("");
  const [auditFromFilter, setAuditFromFilter] = useState("");
  const [auditToFilter, setAuditToFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [updatingUser, setUpdatingUser] = useState<UserActionState>({});
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadUsers(full: boolean, page: number) {
    const size = full ? FULL_PAGE_SIZE : SUMMARY_USERS;
    setUsers(await apiFetch<AdminUserListResponse>(`/admin/users?page=${page}&page_size=${size}`));
    setUsersFull(full);
    setUsersPage(page);
  }

  /** Validates the audit filters and returns the query string for one page, or null (after showing why). */
  function buildAuditQuery(page: number, full: boolean): string | null {
    const eventFilter = auditEventFilter.trim();
    if (eventFilter && !auditEventValues.has(eventFilter)) {
      setError("Choose a valid audit event.");
      return null;
    }
    if (auditOutcomeFilter && !["SUCCESS", "FAILURE", "DENIED"].includes(auditOutcomeFilter)) {
      setError("Choose a valid audit outcome.");
      return null;
    }
    if (auditFromFilter && Number.isNaN(new Date(auditFromFilter).getTime())) {
      setError("Choose a valid start date.");
      return null;
    }
    if (auditToFilter && Number.isNaN(new Date(auditToFilter).getTime())) {
      setError("Choose a valid end date.");
      return null;
    }
    if (auditFromFilter && auditToFilter && new Date(auditFromFilter) > new Date(auditToFilter)) {
      setError("Start date must be before end date.");
      return null;
    }
    const query = new URLSearchParams({ page: String(page), page_size: String(full ? FULL_PAGE_SIZE : SUMMARY_AUDIT) });
    if (eventFilter) {
      query.set("event_type", eventFilter);
    }
    if (auditOutcomeFilter) {
      query.set("outcome", auditOutcomeFilter);
    }
    if (auditFromFilter) {
      query.set("created_from", new Date(auditFromFilter).toISOString());
    }
    if (auditToFilter) {
      query.set("created_to", new Date(auditToFilter).toISOString());
    }
    return query.toString();
  }

  async function loadAudit(full: boolean, page: number) {
    setMessage(null);
    setError(null);
    const query = buildAuditQuery(page, full);
    if (query === null) {
      return;
    }
    try {
      setAuditLogs(await apiFetch<AdminAuditLogListResponse>(`/admin/audit-logs?${query}`));
      setAuditFull(full);
      setAuditPage(page);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load audit logs.");
    }
  }

  useEffect(() => {
    let active = true;
    fetchAdminData()
      .then((data) => {
        if (active) {
          setUser(data.currentUser);
          setHealth(data.currentHealth);
          setUsers(data.currentUsers);
          setAuditLogs(data.currentAuditLogs);
        }
      })
      .catch((caught) => {
        if (active) {
          setError(caught instanceof Error ? caught.message : "Unable to load admin dashboard.");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  async function deleteUser(target: User) {
    setUpdatingUser((current) => ({ ...current, [target.id]: true }));
    setMessage(null);
    setError(null);
    try {
      await apiFetch<void>(`/admin/users/${target.id}`, { method: "DELETE" });
      setConfirmDeleteId(null);
      await loadUsers(usersFull, usersPage);
      await loadAudit(auditFull, auditPage);
      setMessage("Account deleted. All of that user's data was erased.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete user.");
    } finally {
      setUpdatingUser((current) => ({ ...current, [target.id]: false }));
    }
  }

  async function setUserActive(target: User, isActive: boolean) {
    setUpdatingUser((current) => ({ ...current, [target.id]: true }));
    setMessage(null);
    setError(null);
    try {
      await apiFetch<User>(`/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: isActive })
      });
      await loadUsers(usersFull, usersPage);
      await loadAudit(auditFull, auditPage);
      setMessage(`${target.email} ${isActive ? "activated" : "deactivated"}.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update user.");
    } finally {
      setUpdatingUser((current) => ({ ...current, [target.id]: false }));
    }
  }

  if (loading) {
    return <p className="text-sm text-zinc-600">Loading admin dashboard...</p>;
  }

  if (user?.role !== "ADMIN") {
    return (
      <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-semibold text-zinc-950">Admin</h1>
        <p className="mt-2 text-sm text-zinc-600">Access denied.</p>
        <Link className="mt-5 inline-block rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white" href="/">
          Back home
        </Link>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold text-zinc-950">Admin Dashboard</h1>
            <p className="mt-1 text-sm text-zinc-600">Manage users and review audit metadata.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link className="rounded border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100" href="/admin/data">
              Data platform
            </Link>
            <Link className="rounded border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100" href="/admin/guidance">
              Guide topics
            </Link>
            <Link className="rounded border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100" href="/account">
              Account
            </Link>
            <a className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800" href="/risk-engine/admin/dashboard">
              Risk Engine
            </a>
          </div>
        </div>
        <div className="mt-5 grid gap-3 md:grid-cols-3">
          <div className="rounded border border-zinc-200 p-4">
            <p className="text-xs uppercase text-zinc-500">Health</p>
            <ul className="mt-3 space-y-2">
              {[
                ["API", health?.status],
                ["Database", health?.database?.status],
                ["Redis", health?.redis?.status],
                ["Worker", health?.worker?.status]
              ].map(([label, status]) => (
                <li key={label} className="flex items-center justify-between gap-3 text-sm text-zinc-700">
                  <span>{label}</span>
                  {pill(status ?? "unknown", status ?? "unknown")}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded border border-zinc-200 p-4">
            <p className="text-xs uppercase text-zinc-500">Users</p>
            <p className="mt-2 text-xl font-semibold">{users?.total ?? 0}</p>
          </div>
          <div className="rounded border border-zinc-200 p-4">
            <p className="text-xs uppercase text-zinc-500">Audit</p>
            <p className="mt-2 text-xl font-semibold">{auditLogs?.total ?? 0}</p>
          </div>
        </div>
        <FormMessage message={message} tone="success" />
        <FormMessage message={error} tone="error" />
      </section>

      <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-zinc-950">Users</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-zinc-200 text-xs uppercase text-zinc-500">
                <th className="py-3 pr-4 font-medium">Email</th>
                <th className="py-3 pr-4 font-medium">Role</th>
                <th className="py-3 pr-4 font-medium">Status</th>
                <th className="py-3 pr-4 font-medium">Created</th>
                <th className="py-3 pr-4 font-medium">Last login</th>
                <th className="py-3 font-medium">Action</th>
              </tr>
            </thead>
            <tbody>
              {users?.items.length ? (
                users.items.map((item) => (
                  <tr key={item.id} className="border-b border-zinc-100">
                    <td className="py-3 pr-4 text-zinc-950">{item.email}</td>
                    <td className="py-3 pr-4 text-zinc-700">{item.role}</td>
                    <td className="py-3 pr-4">
                      {isErased(item.email)
                        ? pill("Deleted", "neutral")
                        : pill(item.is_active ? "Active" : "Inactive", item.is_active ? "SUCCESS" : "FAILED")}
                    </td>
                    <td className="py-3 pr-4 text-zinc-700">{formatDateTime(item.created_at)}</td>
                    <td className="py-3 pr-4 text-zinc-700">{formatDateTime(item.last_login_at)}</td>
                    <td className="py-3">
                      {isErased(item.email) ? (
                        <span className="text-sm text-zinc-500">Erased, no actions</span>
                      ) : (
                        <>
                          <button
                            className="rounded border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-900 disabled:cursor-not-allowed disabled:text-zinc-400"
                            disabled={item.id === user.id || Boolean(updatingUser[item.id])}
                            onClick={() => setUserActive(item, !item.is_active)}
                            type="button"
                          >
                            {item.is_active ? "Deactivate" : "Activate"}
                          </button>
                          <Link
                            className="ml-2 rounded border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-900"
                            href={`/admin/users/${item.id}`}
                          >
                            Details
                          </Link>
                          {item.role === "USER" ? (
                            confirmDeleteId === item.id ? (
                              <span className="ml-2 inline-flex items-center gap-2 text-sm text-red-800">
                                Erase this account and all its data permanently?
                                <button
                                  className="rounded bg-red-700 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
                                  disabled={Boolean(updatingUser[item.id])}
                                  onClick={() => deleteUser(item)}
                                  type="button"
                                >
                                  Confirm delete
                                </button>
                                <button
                                  className="rounded border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-900"
                                  onClick={() => setConfirmDeleteId(null)}
                                  type="button"
                                >
                                  Cancel
                                </button>
                              </span>
                            ) : (
                              <button
                                className="ml-2 rounded border border-red-300 px-3 py-2 text-sm font-medium text-red-800"
                                onClick={() => setConfirmDeleteId(item.id)}
                                type="button"
                              >
                                Delete account
                              </button>
                            )
                          ) : null}
                        </>
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td className="py-4 text-zinc-600" colSpan={6}>No users found.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <ListControls
          full={usersFull}
          page={usersPage}
          pageSize={users?.page_size ?? SUMMARY_USERS}
          shown={users?.items.length ?? 0}
          total={users?.total ?? 0}
          noun="users"
          onChange={(full, page) => void loadUsers(full, page).catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load users."))}
        />
      </section>

      <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-zinc-950">Audit Logs</h2>
            <p className="mt-1 text-sm text-zinc-600">{auditLogs?.total ?? 0} security event(s) found.</p>
          </div>
          {auditLogs?.items.length ? (
            <span className="rounded border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs font-medium text-zinc-600">
              {auditFull ? `Page ${auditPage}` : `Latest ${auditLogs.items.length}`}
            </span>
          ) : null}
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-[1.2fr_1fr_1fr_1fr_auto]">
          <label className="grid gap-1 text-xs font-medium uppercase text-zinc-500">
            Event
            <select
              className="rounded border border-zinc-300 px-3 py-2 text-sm font-normal normal-case text-zinc-950"
              onChange={(event) => setAuditEventFilter(event.target.value)}
              value={auditEventFilter}
            >
              <option value="">Any event</option>
              {auditEventOptions.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-xs font-medium uppercase text-zinc-500">
            Outcome
            <select
              className="rounded border border-zinc-300 px-3 py-2 text-sm font-normal normal-case text-zinc-950"
              onChange={(event) => setAuditOutcomeFilter(event.target.value)}
              value={auditOutcomeFilter}
            >
              <option value="">Any outcome</option>
              <option value="SUCCESS">SUCCESS</option>
              <option value="FAILURE">FAILURE</option>
              <option value="DENIED">DENIED</option>
            </select>
          </label>
          <label className="grid gap-1 text-xs font-medium uppercase text-zinc-500">
            From
            <input
              className="rounded border border-zinc-300 px-3 py-2 text-sm font-normal normal-case text-zinc-950"
              onChange={(event) => setAuditFromFilter(event.target.value)}
              type="datetime-local"
              value={auditFromFilter}
            />
          </label>
          <label className="grid gap-1 text-xs font-medium uppercase text-zinc-500">
            To
            <input
              className="rounded border border-zinc-300 px-3 py-2 text-sm font-normal normal-case text-zinc-950"
              onChange={(event) => setAuditToFilter(event.target.value)}
              type="datetime-local"
              value={auditToFilter}
            />
          </label>
          <button
            className="self-end rounded bg-zinc-950 px-5 py-2 text-sm font-medium text-white transition hover:bg-zinc-800"
            onClick={() => void loadAudit(auditFull, 1)}
            type="button"
          >
            Filter
          </button>
        </div>
        <div className="mt-5 overflow-x-auto rounded border border-zinc-200">
          <table className="w-full min-w-[760px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50 text-xs uppercase text-zinc-500">
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Outcome</th>
                <th className="px-4 py-3 font-medium">Actor</th>
                <th className="px-4 py-3 font-medium">Target</th>
                <th className="px-4 py-3 font-medium">When</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs?.items.length ? (
                auditLogs.items.map((log) => (
                  <tr key={log.id} className="border-b border-zinc-100 align-top last:border-b-0 hover:bg-zinc-50/70">
                    <td className="px-4 py-4">
                      <div className="min-w-0">
                        <p className="font-medium text-zinc-950">{formatAuditAction(log)}</p>
                        <p className="mt-1 break-words text-xs text-zinc-500">{log.event_type}</p>
                        <div className="mt-3">
                          <AuditDetails log={log} />
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-4">{pill(log.outcome, log.outcome)}</td>
                    <td className="px-4 py-4">
                      <span className="block max-w-40 truncate text-zinc-800" title={formatAuditActor(log)}>
                        {formatAuditActor(log)}
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className="block max-w-36 truncate text-zinc-800" title={formatAuditTarget(log)}>
                        {formatAuditTarget(log)}
                      </span>
                      <span className="mt-1 block text-xs text-zinc-500">Record #{log.id}</span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-4 text-zinc-700">{formatDateTime(log.created_at)}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td className="px-4 py-6 text-zinc-600" colSpan={5}>No audit logs found.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <ListControls
          full={auditFull}
          page={auditPage}
          pageSize={auditLogs?.page_size ?? SUMMARY_AUDIT}
          shown={auditLogs?.items.length ?? 0}
          total={auditLogs?.total ?? 0}
          noun="events"
          onChange={(full, page) => void loadAudit(full, page)}
        />
      </section>
    </div>
  );
}

/** "Show full list" button, and in full mode a pager. The summary view shows only the newest few rows. */
function ListControls({
  full,
  page,
  pageSize,
  shown,
  total,
  noun,
  onChange
}: {
  full: boolean;
  page: number;
  pageSize: number;
  shown: number;
  total: number;
  noun: string;
  onChange: (full: boolean, page: number) => void;
}) {
  const buttonClass =
    "rounded border border-zinc-300 px-3 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:cursor-not-allowed disabled:text-zinc-400";
  if (!full) {
    if (total <= shown) {
      return null;
    }
    return (
      <div className="mt-4">
        <button className={buttonClass} onClick={() => onChange(true, 1)} type="button">
          Show full list ({total} {noun})
        </button>
      </div>
    );
  }
  const pages = Math.max(1, Math.ceil(total / FULL_PAGE_SIZE));
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <button className={buttonClass} disabled={page <= 1} onClick={() => onChange(true, page - 1)} type="button">
        Previous
      </button>
      <span className="text-sm text-zinc-600">
        Page {page} of {pages} ({total} {noun})
      </span>
      <button className={buttonClass} disabled={page >= pages} onClick={() => onChange(true, page + 1)} type="button">
        Next
      </button>
      <button className={buttonClass} onClick={() => onChange(false, 1)} type="button">
        Show latest only
      </button>
    </div>
  );
}
