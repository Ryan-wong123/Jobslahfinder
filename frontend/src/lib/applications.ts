import { getApiBaseUrl } from "@/lib/api";

/** Mirrors specs/001-job-search-companion/contracts/api.md "Applications". */
export const STATUSES = ["SAVED", "APPLIED", "INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN"] as const;
export type ApplicationStatus = (typeof STATUSES)[number];

export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  SAVED: "Saved",
  APPLIED: "Applied",
  INTERVIEWING: "Interviewing",
  OFFER: "Offer",
  REJECTED: "Rejected",
  WITHDRAWN: "Withdrawn"
};

export type ApplicationSummary = {
  id: number;
  title: string;
  company: string;
  status: ApplicationStatus;
  link_url: string | null;
  location: string | null;
  salary_text: string | null;
  source_label: string | null;
  applied_on: string | null;
  interview_at: string | null;
  follow_up_at: string | null;
  follow_up_sent_at: string | null;
  reminder_due: boolean;
  /** Derived (never stored): APPLIED and no move for the user's threshold. Silence is not a rejection. */
  no_reply?: boolean;
  created_at: string;
  updated_at: string;
};

export type ApplicationEvent = {
  id: number;
  kind: "STATUS_CHANGE" | "NOTE" | "REMINDER_SENT" | "INTERVIEW_SET";
  body: string | null;
  from_status: ApplicationStatus | null;
  to_status: ApplicationStatus | null;
  created_at: string;
};

export type ApplicationDetail = ApplicationSummary & {
  posting_text: string | null;
  events: ApplicationEvent[];
  latest_fit_check_id: number | null;
  email_opt_in_prompt: boolean;
};

export type ApplicationPage = {
  items: ApplicationSummary[];
  page: number;
  page_size: number;
  total: number;
};

export type Board = {
  counts: Record<ApplicationStatus, number>;
  columns: Record<ApplicationStatus, ApplicationSummary[]>;
};

export type ApplicationInput = {
  title: string;
  company: string;
  link_url?: string | null;
  posting_text?: string | null;
  location?: string | null;
  salary_text?: string | null;
  source_label?: string | null;
  status?: ApplicationStatus;
  applied_on?: string | null;
  follow_up_at?: string | null;
  interview_at?: string | null;
  confirm_duplicate?: boolean;
  email_reminders_opt_in?: boolean;
};

/** Thrown for `409 Possible duplicate` so the form can offer the existing entry. */
export class DuplicateError extends Error {
  existingId: number;
  constructor(existingId: number) {
    super("Possible duplicate");
    this.existingId = existingId;
  }
}

export class AuthRequiredError extends Error {
  constructor() {
    super("Authentication required.");
  }
}

/**
 * Small request helper for the tracker. It differs from `apiFetch` only in handling `204 No Content` and keeping
 * the `existing_id` of a duplicate warning. Error text comes from the server's generic `detail`.
 */
export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store"
  });
  if (response.status === 204) {
    return undefined as T;
  }
  if (!response.ok) {
    let detail = "Something went wrong. Please try again.";
    let existingId: number | null = null;
    try {
      const body = (await response.json()) as { detail?: unknown; existing_id?: unknown };
      if (typeof body.detail === "string") {
        detail = body.detail;
      }
      if (typeof body.existing_id === "number") {
        existingId = body.existing_id;
      }
    } catch {
      /* keep the generic message */
    }
    if (response.status === 401) {
      throw new AuthRequiredError();
    }
    if (response.status === 409 && existingId !== null) {
      throw new DuplicateError(existingId);
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

/** Empty form strings become `null` so the server stores nothing rather than blanks. */
export function blankToNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

/** The host to show in the "you are leaving" warning. Never fetches anything; parsing only. */
export function linkHost(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" ? parsed.host : null;
  } catch {
    return null;
  }
}

export function toLocalInputValue(iso: string | null): string {
  if (!iso) {
    return "";
  }
  const date = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function fromLocalInputValue(value: string): string | null {
  return value === "" ? null : new Date(value).toISOString();
}
