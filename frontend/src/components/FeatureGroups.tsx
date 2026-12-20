import Link from "next/link";
import { FEATURE_GROUPS, actionLabel, hrefFor } from "@/lib/features";

/** Every tool, grouped by purpose. Text is plain; nothing here comes from the server. */
export function FeatureGroups({ signedIn }: { signedIn: boolean }) {
  return (
    <div className="space-y-10">
      {FEATURE_GROUPS.map((group) => (
        <section key={group.id} aria-labelledby={`group-${group.id}`}>
          <h2 id={`group-${group.id}`} className="text-xl font-semibold text-zinc-950">
            {group.title}
          </h2>
          <p className="mt-1 text-sm text-zinc-600">{group.intro}</p>
          <ul className="mt-4 grid gap-4 md:grid-cols-2">
            {group.features.map((feature) => (
              <li key={feature.href} className="flex flex-col rounded border border-zinc-200 bg-white p-5 shadow-sm">
                <h3 className="text-base font-semibold text-zinc-950">{feature.title}</h3>
                <p className="mt-2 flex-1 text-sm leading-6 text-zinc-700">{feature.description}</p>
                <Link
                  href={hrefFor(feature, signedIn)}
                  className="mt-4 inline-block self-start rounded border border-zinc-300 px-3 py-1.5 text-sm font-medium text-zinc-900 hover:border-teal-700 hover:text-teal-800"
                >
                  {actionLabel(feature, signedIn)}
                  <span className="sr-only">: {feature.title}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
