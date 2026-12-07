import { getApiBaseUrl } from "@/lib/api";

/** Ask for the ZIP (`POST /me/export`). Throws an Error with a user-safe message; returns the file to save. */
export async function requestDataExport(password: string): Promise<Blob> {
  const response = await fetch(`${getApiBaseUrl()}/me/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
    credentials: "include",
    cache: "no-store"
  });
  if (response.status === 403) {
    throw new Error("That password is not correct.");
  }
  if (response.status === 429) {
    throw new Error("You can download your data 3 times a day. Please try again tomorrow.");
  }
  if (!response.ok) {
    throw new Error("We could not prepare your download. Please try again.");
  }
  return response.blob();
}
