import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

/** Mirrors `GET /me/ai-consent` (specs/001-job-search-companion/contracts/api.md). */
export type AiConsentStatus = {
  consented: boolean;
  notice_version: string | null;
  current_notice_version: string;
  consented_at: string | null;
  withdrawn_at: string | null;
  notice_text: string;
};

/** The exact `detail` every AI route returns, with no provider request made, when consent is missing. */
export const AI_CONSENT_REQUIRED = "AI consent required";

export type ConsentState = "none" | "granted" | "withdrawn" | "outdated";

/**
 * Where the user stands against the live notice:
 * none (never asked), granted (current), withdrawn (turned off), outdated (agreed to an older notice).
 */
export function consentState(status: AiConsentStatus): ConsentState {
  if (status.consented) {
    return "granted";
  }
  if (status.withdrawn_at) {
    return "withdrawn";
  }
  if (status.notice_version && status.notice_version !== status.current_notice_version) {
    return "outdated";
  }
  return "none";
}

/** True when an error thrown by `apiFetch` means "ask for AI consent first". */
export function isConsentRequiredError(error: unknown): boolean {
  return error instanceof Error && error.message === AI_CONSENT_REQUIRED;
}

export function fetchAiConsent(): Promise<AiConsentStatus> {
  return apiFetch<AiConsentStatus>("/me/ai-consent");
}

/** Grant consent to exactly the notice version the user was shown. */
export function grantAiConsent(noticeVersion: string): Promise<AiConsentStatus> {
  return apiFetch<AiConsentStatus>("/me/ai-consent", {
    method: "PUT",
    body: JSON.stringify({ consent: true, notice_version: noticeVersion })
  });
}

/** Withdraw consent: stops future AI requests; results the user already has are kept. */
export function withdrawAiConsent(noticeVersion: string): Promise<AiConsentStatus> {
  return apiFetch<AiConsentStatus>("/me/ai-consent", {
    method: "PUT",
    body: JSON.stringify({ consent: false, notice_version: noticeVersion })
  });
}

/**
 * Shared consent state for the settings panel and for any AI button that must ask first:
 * call `ensureConsent()` before an AI action; when it returns false, show `AiConsentDialog`.
 */
export function useAiConsent() {
  const [status, setStatus] = useState<AiConsentStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setStatus(await fetchAiConsent());
    } catch {
      setError("Unable to load your AI settings. Please try again.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const grant = useCallback(async (noticeVersion: string) => {
    setStatus(await grantAiConsent(noticeVersion));
  }, []);

  const withdraw = useCallback(async (noticeVersion: string) => {
    setStatus(await withdrawAiConsent(noticeVersion));
  }, []);

  const ensureConsent = useCallback(() => status?.consented === true, [status]);

  return { status, loading, error, refresh, grant, withdraw, ensureConsent };
}
