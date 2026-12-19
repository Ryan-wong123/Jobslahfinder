"""Hand-authored evaluation emails (task T151/T153, spec FR-075, FR-094).

Written by the agent for this project to imitate real recruiter and portal mail more freely than the template generator does, and labelled with
`ml/data/LABELLING_GUIDE.md`. They are **not real emails**, were never used for training or tuning, and are evaluated once. Labels are the author's
reading of the guide; no second annotator has labelled them, so no inter-annotator agreement exists (see DATASHEET.md).

Run: python ml/data/handwritten/build_handwritten.py   (writes emails.jsonl next to this file)
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).with_name("emails.jsonl")

APPLIED = [
    ("Thanks for applying!", "Hi Daniel,\n\nThanks for applying to the Junior Analyst role with Kestrel Foods. We've got your CV and someone from the team will take a look. If we think there's a match we'll reach out - if not, we'll keep your details for a while in case something else comes up.\n\nCheers,\nThe Kestrel people team"),
    ("[Auto] Application received", "THIS IS AN AUTOMATED MESSAGE - DO NOT REPLY\n\nApplication ID: 88213-SG\nPosition: Sales Coordinator\nStatus: RECEIVED\n\nYour application has been received and is in the queue for review."),
    ("We have your application - Mei Xin Tan", "Dear Mei Xin,\n\nThank you for your application for the Operations Executive position. Please be informed that due to the high volume of applications, only shortlisted candidates will be notified. We appreciate your patience.\n\nHR Department\nSeaview Holdings Pte Ltd"),
    ("Your application: Customer Success Associate", "Hey! Quick note to say your application is in. We read every one, and the recruiter is going through the pile this week and next. Fingers crossed. Meanwhile you can check your status in your candidate account."),
    ("Application submitted successfully", "Congratulations, you have successfully submitted your application for Procurement Officer at Orchid Marine Services. View your submitted application in your account. Good luck."),
    ("Thank you for applying to Tembusu Bank", "Thank you for your interest in a career with us. Your application for Relationship Associate is currently being processed. You will receive an email if your application progresses to the next stage. Unfortunately, we are unable to provide individual feedback at this stage."),
    ("RE: Application - Admin Executive (Part-time)", "Hi Siti, received your resume, thank you. I'll pass it to our manager and get back to you if there is a suitable slot. Please note we are only hiring from next month.\n\nRegards, Jason"),
    ("Your Staffing Plus application", "Hello,\n\nThis is to confirm we have registered you in our database for temp and contract opportunities. A consultant will call you if there is a role that fits your profile. You do not need to do anything further. Terima kasih."),
    ("Application received (Ref: Q3-4471)", "Dear Candidate,\n\nWe acknowledge receipt of your application for the position of Finance Analyst. The selection process typically takes 3-4 weeks. We kindly ask that you do not follow up before then.\n\nTalent Team"),
    ("Almost there - your application is with the hiring team", "Good news, your application for Software Engineer (Backend) at Vireo Systems has been passed to the hiring manager and is under review. No action needed from you."),
    ("Thank you - HR Executive position", "Dear Applicant, Thank you for applying for HR Executive. Your CV will be reviewed against the job requirements. Should your profile be shortlisted, our HR will contact you. Thank you and have a great week ahead."),
    ("We received your CV", "Hi, thanks for sending your CV for the Warehouse Supervisor role. We've logged it. If you are shortlisted, one of us will WhatsApp or call you within 2 weeks."),
    ("Application update: Under consideration", "Your application for Digital Marketing Executive is now UNDER CONSIDERATION. The hiring team may reach out for more information. You can withdraw your application at any time from your dashboard."),
    ("Thanks for your interest in joining us", "On behalf of Redwood Clinics, thank you for submitting your application for Clinic Assistant. Your résumé is being reviewed by our team. As a courtesy we will let you know when the position is filled."),
    ("Application Received - Project Engineer", "Dear Rahul,\n\nThis email confirms we have received your application. Please quote the reference PE-2209 in any correspondence. We'll be in touch if we need anything else from you.\n\nBest,\nRecruitment"),
    ("Your application has been sent to the employer", "You applied for 'Data Entry Clerk' via our job board. The employer will receive your profile shortly. Employers usually respond within 14 days if they are interested in you."),
    ("Application received! 👍", "Hi Chloe, we've received your application for Content Writer. We'll review it and get back to you only if we want to take it further. Have a good one!"),
    ("Thank you for submitting your résumé", "Thank you for submitting your application. We are always on the lookout for talented individuals and will keep your résumé in our talent pool. We will contact you when a suitable position is available."),
    ("Application confirmation - Logistics Coordinator", "Dear Farid, Your application is acknowledged. If interested, we will contact you for an interview. Do take note that unfortunately we are not able to entertain calls or emails on application status."),
    ("Your recent application", "Thanks for applying through our referral programme. We have your details and your referrer has been notified that your application is in. Next you will hear from the recruiter."),
]
INTERVIEW = [
    ("Interview @ Larkspur - can you do Thursday?", "Hi Grace,\n\nLove your background. Can you do a quick interview Thursday 3pm at our Tampines office? About 45 minutes with me and the team lead. Reply YES and I'll send the calendar invite. If not Thursday, let me know what works.\n\nRachel"),
    ("Invitation to attend interview", "Dear Mr Lim,\n\nWith reference to your application for Account Executive, we are pleased to invite you for an interview on 14 January 2027 at 10:30am. Venue: 20 Cross Street, Level 9. Kindly confirm your attendance by reply. Please bring along your NRIC and original certificates."),
    ("Next step: HireVue video interview", "Hello,\n\nYou have been invited to complete a one-way video interview. You will answer 4 questions and have 2 minutes for each. The link below is valid for 5 days. Please use a quiet room and a laptop with a camera."),
    ("Re: Operations Executive - phone screen", "Hi Jun Hao, thanks for your patience. I'd like to set up a 20 minute phone chat to talk about the role and your expectations. I can call tomorrow morning or Friday after lunch - which is better?"),
    ("Technical assessment - Software Engineer", "Hi Priya, thanks for your interest. As the next stage, we'd like you to complete a short take-home exercise (about 2 hours). Details are attached. We would then like to follow up with a technical discussion with two of our engineers."),
    ("Rescheduling: your interview on Wednesday", "Hi, unfortunately something urgent has come up on our side and we need to move your interview from Wednesday to Friday at 11am. Sorry about the short notice! Please let me know if the new time works for you."),
    ("Shortlisted for interview - Customer Service Officer", "Congratulations! You have been shortlisted for the next round. Please call our HR line to arrange a suitable interview timing. Kindly dress smartly."),
    ("Panel interview details", "Dear Wei Ling, your panel interview is scheduled for Tuesday 11am on Zoom. The panel will consist of the department head, a senior manager and HR. The meeting link is below. Please log in 5 minutes early. We regret to say that interviews cannot be recorded."),
    ("Let's chat? Role at Harbourline", "Hi Marcus, I came across your application and thought you might be a great fit for our logistics planning role. Would you be open to a 30 min intro call this week? Here's my calendar link, just pick a time."),
    ("Assessment centre - Management Associate Programme", "Dear Candidate, you have been selected to attend our assessment centre. The day includes psychometric tests, a group discussion and an individual interview. Please confirm your preferred date from the two options below."),
    ("Interview with the Director", "Thank you for attending the first round. The team enjoyed meeting you and we would now like to arrange a final interview with our Director. Are you free next Monday or Tuesday morning?"),
    ("Online test + interview invitation", "You've made it through the first screening. Please complete the numerical and verbal reasoning tests online (link below) within 72 hours. Candidates who pass will be invited for a face-to-face interview."),
    ("Invitation: Walk-in interview this Saturday", "We are holding a walk-in interview session for Retail Supervisors this Saturday, 9am to 1pm at our Jurong East outlet. Please bring a copy of your resume. Kindly RSVP so we can prepare."),
    ("Can we speak? (re: your application)", "Hi, this is Valerie from Aster Pharma. I tried calling you earlier about your application. Do you mind sending a good time to call? We would like to have a short discussion about the role and the salary range."),
    ("Interview confirmation + what to expect", "Hello Aisha, you're all set! Your interview is on Thursday 2:30pm. You'll meet 3 people and we'll ask about your past projects. Tips: have your portfolio ready and arrive 10 minutes early."),
    ("Reference check before we proceed", "Hi Chloe, we enjoyed speaking with you and we'd like to take your application forward. Before we arrange the final round, could you please share two professional referees with contact details?"),
    ("[Urgent] Please reply - interview slots closing", "Dear applicant, the interview slots for the Admin Assistant role are filling up fast. Please book yours using the link in this email before the end of today. Unfortunately we cannot extend the booking deadline."),
    ("Presentation round", "Following your interview, we invite you to the final stage. You will be asked to deliver a 15 minute presentation on a topic of your choice relevant to the role, followed by questions. Please confirm you can attend on 3 February."),
    ("Interview – Mandarin-speaking Sales Executive", "您好, 我们想邀请您来公司面试 (Sales Executive)。请回复告知您方便的时间。 Thank you. We would like to invite you for an interview, please reply with your available time."),
    ("Next step in your application", "We would like to schedule a video call with you to discuss your application further. Please click the link to choose from the available time slots over the next 7 days."),
]
OFFER = [
    ("Offer of Employment - Senior Executive", "Dear Rahul,\n\nFurther to your recent interviews, we are pleased to offer you the position of Senior Executive, Business Development, commencing 1 March 2027. Your monthly salary will be S$5,800 and you will be entitled to 14 days of annual leave. Please sign the attached letter and return it within 5 working days.\n\nYours sincerely,\nHR Manager"),
    ("Welcome aboard!", "Hi Mei Xin! We're so happy you said yes. Attached are your contract and some forms for payroll and CPF. Your first day is Monday at 9am - ask for me at reception. Can't wait to have you on the team."),
    ("Your offer from Corvid", "We'd like to make you an offer! After all the conversations we've had, the team is convinced you're the right person for the Product Analyst role. Details of the package are in the PDF. Happy to jump on a call to go through it - let me know a good time."),
    ("Re: salary discussion - revised offer", "Hi Daniel, thank you for coming back to us. We have taken your feedback into account and we can increase the base to S$6,200, with the same bonus structure. Please see the revised offer letter attached and let us know if you are happy to accept by Friday."),
    ("Conditional offer - subject to medical and references", "Dear candidate, we are pleased to extend a conditional offer for the position of Lab Technician, subject to satisfactory references and a pre-employment medical examination. Please see the attached letter and complete the medical form at an approved clinic."),
    ("Employment contract - please sign", "Dear Siti, attached is your employment agreement. Please review and sign electronically using the DocuSign link. Notice period is one month. Do let us know if there is anything you would like to clarify before signing."),
    ("Congratulations!", "Congratulations Jun Hao, you got the job! HR will send your formal letter of offer by tomorrow. In the meantime please do not resign from your current job until you have received and signed the offer."),
    ("Offer: Customer Service Officer (Contract)", "We are pleased to offer you a 12-month contract as Customer Service Officer at a monthly rate of S$3,300. Start date: 8 February. Please reply to accept. If we do not hear from you by Wednesday, we may need to offer the role to another candidate."),
    ("Your appointment letter", "Dear Marcus, kindly find attached your appointment letter and the staff handbook. Please read the terms carefully and return one signed copy. We look forward to welcoming you on 15 February."),
    ("Good news about your application", "Dear Grace, we are happy to inform you that you have been selected for the Marketing Executive position. A letter of offer detailing your remuneration and benefits is attached. Please confirm your acceptance within 3 days."),
    ("Verbal offer, formal letter to follow", "Hi Farid, thanks again for your time yesterday. I'm delighted to confirm that we would like to offer you the Supply Chain Planner role at S$4,900 a month. The formal letter will follow from HR once you accept verbally or by email."),
    ("Offer (urgent) - reply by tonight", "Hi Aisha, I wanted to move quickly - we'd love to have you join as Operations Lead. The offer is attached. We know it is a big decision and unfortunately the budget approval lapses tomorrow, so please let me know tonight if you're in."),
    ("Joining formalities", "Dear Chloe, with reference to your acceptance of our offer, please complete the joining formalities: submit bank details, NRIC copy and educational certificates by Friday. Your laptop will be ready on your first day."),
    ("Offer letter - Part-time Barista", "Hi! You're hired 🎉 We'd like you to start on Saturday. Pay is $11/hour plus tips. Come at 8am, wear black pants. Please reply to confirm."),
    ("Employment offer from Meridian Care", "Dear Priya, Meridian Care Group is pleased to offer you the position of Care Coordinator. Please find enclosed the offer letter, the job description and the benefits summary. We look forward to your favourable reply."),
    ("Final offer", "We have reviewed your request about the signing bonus. Unfortunately we are not able to go higher than the figure discussed, but we are very keen to have you and we have attached our final offer for your consideration."),
    ("Next steps after you accepted", "Thanks for accepting our offer! Next steps: 1) sign the contract (attached) 2) we will start your background check 3) onboarding invitation to follow. If you have any questions about the offer terms please call me."),
    ("Offer Letter - Data Scientist", "We are delighted to offer you the position of Data Scientist. Compensation: base salary, 2 months guaranteed bonus and stock options as per the attached summary. Kindly indicate your acceptance by signing page 3."),
    ("You are our top candidate", "Dear Wei Ling, we're pleased to tell you that you are our preferred candidate. We would like to formally offer you the role of Head of Customer Support. The offer pack is attached - please read it and let us know your decision."),
    ("From the CEO", "Hi Rahul, I was really impressed by you. Our offer for the Product Manager role is attached. I hope you'll say yes. Happy to talk about anything that would help you decide."),
]
REJECTED = [
    ("Your application to Kestrel Foods", "Hi Daniel,\n\nThank you so much for applying and for the time you put in. We've had a lot of applications and unfortunately we won't be taking yours forward this time. We'll keep your details on file and wish you all the best with your search."),
    ("Update on your application - Operations Executive", "Dear Mei Xin, we regret to inform you that your application for Operations Executive was unsuccessful. The position has been offered to another candidate. We thank you for your interest and wish you success in your future endeavours."),
    ("Re: Interview feedback", "Hi Jun Hao, thanks for meeting us last week. The team really liked you but ultimately we decided to go with someone with more hands-on experience in the area. This was a close call. Please do keep in touch."),
    ("Application status: closed", "Your application for 'Sales Coordinator' has been closed. The employer has indicated that they have filled this vacancy. We encourage you to continue searching and apply for similar roles."),
    ("Thank you for your interest", "Dear Applicant,\n\nWe appreciate your interest in the HR Executive position. After careful review, we regret to inform you that you have not been shortlisted. We will retain your résumé for six months for future vacancies.\n\nRegards, HR"),
    ("Decision regarding Account Manager role", "Hi Marcus, I'm sorry to share that we've decided not to proceed with your application. It wasn't an easy decision. Thank you for the interviews and the effort you put into the case study. I'd be happy to give feedback if you would like."),
    ("Not moving forward", "Hi Grace, thanks for your time. After talking to everyone, we'll be going with another candidate for the Marketing role. You were a strong contender. All the best for the next steps!"),
    ("Your application was not successful", "Thank you for applying to Tembusu Bank. After review, your application was not successful for the position of Relationship Associate. Please feel free to apply again for future positions that match your skills."),
    ("We've chosen another candidate", "Dear Siti, thank you for attending our interview last Thursday. We have now concluded the selection and have decided to offer the position to another applicant. We appreciate your time and wish you well."),
    ("Position no longer available", "Dear Farid, thank you for your application. The role of Logistics Coordinator has been cancelled due to a restructure and we will not be hiring at this time. We are sorry for any disappointment."),
    ("An update on the Finance Analyst role", "Thank you for taking part in our recruitment process for the Finance Analyst position. Although your profile is impressive, we have decided to continue with other candidates at this stage. We wish you every success."),
    ("Re: Your application - Customer Service Officer", "Hi, just to let you know the position has been taken. Sorry, and thanks for applying. We'll contact you again if something suitable comes up."),
    ("Application outcome - Software Engineer", "Hi Priya, thank you for the technical test and the interviews. We've decided not to extend an offer at this time. Your solution was solid, but we're looking for deeper experience in distributed systems for this particular role. Good luck!"),
    ("Thank you for interviewing", "Dear Chloe, thank you for coming in to interview with us. We had a number of excellent candidates and I am sorry to say that we will not be offering you the role. We will keep your CV for any future roles."),
    ("Your application with Orchid Marine", "Dear Applicant, we have reviewed your application for Procurement Officer. Your qualifications are good, but they do not match our current needs. Your application will not be progressed. Thank you."),
    ("Unfortunately", "Hello Aisha, unfortunately we're not able to offer you the Operations Lead position. We received an extremely high number of applicants. We're sorry to disappoint and wish you luck."),
    ("Regret - Management Associate Programme", "Dear Candidate, thank you for attending the assessment centre. We regret to inform you that you were not successful in progressing to the final stage of the programme. We appreciate your effort and encourage you to apply again next year."),
    ("A quick note on your application", "Hi Rahul, after chatting with the hiring manager, we won't be moving ahead with your candidacy for the Project Engineer role. We know it's disappointing. Thanks again for your interest in us."),
    ("Job application update", "We are writing to let you know that your recent job application has not been successful. The role has been filled internally. We would like to thank you for your interest in working with us and wish you the best in your career."),
    ("RE: Admin Assistant", "Hi Wei Ling, thanks for the interview. We have decided to hire someone else for the role. We offered the job to another applicant yesterday. Wishing you all the best."),
]
OTHER = [
    ("Your job alert: 23 new Data Analyst jobs in Singapore", "Hi Daniel, here are the newest jobs matching your alert. Apply early - some listings get over 100 applicants in the first day. Unsubscribe or manage alerts in your settings."),
    ("Reset your password", "Hi, we got a request to change your password. If it was you, use the button below. The link works for 30 minutes. If it wasn't you, ignore this message."),
    ("Complete your application to Larkspur", "You left something behind! Your application for Business Analyst is saved but hasn't been submitted. Finish it in two minutes before the role closes on Friday."),
    ("Free webinar: how to ace job interviews", "Join our career coaches this Thursday at 7pm for a free webinar on interview skills, salary negotiation and handling tough questions. Reserve your spot - limited seats. Bonus: get a special offer on 1-to-1 coaching."),
    ("Your Career Insights for December", "This month in the Singapore job market: hiring demand in logistics, healthcare and tech, plus what salaries look like for fresh graduates. Read the full report on our blog."),
    ("Automatic reply: Out of office", "Thank you for your message. I am away until 4 January with limited access to email. If your matter is urgent, please contact Valerie Ong at the front desk."),
    ("Mail delivery failed: returning message to sender", "This is the mail system. Your message could not be delivered to hr@example.invalid. Reason: 550 5.1.1 user unknown. No further attempts will be made."),
    ("Rate your experience with our recruiters", "Hi Chloe, we'd love your feedback! It takes 2 minutes and helps us improve how we treat candidates. As a thank you, you'll be entered into a draw to win a $50 voucher."),
    ("Invoice #44102 for your résumé review", "Thank you for your order. Attached is your invoice for the professional résumé review. Your writer will deliver the draft within three working days."),
    ("Upgrade now: 50% offer on Premium", "For 48 hours only, enjoy 50% off our Premium job seeker plan. See who viewed your profile, get featured to recruiters and access interview question banks. Offer ends Sunday midnight."),
    ("Weekly team update", "Hi all, quick update: the Q4 report is due Friday, please send me your inputs by Wednesday. The offsite is confirmed for 20 January. Thanks, Hafiz"),
    ("Career fair: Meet 80 employers on 23 January", "Registration is open for the Singapore career fair. Bring printed copies of your resume and get on-the-spot interviews with participating employers. Free entry with online registration."),
    ("Someone viewed your profile", "A recruiter at a company in the financial services industry viewed your profile this week. Upgrade to see who and message them directly."),
    ("Terms of service update", "We are updating our terms of service and privacy notice effective 1 February. You do not need to do anything. Read the changes on our website."),
    ("Confirm your email address", "Please confirm that this is your email address by clicking the button below. Your account will not be active until you do."),
    ("Your LinkedIn-style connection request", "Wei Ling Tan wants to connect with you. Accept to grow your professional network and discover new opportunities."),
    ("Newsletter: salary guide 2027", "Our 2027 Singapore salary guide is out. See average salaries by industry and seniority, and which skills command a premium. Download it free."),
    ("Your payslip for December", "Dear colleague, your payslip for December is available in the HR portal. If you notice any discrepancies, please contact payroll by the 25th."),
    ("Interview tips from our coaches", "Five ways to stand out in your next interview: research the company, prepare stories, ask good questions, follow up and stay calm. Read more on our blog. Our interview prep course starts next week."),
    ("Your application tracker summary", "Here is your weekly summary: 3 saved jobs, 1 expiring soon. Pick a role and apply today to keep your streak. This is a general summary and not an update from any employer."),
]
DATA = {"APPLIED": APPLIED, "INTERVIEW": INTERVIEW, "OFFER": OFFER, "REJECTED": REJECTED, "OTHER": OTHER}


def main() -> None:
    rows = []
    for label, items in DATA.items():
        for index, (subject, body) in enumerate(items, start=1):
            rows.append({
                "id": f"hand-{label.lower()}-{index:02d}", "label": label, "split": "handwritten", "template": f"hand-{label.lower()}-{index:02d}",
                "hard_negative": False, "source": "handwritten_by_agent_not_real", "text": f"Subject: {subject}\n\n{body}",
            })
    with OUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} emails to {OUT}: " + ", ".join(f"{k}={len(v)}" for k, v in DATA.items()))


if __name__ == "__main__":
    main()
