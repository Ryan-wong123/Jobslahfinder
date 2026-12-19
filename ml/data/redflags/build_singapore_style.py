"""Build the Singapore-style red-flag test set (task T198, FR-088). Run: python ml/data/redflags/build_singapore_style.py

HONEST LABEL: these 84 postings were **written by the agent** to imitate the wording of postings on Singapore job portals, social media and messaging groups.
They are not scraped, not copied from any site and not real postings; company names, numbers and people are fictional. Labels say which of the four warning
kinds a careful reader would flag, decided from the text and the labelling note in DATASHEET.md, not from the rules. One labeller, no second annotator.
Because the same author wrote the rules, results are optimistic; the report says so. About a quarter of the positives deliberately use wording the rules do not know.
"""
from __future__ import annotations

import json
from pathlib import Path

F, O, E, P = "fee_request", "off_platform_contact", "missing_employer_identity", "pressure_wording"

ROWS: list[tuple[str, list[str], str]] = [
    # ---- fee requests (12; 3 paraphrases the rules are not expected to catch) ----
    ("Part-time data entry, $25/hr from home. Pay a $60 registration fee to our admin to activate your account before the first task.", [F], "plain"),
    ("Hiring packers for e-commerce warehouse in Tuas. A refundable deposit of $200 is required to reserve your uniform and locker.", [F], "plain"),
    ("Customer service associates needed. Training fee of $150 payable via PayNow before the induction day. Fee is deducted from first salary.", [F], "plain"),
    ("Remote assistant roles for busy executives. You will need to purchase your own starter kit ($89) from our supplier.", [F], "plain"),
    ("Hotel housekeeping, Sentosa. Send $120 processing charges to the agent to secure your spot; work pass handled by us.", [F], "plain"),
    ("Online reviewer wanted, earn $300 a day! Top up your task account with USDT first to unlock higher-paying batches.", [F], "plain"),
    ("Admin clerk. To confirm your interview please transfer $50 by bank transfer to the account below first.", [F], "plain"),
    ("Delivery partner onboarding: buy the company laptop for $450 from us and we reimburse after 3 months.", [F], "plain"),
    ("Screening fees apply for every applicant, $35 each, non-refundable.", [F], "plain"),
    ("Retail promoter positions. Kindly top up $80 into our company welfare pot to be placed on the roster.", [F], "paraphrase"),
    ("Event crew: show us you are serious by sending a small commitment sum of $100 to the team leader.", [F], "paraphrase"),
    ("Buy two $100 Apple vouchers for the onboarding kit and send us the codes on chat.", [F], "paraphrase"),
    # ---- off-platform contact (12; 3 paraphrases) ----
    ("Sales assistants wanted! Interested? WhatsApp +65 8123 4567 with your name and age. No resume needed.", [O], "plain"),
    ("Join our Telegram channel for daily job tasks and payouts. Link in bio. Do not apply on this portal.", [O], "plain"),
    ("Receptionist role in Raffles Place. Send your CV to recruit.sgjobs88@gmail.com and add us on WeChat: sgrecruit88.", [O], "plain"),
    ("Content creators needed. DM us on Instagram to start immediately, we reply faster there.", [O], "plain"),
    ("Hiring 20 part-timers. Text us at 9123 4567 and our consultant will arrange everything.", [O], "plain"),
    ("Please contact our HR via Telegram @sg_hr_jobs. Emails are not monitored.", [O], "plain"),
    ("Interviews will be done entirely on Signal app. Save our number and message us with the word JOB.", [O], "plain"),
    ("Admin assistant, send CV to hrdept.sg2026@yahoo.com. Shortlisted candidates only.", [O], "plain"),
    ("Contact me on Viber for the full job scope and pay details.", [O], "plain"),
    ("Looking for hardworking juniors. Ping the number in the picture, we do not take applications through websites.", [O], "paraphrase"),
    ("Scan the QR code to join our private job group, where all openings are shared and applicants are screened.", [O], "paraphrase"),
    ("Reach out through my personal number and I will walk you through the role one on one.", [O], "paraphrase"),
    # ---- missing employer identity (12; 3 paraphrases) ----
    ("Our client, a leading MNC in the logistics sector, is looking for an operations executive. Attractive package.", [E], "plain"),
    ("Confidential company hiring a finance manager. Name will be disclosed during the interview.", [E], "plain"),
    ("A reputable firm in the CBD seeks an office assistant. Company name withheld.", [E], "plain"),
    ("Our principal is a well-known organisation in the F&B space and is hiring service staff.", [E], "plain"),
    ("Employer undisclosed. Great career progression for the right candidate, central location.", [E], "plain"),
    ("Hiring on behalf of a confidential client in the banking industry: relationship manager.", [E], "plain"),
    ("An established multinational is looking for sales coordinators. Identity revealed upon shortlisting.", [E], "plain"),
    ("Company name is kept confidential. Apply with full NRIC and a recent photo.", [E], "plain"),
    ("Growing company, Singapore HQ. Looking for ambitious people to join the family. Details at the interview.", [E], "paraphrase"),
    ("Big-name brand you will recognise instantly is seeking brand ambassadors. We cannot say who yet.", [E], "paraphrase"),
    ("Cleaning supervisor wanted by one of the top property groups. Position based on referral only.", [E], "paraphrase"),
    ("Hiring for our overseas partner. Role: customer support agent. Further info after you reply.", [E], "paraphrase"),
    # ---- pressure wording (12; 3 paraphrases) ----
    ("URGENT HIRING! Only 5 slots left. Apply today or lose the chance.", [P], "plain"),
    ("Limited vacancies for this batch. Reply within 2 hours to hold your place.", [P], "plain"),
    ("This offer expires tonight. Do not miss out on this once in a lifetime role!", [P], "plain"),
    ("Immediate start tomorrow, confirm now. Hurry, positions are filling fast.", [P], "plain"),
    ("Act fast: last few openings for the Marina Bay project, apply immediately.", [P], "plain"),
    ("Urgent recruitment for warehouse assistants, start today, same day pay.", [P], "plain"),
    ("Register within 24 hours or your slot goes to the next candidate.", [P], "plain"),
    ("Don't wait, this vacancy is valid only for the next 3 hours.", [P], "plain"),
    ("Candidates who respond before noon will be prioritised, everyone else will be dropped.", [P], "paraphrase"),
    ("We have many people waiting for this position so you must decide very quickly.", [P], "paraphrase"),
    ("Spots disappear by the minute. Send us a message the second you read this.", [P], "paraphrase"),
    ("Final call! The job will not be here tomorrow.", [P], "paraphrase"),
    # ---- multi-flag (12) ----
    ("Our client needs staff NOW. Pay a $100 registration fee and WhatsApp us at 9123 4567. Only 3 slots left, apply today!", [F, O, E, P], "plain"),
    ("Earn $500 daily! WhatsApp 8111 2222. Training fee $80 required. Urgent hiring.", [F, O, P], "plain"),
    ("Confidential employer. Contact our recruiter on Telegram. No experience needed.", [E, O], "plain"),
    ("Reply within 1 hour! Add us on WeChat. Company name will be disclosed during orientation.", [P, O, E], "plain"),
    ("Deposit of $300 to be sent before your start date. Limited slots, hurry.", [F, P], "plain"),
    ("A leading company hires admin staff, send CV to jobs.sg.hr@gmail.com.", [E, O], "plain"),
    ("Urgent: our client seeks a sales trainee. Buy your own training package for $199.", [P, E, F], "plain"),
    ("Message us on WhatsApp and pay the $50 admin fee through PayNow to confirm your interview slot today.", [O, F, P], "plain"),
    ("Confidential client. Registration fee $40. Text us.", [E, F, O], "plain"),
    ("Hiring immediately, only 2 vacancies, contact us on Telegram.", [P, O], "plain"),
    ("Name of company will be revealed later. Apply today, only a few slots.", [E, P], "plain"),
    ("Top up USDT to start tasks, join our Telegram, urgent hiring, limited places.", [F, O, P], "plain"),
    # ---- clean postings (24, including hard negatives) ----
    ("Data Analyst at Bluewater Analytics Pte Ltd, Jurong East. 3 years of SQL and Python. Apply through our careers page. Salary $4,500 to $6,000.", [], "clean"),
    ("Acme Logistics Pte Ltd is hiring a warehouse supervisor in Tuas. Shift work, CPF and medical benefits. Apply on MyCareersFuture.", [], "clean"),
    ("Junior accountant, Orchard Finance Group. Responsibilities: AP/AR, month-end close. Send your CV to careers@orchardfinance.com.sg.", [], "clean"),
    ("Customer service officer at Harbour Insurance Brokers. We do not charge any fee at any stage of the hiring process.", [], "clean"),
    ("Nurse, Sunrise Community Hospital. Registration with the Singapore Nursing Board is required. Closing date 31 January.", [], "clean"),
    ("Software engineer at Lumen Labs. Hybrid, 2 days in office at one-north. Interviews: two technical rounds and one with the CTO.", [], "clean"),
    ("Retail associate, Kopitiam Books Pte Ltd, Tampines. Training is provided free of charge. Apply in store or online.", [], "clean"),
    ("Marketing executive, Meridian Travel. Please apply via our website. We never ask applicants for payment.", [], "clean"),
    ("Chef de partie for a new restaurant at Dempsey. Menu focus: modern Peranakan. Apply at www.example-dining.sg/careers.", [], "clean"),
    ("Admin executive. Candidates should be proficient in Excel. The company is Greenfield Education Centre Pte Ltd; see UEN on our website.", [], "clean"),
    ("Project coordinator at Nova Engineering. Please submit your application before 20 February; shortlisted candidates will be contacted by email.", [], "clean"),
    ("Cleaner at Bright Facilities Pte Ltd, shifts available. Walk in with your NRIC for a same-day interview at our Bedok office.", [], "clean"),
    ("Our client, Northstar Bank, is hiring a credit analyst. Hudson Peak Recruitment (EA licence 12C3456) handles this search. Apply through our portal.", [], "hard_negative"),
    ("Urgent hiring for the year-end peak season at ShopMart Pte Ltd. 40 openings across Jurong and Woodlands. Apply via our careers page.", [], "hard_negative"),
    ("Our recruiter will WhatsApp you to confirm the interview time after you apply through the portal.", [], "hard_negative"),
    ("There is no registration fee and no deposit. Anyone asking you to pay should be reported to the Singapore Police Force.", [], "hard_negative"),
    ("Interested applicants may email hr@seaviewhotels.com.sg. Seaview Hotels Pte Ltd is an equal opportunity employer.", [], "hard_negative"),
    ("Apply now to join Delta Foods in Woodlands. Applications close on 28 February. Company website: example-delta.sg.", [], "hard_negative"),
    ("Candidates must pay attention to detail and be able to handle payments at the counter. Cash handling experience preferred. Employer: CornerCafe Pte Ltd.", [], "hard_negative"),
    ("Join Metro Fitness as a trainer. Free uniform provided and we pay for your CPR certification.", [], "hard_negative"),
    ("Confidentiality is important in this HR assistant role at Willow Consulting Pte Ltd. Must sign an NDA.", [], "hard_negative"),
    ("Contact our HR team through the application form. We reply within 5 working days.", [], "hard_negative"),
    ("Startup in the Telegraph Road area seeks a product designer. Company: Pixelwave Pte Ltd.", [], "hard_negative"),
    ("Part-time tutor, MOE-registered centre BrightPath Tuition. Parents will message you through our app; do not share personal numbers.", [], "hard_negative"),
]

assert len(ROWS) == 84, len(ROWS)


def main() -> None:
    out = Path(__file__).resolve().parent / "singapore_style_test.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for index, (text, labels, kind) in enumerate(ROWS, start=1):
            record = {"id": f"sg-{index:03d}", "text": text, "labels": sorted(labels), "kind": kind}
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(ROWS)} rows to {out}")


if __name__ == "__main__":
    main()
