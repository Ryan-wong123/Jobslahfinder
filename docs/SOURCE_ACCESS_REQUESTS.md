# Source access requests: FastJobs and JobStreet

Status: DRAFT. Nothing here has been sent. Edit, then send from your own email.

## Why this exists

The scraper is blocked on both sites by a Cloudflare "Just a moment..." challenge
(observed 2026-12-05). That is bot protection, and this project does not bypass
it. The legitimate route is to ask each site for permission or a data feed.

## What is known (and not)

| | JobStreet (SEEK) | FastJobs |
|---|---|---|
| robots.txt | Read. For generic agents it disallows any URL with a query string (`*?`, except `?keywords`, `?advertiserid`), `/api/jobsearch/`, and `/graphql`. Plain listing paths are not blanket-disallowed. No Crawl-delay. | Not read (could not be fetched). Check it yourself in a browser. |
| Website terms | Not read (the page we tried was a 404 and the homepage returned 403). Check the footer "Terms" link yourself. | Not read. Check the footer yourself. |
| API | SEEK has a partner API ([SEEK API Terms of Use](https://sg.employer.seek.com/partners/terms-of-use)). Access needs an approved integration. The terms describe partners building software for advertisers, not aggregators, and forbid copying or storing data beyond that purpose. Do not assume it is available to this project. | Unknown. |

Read the actual terms before relying on any of this. This is not legal advice.

## Draft email: JobStreet / SEEK

Subject: Permission request: academic job-search project, Singapore

Hello,

I am a student at the Singapore Institute of Technology building a non-commercial
job aggregation and application-support project. It links every posting back to
the original source and never submits applications on a user's behalf.

We would like to include JobStreet Singapore listings. Is there an approved way to
do this, such as a data feed, an API for non-commercial or educational use, or
written permission to read public listing pages at a low, agreed request rate?

If none exists, please tell us and we will not include JobStreet.

Thank you,
[Name], [Course/Supervisor], [Contact]

## Draft email: FastJobs

Subject: Permission request: academic job-search project, Singapore

Hello,

(same body as above, with "FastJobs" in place of "JobStreet Singapore".)

## If they say no or do not reply

Disable both sources in the admin page so weekly runs stop reporting failures,
and keep MyCareersFuture and JobsLah. Silence is not permission.
