"use client";

import { useState } from "react";
import { linkHost } from "@/lib/applications";

/**
 * A saved link is shown as plain text. Opening it needs a click-through warning, and only then is a real anchor
 * rendered (new tab, no referrer, no opener, no search-engine credit). The platform never fetches the link.
 */
export function ExternalLink({ url }: { url: string }) {
  const [confirming, setConfirming] = useState(false);
  const host = linkHost(url);

  if (host === null) {
    return <span className="break-all text-sm text-zinc-700">{url}</span>;
  }
  return (
    <div className="text-sm">
      <p className="break-all text-zinc-700">{url}</p>
      {confirming ? (
        <div className="mt-2 rounded border border-amber-300 bg-amber-50 p-3 text-amber-900" role="alert">
          <p>
            You are leaving this site for <strong className="break-all">{host}</strong>. We have not checked this page
            and it is not part of this service. Only continue if you trust it.
          </p>
          <div className="mt-3 flex gap-2">
            <a
              className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white"
              href={url}
              target="_blank"
              rel="noopener noreferrer nofollow"
              onClick={() => setConfirming(false)}
            >
              Continue to {host}
            </a>
            <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => setConfirming(false)}>
              Stay here
            </button>
          </div>
        </div>
      ) : (
        <button className="mt-1 text-teal-800 underline" type="button" onClick={() => setConfirming(true)}>
          Open link
        </button>
      )}
    </div>
  );
}
