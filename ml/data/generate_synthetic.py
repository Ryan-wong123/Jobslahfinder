"""Seeded generator for the synthetic training and evaluation emails (task T151, spec FR-075).

Every email is built from a template written for one class plus random fillers, greetings, signatures and noise. Labels are correct by
construction. Templates, not emails, are assigned to train / validation / test, so the test split contains phrasing the model never saw
(a harsher check than a random split). About one template in seven is a *hard negative*: wording that contains a word from another class
("unfortunately" in a reschedule, "offer" in marketing). Companies and people are fictional.

Run: python ml/data/generate_synthetic.py --seed 7   (writes ml/data/synthetic/emails.jsonl; identical for the same seed)
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

OUT = Path(__file__).parent / "synthetic" / "emails.jsonl"
PER_CLASS = 600

COMPANIES = ["Larkspur Pte Ltd", "Northgate Logistics Pte Ltd", "Bluefin Analytics", "Meridian Care Group", "Tanjong Foods Pte Ltd", "Corvid Software Singapore",
             "Harbourline Marine", "Quillon Retail", "Aster Pharma Asia", "Pinewood Education Services", "Brightwell Insurance", "Fenwick Engineering Pte Ltd"]
TITLES = ["Data Analyst", "Customer Service Executive", "Operations Manager", "Software Engineer", "HR Executive", "Finance Associate", "Marketing Executive",
          "Project Coordinator", "Account Manager", "Quality Assurance Engineer", "Business Development Manager", "Admin Assistant", "Supply Chain Planner"]
FIRST = ["Wei Ling", "Priya", "Daniel", "Siti", "Marcus", "Aisha", "Jun Hao", "Grace", "Rahul", "Mei Xin", "Farid", "Chloe"]
RECRUITERS = ["Jasmine Tan", "Kumar Pillai", "Rachel Lim", "Hafiz Rahman", "Valerie Ong", "Ben Teo"]
PLACES = ["our Raffles Place office", "our one-north office", "our Tampines office", "Zoom", "Microsoft Teams", "our Jurong East office"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
TIMES = ["10:00am", "2:30pm", "11:15am", "4:00pm", "9:30am"]
GREET = ["Dear {name},", "Hi {name},", "Hello {name},", "Dear {name}", "Good day {name},", "Hi there,", ""]
SIGN = ["Best regards,\n{rec}\nTalent Acquisition, {company}", "Regards,\n{rec}", "Warm regards,\n{rec}\nHR Team", "Thank you,\n{rec}\n{company}", "Sincerely,\n{rec}",
        "Terima kasih,\n{rec}", "Thanks and regards,\nRecruitment Team, {company}"]
FOOT = ["", "", "", "\n\nThis email and any attachments are confidential and intended only for the addressee.", "\n\nPlease do not reply to this automated message.",
        "\n\nPlease consider the environment before printing this email.", "\n\nUnsubscribe | Privacy Policy | Contact us", "\n\nSent via the recruitment portal."]
NOISE = ["", "", "", " Thanks!", " Kindly note this.", " 谢谢.", " Terima kasih."]

# Each template: (subject, body, hard_negative). Placeholders: {name} {company} {title} {rec} {day} {time} {place} {days}
APPLIED = [
    ("We received your application for {title}", "Thank you for applying for the {title} position at {company}. We have received your application and our team will review it carefully.", False),
    ("Application received - {title}", "Your application for {title} has been submitted successfully. If your profile matches our needs, we will contact you within {days} working days.", False),
    ("Thanks for applying to {company}", "We appreciate your interest in joining {company}. Your application is currently under review. Please note that we receive many applications, so we can only contact shortlisted candidates.", False),
    ("Your application is in", "This is to confirm that we have received your résumé for the role of {title}. No further action is needed from you at this time.", False),
    ("Application confirmation", "Hi, we are writing to acknowledge your application. Our recruiters are going through applications now and you will hear from us if you are shortlisted. Unfortunately we cannot respond to every application individually.", True),
    ("{title} - application status: under review", "Your application status has been updated to: Under review. We will notify you of any changes. Reference no. {ref}.", False),
    ("Thank you for your interest in {company}", "Your application for {title} has been logged in our system. Your details will be kept for up to 12 months. We will keep your profile in our talent pool and reach out if a suitable role opens up.", False),
    ("We've got your application", "Thanks for submitting your application through our careers page. Our hiring team is reviewing it and will be in touch if there is a fit for {title}. Applications are reviewed in the order they are received.", False),
    ("Application submitted: {title}", "You have successfully applied to {company} for {title}. You can track your application in your candidate account. Good luck!", False),
    ("Re: {title} application", "Thank you for sending your CV. We have noted your application and passed it to the hiring manager. We will revert if your profile is shortlisted.", False),
    ("Confirmation of your job application", "Dear applicant, your job application has been received. Our standard review period is {days} working days. Please do not send duplicate applications.", False),
    ("Your application to {company} was sent", "We have received your application for {title}. Applicants who progress will be invited to an interview, so please keep an eye on your inbox and spam folder.", True),
    ("Application acknowledged", "Thanks for applying. We confirm receipt of your documents for {title}. The recruitment process normally takes several weeks.", False),
    ("Welcome to the {company} talent community", "Thanks for applying to {title}. We have received your application and added you to our talent community so we can keep in touch about future roles.", False),
]
INTERVIEW = [
    ("Interview invitation - {title}", "We were impressed by your application and would like to invite you to an interview for the {title} role. Are you available on {day} at {time} at {place}? Please reply to confirm.", False),
    ("Invitation to interview at {company}", "Following our review of your résumé, we would like to arrange a first-round interview. Please use the link to select a slot that suits you from the available times this week.", False),
    ("Next steps: phone screening", "Thank you for your application for {title}. We would like to arrange a short phone screening with our recruiter {rec}. Please let us know a convenient time on {day} or the following days.", False),
    ("Online assessment for {title}", "As the next step in our selection process, please complete the online assessment using the link below within {days} days. It takes about 45 minutes.", False),
    ("Rescheduling your interview", "Unfortunately the interviewer is no longer available on the original date. Could we move your interview for {title} to {day} at {time}? Apologies for the inconvenience.", True),
    ("Second round interview", "Congratulations on moving to the next stage. We would like you to meet the team for a second interview on {day} at {time}. Please prepare a short presentation about a project you led.", False),
    ("Please schedule your video interview", "We would like to invite you to a video interview with the hiring manager for the {title} position. The interview will take about 30 minutes via {place}. Kindly choose a time through the scheduling link.", False),
    ("Assessment centre invitation", "You have been shortlisted for our assessment centre on {day}. Please arrive at {place} by {time}. Group exercises and a panel interview will be included.", False),
    ("{company}: let's talk", "Hi {name}, I am {rec} from {company}. Your background looks relevant for the {title} role. Do you have 20 minutes for a call this week? I am free on {day} afternoon.", False),
    ("Interview confirmation", "This confirms your interview for {title} on {day} at {time} at {place}. Please bring your identity card and a copy of your latest certificates. We regret that parking is not available, so please take public transport.", True),
    ("Case study and interview", "We would like to proceed with your application. Please prepare the attached case study and be ready to present it in your interview on {day}. Feel free to ask if anything is unclear.", False),
    ("Invitation: meet the team", "Thank you for your patience. We would like to invite you for a final interview with our director on {day} at {time}. Please confirm your availability by return email.", False),
    ("Coding test link", "To proceed with your application for {title}, please complete the technical test within {days} days. Unfortunately the link expires after one attempt, so please set aside quiet time.", True),
    ("Quick chat about the {title} role?", "Your application caught our eye and we would love to speak with you. Would a 15-minute call on {day} at {time} work? Let me know and I will send an invite.", False),
]
OFFER = [
    ("Job offer - {title}", "We are delighted to offer you the position of {title} at {company}. Please find the offer letter attached. Kindly sign and return it by {day}.", False),
    ("Offer of employment", "Congratulations! Following your interviews, we are pleased to extend an offer of employment. The starting monthly salary and benefits are set out in the attached letter. Please let us know your decision within {days} days.", False),
    ("Welcome to {company}!", "We are thrilled that you have decided to join us as {title}. Your offer letter and onboarding documents are attached. Please complete the forms before your start date.", False),
    ("Your offer package", "Thank you for meeting with us. We would like to formally offer you the role. The package includes a base salary, annual wage supplement and medical benefits. Please review and revert with any questions.", False),
    ("Employment offer - action required", "Please accept our offer by signing the attached contract. Unfortunately we cannot hold the position beyond {day}, so a prompt reply would be appreciated.", True),
    ("Verbal offer follow-up", "Further to our call, I am happy to confirm in writing that {company} would like to offer you the {title} position. Please send your acceptance by email and we will start the pre-employment checks.", False),
    ("Contract for your signature", "Congratulations on your successful interview. Attached is your employment contract for {title}. We regret that the start date has moved to the first of next month. Please sign and return the contract.", True),
    ("We would like you on our team", "After careful consideration, we are pleased to offer you a place on our team as {title}. Your starting salary is attached. Please confirm acceptance so HR can prepare your onboarding.", False),
    ("Offer details and next steps", "I am pleased to share the offer for {title}. Please find the compensation breakdown attached. Once you accept, we will arrange your first-day orientation at {place}.", False),
    ("Re: {title} offer negotiation", "Thank you for your counter proposal. We are able to improve the offer slightly and have attached a revised letter. Please let us know if you are happy to accept.", False),
    ("Good news from {company}", "We are happy to tell you that you were the successful candidate for {title}. A formal offer letter will follow shortly from HR. Please keep your notice period in mind when planning your start date.", False),
    ("Letter of appointment", "Please find enclosed your letter of appointment as {title}. Kindly sign the duplicate copy and return it to us. We look forward to working with you.", False),
]
REJECTED = [
    ("Update on your application", "Thank you for your interest in the {title} role. Unfortunately, we have decided not to move forward with your application at this time. We wish you every success in your job search.", False),
    ("Your application to {company}", "We appreciate the time you invested in applying. After careful consideration we have decided to proceed with other candidates whose experience more closely matches our requirements.", False),
    ("Regarding your application for {title}", "We regret to inform you that the position has been filled. We will keep your résumé on file and contact you if a suitable opportunity arises.", False),
    ("Thank you for interviewing with us", "Thank you for taking the time to interview for {title}. It was a difficult decision, but we have chosen to offer the role to another candidate. We encourage you to apply again in future.", True),
    ("Application outcome", "Dear {name}, we are sorry to inform you that your application was not successful on this occasion. The competition was strong, and we received many applications.", False),
    ("Position closed", "Thank you for applying. The {title} vacancy has now been closed and we are unable to proceed with your application. Your details will be removed from our system in accordance with the PDPA unless you ask us to keep them.", False),
    ("Feedback on your application", "After reviewing your profile against the requirements, we will not be taking your application further. We know this is disappointing news and we thank you for your interest in {company}.", False),
    ("Regret to inform you", "We regret that you have not been shortlisted for the {title} position. We shall retain your résumé for future openings. Wishing you all the best.", False),
    ("Your application status: not selected", "Status update: Not selected. Thank you for your interest in {company}. We have decided to continue with candidates who are a closer match. We invite you to look at our other openings.", False),
    ("Decision on {title}", "Unfortunately we are not able to offer you the role. Although your interview went well, another applicant had more relevant experience. We will contact you if anything changes.", True),
    ("Thanks, but not this time", "Hi {name}, I wanted to let you know personally that we will not be proceeding with your application. Please stay in touch and keep an eye on our careers page.", False),
    ("Application unsuccessful", "Thank you for your recent application. We have received a large number of strong applicants and regret that we cannot invite you to the next stage. We hope you find a role that suits you soon.", False),
    ("An update from the {company} hiring team", "We have now completed our selection for {title}. We will not be moving forward with your candidacy. Thank you for the interest you have shown in our company and for taking part in the interview process.", True),
    ("Update regarding {title}", "We appreciate your patience. Following a review, the role has been put on hold and we will not be progressing applications. We are sorry for any disappointment.", False),
]
OTHER = [
    ("{n} new {title} jobs for you", "Here are the latest jobs matching your search in Singapore. View all jobs and set up an alert to get updates every morning.", False),
    ("Reset your password", "We received a request to reset the password for your account. Click the link below to choose a new password. If you did not request this, you can ignore this email.", False),
    ("Complete your profile to get noticed", "Your profile is 60% complete. Add your skills and work experience so that employers can find you. Candidates with complete profiles get more views.", False),
    ("Webinar: acing your next interview", "Join our free webinar on interview techniques and salary negotiation on {day}. Reserve your seat now, spaces are limited. Special offer: 20% off our CV review service.", True),
    ("Monthly career newsletter", "This month: how AI is changing hiring in Singapore, five tips for updating your résumé, and an update on new SkillsFuture courses. Read more on our blog.", False),
    ("Out of office", "Thank you for your email. I am currently out of the office and will return on Monday. For urgent matters please contact my colleague.", False),
    ("Finish your application", "You started an application for {title} at {company} but did not submit it. Pick up where you left off and send it before the role closes.", False),
    ("Delivery Status Notification (Failure)", "Your message could not be delivered to the recipient. The server returned: mailbox unavailable. No further action is taken.", False),
    ("Your weekly job alert", "We found {n} jobs that match your preferences. Applications close soon on several of them, so apply early. Unfortunately some listings have expired since last week.", True),
    ("Tell us how we did", "Thank you for using our job portal. Please take two minutes to complete our survey about your experience and stand a chance to win a shopping voucher.", False),
    ("Your payment receipt", "Thank you for your purchase of the CV rewriting package. Your receipt is attached. Our writer will contact you within two working days.", False),
    ("Exclusive offer: upgrade to Premium", "Get an exclusive offer on our Premium plan this week only. See who viewed your profile and get priority listing. This interview-ready package ends Sunday.", True),
    ("Meeting notes from last week", "Hi team, please find the notes attached. Action items are listed at the end. Let me know if I missed anything before the next call.", False),
    ("Career fair this Saturday", "Meet over 50 employers at the career fair at {place}. Register for free and bring your résumé. Workshops on CV writing run all day.", False),
]
CLASSES = {"APPLIED": APPLIED, "INTERVIEW": INTERVIEW, "OFFER": OFFER, "REJECTED": REJECTED, "OTHER": OTHER}


def split_templates(rng: random.Random, count: int) -> dict[int, str]:
    """Assign template indexes to splits so that the same phrasing never appears in two splits (about 8 / 2 / 4 of 14)."""
    order = list(range(count))
    rng.shuffle(order)
    train_n, val_n = round(count * 0.57), round(count * 0.14)
    split = {}
    for position, index in enumerate(order):
        split[index] = "train" if position < train_n else "val" if position < train_n + val_n else "test"
    return split


def make_email(rng: random.Random, template: tuple[str, str, bool]) -> str:
    subject, body, _ = template
    fields = dict(
        name=rng.choice(FIRST), company=rng.choice(COMPANIES), title=rng.choice(TITLES), rec=rng.choice(RECRUITERS), day=rng.choice(DAYS),
        time=rng.choice(TIMES), place=rng.choice(PLACES), days=rng.choice([3, 5, 7, 10, 14]), ref=f"REF{rng.randint(10000, 99999)}", n=rng.randint(3, 48),
    )
    greeting = rng.choice(GREET).format(**fields)
    signature = rng.choice(SIGN).format(**fields)
    text = f"Subject: {subject.format(**fields)}\n\n{greeting}\n\n{body.format(**fields)}{rng.choice(NOISE)}\n\n{signature}{rng.choice(FOOT)}"
    if rng.random() < 0.12:
        text = text.replace(".", ". ", 1).upper() if rng.random() < 0.15 else text.lower()
    if rng.random() < 0.08:
        text = text.replace("the", "teh", 1)  # a typo
    return text


def generate(seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []
    for label, templates in CLASSES.items():
        splits = split_templates(rng, len(templates))
        buckets = {"train": [], "val": [], "test": []}
        for index, template in enumerate(templates):
            buckets[splits[index]].append(index)
        quota = {"train": round(PER_CLASS * 0.6), "val": round(PER_CLASS * 0.15)}
        quota["test"] = PER_CLASS - quota["train"] - quota["val"]
        for split, indexes in buckets.items():
            for n in range(quota[split]):
                index = indexes[n % len(indexes)]
                rows.append({
                    "id": f"syn-{label.lower()}-{split}-{n:04d}", "label": label, "split": split, "template": f"{label.lower()}-{index}",
                    "hard_negative": templates[index][2], "source": "synthetic", "text": make_email(rng, templates[index]),
                })
    rng.shuffle(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    rows = generate(args.seed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    counts: dict[str, int] = {}
    for row in rows:
        key = f"{row['split']}/{row['label']}"
        counts[key] = counts.get(key, 0) + 1
    print(f"wrote {len(rows)} emails to {OUT} (seed {args.seed})")
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
