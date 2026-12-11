import Link from "next/link";

export const metadata = { title: "Privacy notice" };

const sections: { title: string; body: string[] }[] = [
  {
    title: "What we store",
    body: [
      "Your account (email address, a hashed password, two-factor settings and sign-in times) and optional profile details.",
      "Resumes you upload and the skills, education and experience we extract from them.",
      "What you add to the tracker: jobs and the text you paste, links you keep as plain references, notes, status history, fit checks, drafts, interview preparation and your practice answers.",
      "Your search routine: weekly goal, reminder settings and wellbeing check-ins with any note you write.",
      "A security log of sign-ins and account changes (time, event, outcome, and for some events your IP address and browser). It never contains your notes, drafts, resume text or check-ins.",
    ],
  },
  {
    title: "What we never do",
    body: [
      "We do not collect jobs from other websites and we never open the links you save. A link is kept as text for you to click yourself.",
      "Administrators can manage accounts but cannot see your applications, notes, drafts, resume text or check-ins.",
      "We do not sell your data and we do not send anything to an employer for you.",
    ],
  },
  {
    title: "AI suggestions (only if you agree)",
    body: [
      "Fit-check tips, cover letters, short answers and interview practice use an outside AI service. They stay off until you agree, and you can turn them off any time in Account settings. The full notice and its version are shown when you turn them on, and your agreement is stored with that version.",
      "If you agree, we send only what a task needs: the job text you added, a short summary of your skills, education and years of experience, and any practice answer you submit. We never send your name, email address, phone number, home address, resume file or raw resume text. The provider processes requests on its own servers, which may be outside Singapore.",
      "Suggestions are drafts for you to edit. They are not guarantees, and nothing is submitted for you.",
    ],
  },
  {
    title: "How long we keep it",
    body: [
      "Your data stays until you delete your account.",
      "If you do not sign in for 12 months we email you a warning. If you still do not sign in during the next 30 days, we delete your account and its data.",
      "Deleting your account removes your data from the live system straight away. Backups are encrypted and are not edited, and they are removed after 14 days. Everything in the database at the time of a backup, including your wellbeing check-ins and their notes, can therefore remain in a backup for up to 14 days after you delete your account. Backups are not used for anything except recovering the service.",
      "Security log entries about a deleted account lose their IP address, browser and details at deletion. They, and the empty placeholder record of the account, are removed 12 months later.",
    ],
  },
  {
    title: "Your choices",
    body: [
      "Download a copy of your data (a ZIP with a readable data file and your resume files) from Account settings. You will be asked for your password.",
      "Delete your account from Account settings. This cannot be undone.",
      "Withdraw AI consent at any time; results you already have are kept until you delete them.",
    ],
  },
];

export default function PrivacyPage() {
  return (
    <section className="mx-auto min-h-screen max-w-3xl px-6 py-8">
      <Link href="/" className="text-sm font-semibold text-teal-700">
        Secure Job Platform
      </Link>
      <h1 className="mt-6 text-2xl font-semibold text-zinc-950">Privacy notice</h1>
      <p className="mt-2 text-sm text-zinc-600">
        This is a plain-language summary of how Job Search Companion handles your information.
      </p>
      {sections.map((section) => (
        <section key={section.title} className="mt-8" aria-labelledby={`h-${section.title.replace(/\W+/g, "-")}`}>
          <h2 id={`h-${section.title.replace(/\W+/g, "-")}`} className="text-lg font-semibold text-zinc-950">
            {section.title}
          </h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-6 text-zinc-700">
            {section.body.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      ))}
    </section>
  );
}
