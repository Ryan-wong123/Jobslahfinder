/** The product's tools, grouped by what the person is trying to do. One list feeds the landing page, the signed-in dashboard and their tests. */
export type Feature = {
  title: string;
  description: string;
  href: string;
  /** True when the page works without signing in (everything else needs an account). */
  public?: boolean;
};

export type FeatureGroup = { id: string; title: string; intro: string; features: Feature[] };

export const FEATURE_GROUPS: FeatureGroup[] = [
  {
    id: "know",
    title: "Know where you stand",
    intro: "Before you decide anything, see what you are owed and what an offer is worth.",
    features: [
      {
        title: "Retrenchment rights check",
        description:
          "Enter your years of service and pay to see the advisory benefit range, whether the employer should notify the Ministry of Manpower, and your six-month window to bring a claim to TADM. Every rule shows its official source and the date it was checked.",
        href: "/rights"
      },
      {
        title: "Offer and salary check",
        description:
          "Compare a salary with official Ministry of Manpower wages for your occupation, estimate CPF and take-home pay, and see how many months your savings will last.",
        href: "/benchmarks"
      }
    ]
  },
  {
    id: "claim",
    title: "Claim the support you qualify for",
    intro: "Support schemes are spread over several agency pages with different conditions.",
    features: [
      {
        title: "Support Navigator",
        description:
          "Answer a few questions to see whether you may qualify for Jobseeker Support, SkillsFuture Level-Up, Mid-Career Pathways and GRIT, with the official page for each. Log your activities to follow the monthly Jobseeker Support points target.",
        href: "/support"
      }
    ]
  },
  {
    id: "track",
    title: "Run your job search",
    intro: "Keep every application in one place and know where each one stands.",
    features: [
      {
        title: "Application board",
        description:
          "Track each application from Saved to Offer. Paste a recruiter email and get a suggested stage that you confirm, and see which applications have had no reply yet (that is not a rejection).",
        href: "/board"
      },
      {
        title: "Add a job",
        description:
          "Paste a job posting, keep a link as a plain reference, or type the details. The site never opens or fetches a website for you.",
        href: "/applications/new"
      },
      {
        title: "Fit check and ranking",
        description: "Compare your resume with a posting to see matched skills and gaps, and rank your own tracked jobs.",
        href: "/applications/ranking"
      },
      {
        title: "My search in numbers",
        description:
          "Your replies, how long they took and how many applications you sent each week. With too few applications it shows counts instead of percentages.",
        href: "/insights/me"
      },
      {
        title: "Resume",
        description: "Upload a PDF or DOCX resume and edit the skills and experience taken from it.",
        href: "/resumes"
      },
      {
        title: "Routine",
        description: "Set a weekly goal, follow your streak and add optional check-ins. Nudges can be switched off.",
        href: "/routine"
      }
    ]
  },
  {
    id: "check",
    title: "Check before you commit",
    intro: "Job scams are common. A few minutes of checking can save money and personal data.",
    features: [
      {
        title: "Posting check",
        description:
          "Paste a job posting to see possible warning signs: requests for money, moving you to a private chat, an unnamed employer and pressure wording. It is a suggestion based on wording only and never says a posting is safe.",
        href: "/redflags"
      }
    ]
  },
  {
    id: "market",
    title: "Understand the market",
    intro: "General information from official sources, not advice about your own situation.",
    features: [
      {
        title: "Singapore job market",
        description:
          "Official Ministry of Manpower figures: how many retrenched residents are back in work after six and twelve months, by age and occupation, and how many vacancies there are for each unemployed person.",
        href: "/insights",
        public: true
      },
      {
        title: "Job-search guide",
        description: "Notice periods, CPF, work passes and salary norms in Singapore, with links to the official sources.",
        href: "/guide"
      }
    ]
  }
];

export const DATA_SOURCES = [
  { name: "Ministry of Manpower datasets on data.gov.sg", note: "Re-entry after retrenchment, resident occupational wages, job vacancies. Singapore Open Data Licence v1.0." },
  { name: "Official agency pages", note: "MOM, TADM, CPF Board and SkillsFuture rules, each stored with its source link and the date it was checked." }
];

export const PROMISES = [
  { title: "No scraping", text: "We never collect jobs from other websites and never open the links you save." },
  { title: "Your data stays yours", text: "Administrators cannot see your applications, notes, drafts, resume text or emails, and your data is never used to train a model." },
  { title: "Suggestions, not decisions", text: "Email stages, posting warnings and estimates are labelled suggestions. Nothing changes without your confirmation." },
  { title: "Sourced and dated", text: "Benefit, CPF and scheme figures come from official pages with a verified date. If a rule cannot be checked, we say so instead of guessing." }
];

export const DISCLAIMER =
  "General information and estimates, not legal, financial or government advice. This is an independent project and is not endorsed by any government agency.";

/** Every destination that appears in the catalogue, for tests. */
export function featureHrefs(): string[] {
  return FEATURE_GROUPS.flatMap((g) => g.features.map((f) => f.href));
}

/** Where a card leads: a visitor who is not signed in is sent to register for tools that need an account. */
export function hrefFor(feature: Feature, signedIn: boolean): string {
  return signedIn || feature.public ? feature.href : "/register";
}

export function actionLabel(feature: Feature, signedIn: boolean): string {
  return signedIn || feature.public ? "Open" : "Sign up to use";
}
