"""Seed the five guide topics as unpublished drafts (tasks.md T053, FR-036).

Revision ``0012a`` sits between 0012 (additive) and the later destructive retirement migration (0013), which will
chain after this one. The topics are original summaries from ``specs/001-job-search-companion/content/guide-drafts.md``.
Each is inserted unpublished with no review date: the owner checks it against its official page, sets
``last_reviewed_on`` and only then publishes it. Existing slugs are never overwritten, so a re-run, or an owner who
already created or edited a topic, loses nothing.
"""
import sqlalchemy as sa
from alembic import op

revision = "0012a_companion_guidance_seed"
down_revision = "0012_companion_additive"
branch_labels = None
depends_on = None

TOPICS = [{'slug': 'notice-periods',
  'title': 'How notice periods work when you resign or are let go in Singapore',
  'summary': 'Your employment contract is the first place to look. It usually says how much notice you or '
             'your employer must give to end the job. In Singapore the notice length has to be the same for '
             'both sides, and either side can end the job by giving that notice. If your contract says '
             'nothing, a default period applies, and it gets longer the more years you have worked for the '
             'company. Notice should be given in writing, for example by letter or email, and it is wise to '
             'ask your employer to acknowledge it so there is no later dispute. Neither side has to explain '
             'why they are ending the job. If you do not want to work out your notice, you can pay your '
             'employer an amount equal to the pay you would have earned during that period, which is called '
             'pay in lieu. Employer and employee can also agree in writing to shorten or skip the notice. '
             'Pay in lieu is treated differently from normal salary for CPF, so check the official page. '
             'Before you hand in a resignation, read your contract, check how any leave you want to use will '
             'be treated, and keep copies of what you send. If you are unsure, ask MOM.',
  'official_url': 'https://www.mom.gov.sg/employment-practices/termination-of-employment/termination-with-notice'},
 {'slug': 'cpf-basics',
  'title': 'CPF basics for employees: what it is, who contributes and where to check rates',
  'summary': 'The Central Provident Fund, or CPF, is a compulsory savings and social security system for '
             'Singapore Citizens and Permanent Residents. When you work as an employee, your employer pays '
             'CPF contributions on your wages, and a share is also taken from your pay. Your total is split '
             'across accounts that are meant for housing, healthcare and retirement. In general, the '
             'percentage goes down as you get older, with changes at certain age milestones, and the new '
             'rate starts from the month after your birthday. New Permanent Residents have their own rate '
             'tables for their first years. People on very low monthly wages may have no employee share '
             "while the employer still pays its part. The official page frames the employer's duty around "
             'Singapore Citizens and Permanent Residents and does not explain how CPF applies to work pass '
             'holders, so if you hold a work pass, check the CPF website or ask your employer or MOM. CPF '
             'applies to different types of pay, such as regular wages and extra payments like bonuses, and '
             'each type can have its own ceiling. Rates for older workers have been rising in steps, so '
             'figures from last year may be wrong. Always use the official rate tables and the CPF '
             'contribution calculator to see what applies to you, and ask your employer if your payslip '
             'looks different.',
  'official_url': 'https://www.cpf.gov.sg/employer/employer-obligations/how-much-cpf-contributions-to-pay'},
 {'slug': 'work-passes',
  'title': 'Singapore work passes for foreigners: main types and how to check eligibility',
  'summary': 'Singapore has several work passes, and the right one depends on the job, your skills and your '
             'pay. The Employment Pass is meant for foreign professionals, managers, executives and '
             'specialists. The S Pass is for foreign employees of any nationality who already have a job '
             'offer. There are also work permits for certain lower-skilled sectors and for domestic workers, '
             'passes for entrepreneurs, training passes, work holiday passes for young people, and passes '
             'for family members of some pass holders. For the Employment Pass, eligibility is checked in '
             'two steps: a minimum monthly salary that depends on your age and sector, and a points-based '
             'framework called COMPASS, unless you are exempt. The S Pass also has its own eligibility '
             'criteria, including a minimum fixed monthly salary that depends on your age and sector. These '
             'rules, the qualifying salary and the lists used in the points system are reviewed and updated '
             'from time to time, and some changes are announced well before they begin. Do not rely on a '
             "figure you saw in an article or job advert. Ask the prospective employer to run MOM's "
             'Self-Assessment Tool, which gives an indication only and does not guarantee approval. The '
             'employer, not the job seeker, normally applies for the pass. Always check the official pages '
             'for the current rules before accepting an offer.',
  'official_url': 'https://www.mom.gov.sg/passes-and-permits'},
 {'slug': 'salary-norms',
  'title': 'How to research fair pay in Singapore using official wage statistics',
  'summary': 'To judge whether a salary offer is fair, start with official data rather than job adverts '
             'alone. The Ministry of Manpower publishes wage tables for many occupations, usually showing '
             'the middle wage and a range around it, and you can often compare by industry, age or company '
             'size. Use the figure for your job type and experience level, and remember that surveys '
             'describe the past, so allow for changes since. Look at the whole package, not only the monthly '
             'figure. Many employers pay an extra yearly payment, often called the 13th month or Annual Wage '
             'Supplement, and some pay bonuses or variable pay. These are not compulsory unless your '
             'contract or a collective agreement says so, so ask whether they are guaranteed or depend on '
             'performance. Check allowances such as transport, meals or shifts, and whether they count '
             'towards overtime or CPF. Ask about employer CPF, leave, insurance and training support too. Be '
             'careful comparing numbers, because some statistics include employer CPF and others do not, and '
             'some are basic pay while others are gross. Read the definitions on the source. Write down what '
             'was promised in the offer letter so it can be checked later.',
  'official_url': 'https://stats.mom.gov.sg/publications/statistical-tables-occupational-wages-2025/'},
 {'slug': 'job-seeker-support',
  'title': 'Support between jobs and where to raise unfair hiring or workplace concerns',
  'summary': 'If you are between jobs, Singapore has free help. The national skills and workforce agency '
             'offers career advice, including one-to-one sessions to plan your next move, workshops, and a '
             'career centre you can visit. Its pages also explain a temporary financial support scheme, '
             'SkillsFuture Jobseeker Support, for Singapore Citizens and Permanent Residents who lost their '
             'job through no fault of their own. Payouts depend on doing supported job-search activities, '
             'and there are income, work history and residency conditions, so read the full criteria before '
             'applying. Programmes and centre locations change, so confirm details on the official site. If '
             'you feel you were treated unfairly when applying for a job or at work, for example because of '
             "age, race, sex, nationality or disability, you can first try your employer's grievance "
             'process, then contact TAFEP, the tripartite body that takes reports of workplace '
             'discrimination and harassment and gives advice. Reports usually need your details so they can '
             'be followed up. The Ministry of Manpower handles enforcement against employers and can take '
             'action in serious cases. A new Workplace Fairness law has been passed, but check the official '
             'pages for what is in force now. This is general information, not legal advice.',
  'official_url': 'https://www.swda.gov.sg/home/individuals/skills-career-planning'}]


def upgrade() -> None:
    bind = op.get_bind()
    for topic in TOPICS:
        bind.execute(
            sa.text(
                "INSERT INTO guidance_items (slug, kind, title, summary, official_url, last_reviewed_on, published) "
                "SELECT CAST(:slug AS varchar), 'GUIDE', CAST(:title AS varchar), CAST(:summary AS text), "
                "CAST(:official_url AS varchar), NULL, false "
                "WHERE NOT EXISTS (SELECT 1 FROM guidance_items WHERE slug = CAST(:slug AS varchar))"
            ),
            topic,
        )


def downgrade() -> None:
    """Remove only seeded topics that were never published, so owner-reviewed content is kept."""
    bind = op.get_bind()
    for topic in TOPICS:
        bind.execute(
            sa.text("DELETE FROM guidance_items WHERE slug = :slug AND published = false AND last_reviewed_on IS NULL"),
            {"slug": topic["slug"]},
        )
