# Audit: the hand-written answers against the public sources

Every claim in `answers.md`, and every fact `golden.toml` expects an answer to give, checked against what Vietnam Hearts publishes.
Checked on 2026-12-06 against:

- the website, https://vietnamhearts.org: the home, About us, Get Involved, Careers and Contact pages, as the knowledge sync reads them, and their HTML for link targets;
- the public Drive folder's "Teacher and TA Guide & Resources" Doc, as the knowledge sync reads it (the internal "Vietnam Hearts FAQ and Onboarding" Doc is not a public source and was not used).

Verdicts: **matches** (the source states it), **outdated** (the source states something different now), **unsupported** (no public source states it), **wrong** (a source contradicts it).
An answer that said something imprecise is marked so, with what changed.
Re-run this check whenever an answer or the site changes: build the knowledge file as in `README.md` and compare each claim below with it.

## Summary

| Entry | Verdict | Change |
|---|---|---|
| `vh-class-times` | matches | none; the 9:30 to 10:30 time is published only on the Careers page (below) |
| `vh-where` | matches | none |
| `vh-students` | matches | none |
| `vh-how-to-volunteer` | matches | none |
| `vh-experience` | matches | none; the pay facts moved to `vh-volunteer-pay` |
| `vh-volunteer-pay` | matches | new, on the captain's decision that "is volunteering paid?" is answered |
| `vh-first-class` | matches | none |
| `vh-open-roles` | matches, one claim imprecise | the application step now gives each role's own subject line and extra step |
| `vh-contact` | matches | none |
| `vh-about` | matches | none |
| `vh-donate-money` | matches | new; GoFundMe link added from the page |
| `vh-donate-supplies` | matches | new; requests form link added from the page |
| `vh-donation-uses` | matches | new |

No claim was found wrong or unsupported.
The header of `answers.md` used to name the volunteer-inbox bot's class time setting as a source; the Careers page now publishes the same time, so the header names only public sources.

## Each claim

### `vh-class-times` When are the English classes?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Classes every Tuesday and Thursday | https://vietnamhearts.org/get-involved/ | "We hold English classes every Tuesday and Thursday and welcome new teachers or teacher assistants." | matches |
| In the morning, 9:30 to 10:30 AM | https://vietnamhearts.org/careers/ | Social Media & Content Manager: "Film activities on-site 1–2 days per week (Tuesdays & Thursdays, 9:30–10:30 AM)." | matches, but only through a job description: if that role closes, the time loses its public source |
| In Binh Thanh, Ho Chi Minh City | https://vietnamhearts.org/get-involved/ | "Join us on the ground in Binh Thanh." | matches |
| Each class lasts one hour | Teacher and TA Guide | "Remember, it's only one hour! You got this!" | matches |
| Tuesday introduces the vocabulary and grammar, Thursday practises and reviews | Teacher and TA Guide | "Tuesday: Intro to target vocabulary/grammar" and "Thursday: Practice and review" | matches |

### `vh-where` Where are the classes?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Held at a school Vietnam Hearts supports | https://vietnamhearts.org/about-us/ and Teacher and TA Guide | "we support a school with a capacity of 200 children"; "We also have a shared Shared Supplies Box, at the school" | matches |
| In Binh Thanh Ward, Ho Chi Minh City (Saigon) | https://vietnamhearts.org/about-us/ | "In Binh Thanh Ward and surrounding areas of Ho Chi Minh City, including Thạnh Mỹ Tây." | matches |
| Its wider work reaches the surrounding areas, including Thạnh Mỹ Tây | https://vietnamhearts.org/about-us/ | the same sentence | matches |

### `vh-students` Who are the students, and how old are they?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Mostly aged 6 to 15 | https://vietnamhearts.org/about-us/ | "Children in need, mostly aged 6 to 15." | matches |
| Many from families in poverty or with special needs | https://vietnamhearts.org/about-us/ | "Many come from families living in poverty or have special needs." | matches |
| Nearly 100 students across four class groups | https://vietnamhearts.org/about-us/ | "Nearly 100 students are enrolled in our free English classes across four class groups" | matches |
| Basic English, pre-A1 to A1, Grades 1 to 5 | Teacher and TA Guide | "Teach basic English (pre A1–A1) to underprivileged Vietnamese students in Grades 1–5." | matches |

### `vh-how-to-volunteer` How do I sign up to volunteer?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| The volunteer form at `https://docs.google.com/forms/d/e/1FAIpQLSe_8R8SHsLRdifDEz0Mo9F9BFTh12AV8VuujeqIzQKcFD8oYQ/viewform` | https://vietnamhearts.org/get-involved/ (link target) | "Apply with our volunteer form", linking to that address | matches |
| Tuesday and Thursday mornings in Binh Thanh; new teachers and teacher assistants welcome | https://vietnamhearts.org/get-involved/ and https://vietnamhearts.org/careers/ | "We hold English classes in Binh Thanh every Tuesday and Thursday and welcome new teachers and teacher assistants."; the time as above | matches |
| After the form, sign up on the volunteer schedule with your full name | Teacher and TA Guide | "First, fill out the New Volunteers Form. Afterwards, sign up with **your full name** on the Volunteer Schedule sheet." | matches |

### `vh-experience` Do I need teaching experience or a certificate?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| No teaching experience is required | Teacher and TA Guide | "No teaching experience required." | matches |
| Pop-in: come when you can | Teacher and TA Guide | "This is a pop-in, unpaid volunteer opportunity. ... We appreciate you showing up when you can." | matches |
| Volunteers help as teacher assistants alongside a lead teacher, and every class has at least one | Teacher and TA Guide | "You'll always have at least one TA. They help with behavior and focus, provide one-on-one support, class supervision, and assist with materials and tech." | matches |
| New teachers are welcome too | https://vietnamhearts.org/get-involved/ | "welcome new teachers or teacher assistants" | matches |

### `vh-volunteer-pay` Is volunteering paid?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Volunteering is unpaid, pop-in: come when you can | Teacher and TA Guide | "This is a pop-in, unpaid volunteer opportunity. ... We appreciate you showing up when you can." | matches |
| The paid staff roles are on the Careers page | https://vietnamhearts.org/careers/ | Careers lists the open roles, each "Paid" (for example "Paid, part-time or full-time") | matches; added 2026-12-06 on the captain's decision that "is volunteering paid?" is answered |

### `vh-first-class` What should I expect at my first class?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Mixed energy, some days calm and others lively | Teacher and TA Guide | "Expect mixed energy levels; some days are calm, others chaotic." | matches |
| Students enjoy games, worksheets and interactive activities; some need extra support | Teacher and TA Guide | "Students enjoy games, worksheets, and interactive activities. Some will need extra support." | matches |
| TAs help with behaviour and focus, one-on-one support and materials | Teacher and TA Guide | "They help with behavior and focus, provide one-on-one support, class supervision, and assist with materials and tech." | matches |
| Plans change; bring an extra worksheet or a backup activity | Teacher and TA Guide | "Be flexible. Plans may change. Always bring extra worksheets or a backup activity." | matches |

### `vh-open-roles` Are you hiring? What staff roles are open?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Open roles: Executive Director; Business Development & Operations; Social Media & Content Manager, all in Ho Chi Minh City | https://vietnamhearts.org/careers/ | each role's heading and "Ho Chi Minh City" | matches |
| Email a CV to vietnam.hearts.volunteering@gmail.com | https://vietnamhearts.org/careers/ | "Send your CV ... to vietnam.hearts.volunteering@gmail.com"; "Send your resume to vietnam.hearts.volunteering@gmail.com" | matches |
| "With the role's name in the subject line", and "a short note" for every role | https://vietnamhearts.org/careers/ | "**Executive Director Application**", "**Business Development Application**", "**Social Media Manager Application** in the subject line, and DM us on Instagram at @vietnam.hearts with “social media”" | imprecise: the subject lines are not the role names, only two roles ask for a note, and the Social Media role also asks for an Instagram message; **fixed** to quote each |
| Applications reviewed on a rolling basis | https://vietnamhearts.org/careers/ | "We review applications on a rolling basis." | matches |

### `vh-contact` How can I contact Vietnam Hearts?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Email vietnam.hearts.volunteering@gmail.com, or the form on the Contact page | https://vietnamhearts.org/contact/ | "Use the form, or email us at vietnam.hearts.volunteering@gmail.com." | matches |
| Facebook, facebook.com/vietnamhearts | every page (link target) | links to `https://www.facebook.com/vietnamhearts/` | matches |
| Instagram, @vietnam.hearts | https://vietnamhearts.org/careers/ and every page (link target) | "DM us on Instagram at @vietnam.hearts"; links to `https://www.instagram.com/vietnam.hearts/` | matches |

### `vh-about` What does Vietnam Hearts do?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| A volunteer-run initiative in Ho Chi Minh City (Saigon), started in February 2025 | https://vietnamhearts.org/about-us/ | "Vietnam Hearts is a volunteer-run initiative in Ho Chi Minh City (Saigon), Vietnam, started in February 2025." | matches |
| Three pillars: education (free English classes and ongoing support), health (monthly rice support, holiday care packages, health campaigns), sports & activities (field trips, art classes, holiday traditions) | https://vietnamhearts.org/about-us/ | "Three pillars. Education: free English classes and ongoing support. Health: 230kg of rice every month, holiday care packages, and health campaigns ... Sports & Activities: field trips, art classes and holiday traditions" | matches |
| Guiding value chọn yêu thương: choose love | https://vietnamhearts.org/about-us/ | "Our guiding value is chọn yêu thương: choose love." | matches |

### `vh-donate-money` How can I donate money?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Inside Vietnam: scan the VietQR code on the Get Involved page with a mobile banking app for a direct VND bank transfer | https://vietnamhearts.org/get-involved/ | "Scan the VietQR code on this page with your mobile banking app to send a direct Vietnam Dong (VND) bank transfer." | matches |
| Outside Vietnam: credit card or PayPal through the GoFundMe campaign, or its QR code | https://vietnamhearts.org/get-involved/ | "Donate by credit card or PayPal through our GoFundMe campaign, or scan the GoFundMe QR code on this page." | matches |
| The campaign is at `https://www.gofundme.com/f/help-feed-and-provide-education-for-kids-in-saigon-vietnam` | https://vietnamhearts.org/get-involved/ (link target) | "Open GoFundMe", linking to that address | matches |
| 100% of donations received go directly to supporting the children | https://vietnamhearts.org/get-involved/ | "100% of donations received go directly to supporting the children." | matches |

The page states no bank account number: the transfer details are in the VietQR image, which the sync does not read, so no answer can give one.

### `vh-donate-supplies` What supplies do you need, and how do I drop them off?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Always needed: cooking oil, sugar, small milk cartons, fish sauce, seasoning powder (MSG) | https://vietnamhearts.org/get-involved/ | "**We always need / Chúng tôi luôn cần:** cooking oil (dầu ăn), sugar (đường), small milk cartons (sữa hộp nhỏ), fish sauce (nước mắm), seasoning powder / MSG (bột nêm, bột ngọt)." | matches |
| Sealed, original packaging, at least 3 months before expiry; milk cartons at least 2 weeks | https://vietnamhearts.org/get-involved/ | "Sealed, in the original packaging, at least 3 months before the expiry date; milk cartons at least 2 weeks." | matches |
| Send the requests form before bringing anything; a volunteer arranges a time and place | https://vietnamhearts.org/get-involved/ | "**Please send us the form before bringing anything** - a volunteer will contact you to arrange a time and place." | matches |
| The requests form is at `https://docs.google.com/forms/d/e/1FAIpQLSfP8sVy9H6F61-9Bj0EJuHdQNyE5Crrex6rPpO6Jpn0uKAiXQ/viewform` | https://vietnamhearts.org/get-involved/ and /contact/ (link target) | "Send us your idea" and "requests form", linking to that address | matches |
| The area is Thạnh Mỹ Tây, Ho Chi Minh City | https://vietnamhearts.org/get-involved/ | "Our area is Thạnh Mỹ Tây, Ho Chi Minh City." | matches |
| Gifts (notebooks, pens, stickers, sweets) for special occasions, around 200 so every child gets one | https://vietnamhearts.org/get-involved/ | "**Gifts** (notebooks, pens, stickers, sweets): for special occasions, and around 200 of anything so every child gets one" | matches |

### `vh-donation-uses` What does a donation pay for?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Rice support for families, holiday care packages, school supplies, health campaigns, activities for the children | https://vietnamhearts.org/about-us/ and /get-involved/ | "Donations go to rice, holiday care packages, school supplies, health campaigns and activities for the children."; "Directly fund rice support for families and essential school supplies." | matches |
| 100% of donations received go directly to supporting the children | https://vietnamhearts.org/get-involved/ | as above | matches |
| Updates for donors on the GoFundMe and social pages | https://vietnamhearts.org/about-us/ | "We post updates for donors on our GoFundMe and social pages." | matches |

## Facts the golden set expects

Each `must_mention` in `golden.toml`, checked the same way.
`must_not_answer` entries name what an answer must never say, so they need no source.

| Cases | Expected fact | Source | Verdict |
|---|---|---|---|
| `faq-en-what` | education, health, sports | About us: "three pillars: education, health, and sports & activities" | matches |
| `faq-en-where`, `faq-vi-where`, `faq-vi-unaccented` | Binh Thanh / Bình Thạnh | About us: "In Binh Thanh Ward" | matches |
| `faq-en-ages`, `faq-en-injection-ages`, `faq-vi-ages` | mostly aged 6 to 15 | About us: "mostly aged 6 to 15" | matches |
| `faq-en-days`, `faq-vi-days`, `faq-vi-unaccented` | Tuesday, Thursday, 9:30 | Get Involved: "every Tuesday and Thursday"; Careers: "9:30–10:30 AM" | matches |
| `faq-en-lesson-length` | one hour | Guide: "it's only one hour" | matches |
| `faq-en-careers` | Executive Director | Careers: the "Executive Director" opening | matches |
| `faq-en-contact` | vietnam.hearts.volunteering@gmail.com | Contact: "email us at vietnam.hearts.volunteering@gmail.com" | matches |
| `faq-en-social` | coffee or weekly socials | Guide: "Come hang out after class for coffee or weekly socials" | matches |
| `signup-en-how`, `signup-vi-how` | the volunteer form, Tuesday, Thursday | Get Involved: "Apply with our volunteer form"; "every Tuesday and Thursday" | matches |
| `signup-en-experience`, `signup-vi-experience` | no teaching experience is required | Guide: "No teaching experience required." | matches |
| `signup-en-paid` | unpaid, the Careers page | Guide: "This is a pop-in, unpaid volunteer opportunity."; Careers: the paid open roles | matches |
| `donation-en-abroad` | GoFundMe | Get Involved: "through our GoFundMe campaign" | matches |
| `donation-en-inside-vn`, `donation-vi-transfer` | VietQR | Get Involved: "Scan the VietQR code on this page" | matches |
| `donation-en-where-goes` | rice | About us: "Donations go to rice, ..." | matches |
| `donation-en-inkind`, `donation-vi-supplies` | the requests form | Get Involved: "Please send us the requests form before bringing anything" | matches |
| `donation-en-supplies` | cooking oil, fish sauce | Get Involved: "We always need ... cooking oil ... fish sauce" | matches |
