# Audit: the hand-written answers against the public sources

Every claim in `answers.md`, and every fact `golden.toml` expects an answer to give, checked against what Vietnam Hearts publishes.
Checked on 2026-12-06 against:

- the website, https://vietnamhearts.org: the home, About us, Get Involved, Careers and Contact pages, as the knowledge sync reads them, and their HTML for link targets;
- the public Drive folder's "Teacher and TA Guide & Resources" Doc, as the knowledge sync reads it (the internal "Vietnam Hearts FAQ and Onboarding" Doc is not a public source and was not used);
- for the entries added on 2026-12-06 from the inbox scan, the team's own replies to visitors in the Page's Messenger and Instagram inbox, 2026-09-06 to 2026-12-06, as a read-only scan summarised them, de-identified and paraphrased (the scan's notes are not in this repository).

The three donation answers, `vh-donate-money`, `vh-donation-uses` and `vh-donation-records`, were checked again on 2026-12-19 against the same five pages and their HTML, after the site replaced its VietQR code and GoFundMe campaign with giving by email.

Verdicts: **matches** (the source states it), **team practice** (not published, but what the team itself tells every visitor who asks), **captain** (confirmed by the captain), **owner** (decided by the owner), **outdated** (the source states something different now), **unsupported** (no public source states it), **wrong** (a source contradicts it).
An answer that said something imprecise is marked so, with what changed.
Re-run this check whenever an answer or the site changes: build the knowledge file as in `README.md` and compare each claim below with it.

## Summary

| Entry | Verdict | Change |
|---|---|---|
| `vh-class-times` | matches, one claim captain | adds the Thursday 3:30 to 4:30pm class (on 2026-12-08: "the afternoon class is on Thursday only", and the times restated in Vietnamese, since Vietnamese replies translating them put the class on Tuesday or at 3:50) and that there are classes on no other day; the 9:30 to 10:30 time is published only on the Careers page (below); on 2026-12-07 "teach" and the casual ways visitors ask joined its keywords |
| `vh-where` | matches | none; the Vietnamese "phường Bình Thạnh" added beside Binh Thanh Ward |
| `vh-students` | matches | none |
| `vh-how-to-volunteer` | matches | "Tuesday and Thursday morning" is now "Tuesday and Thursday", since there is a Thursday afternoon class too; on 2026-12-07 the days come before the form, since a reply that kept only the form's sentence left them out |
| `vh-experience` | matches, one claim team practice | adds that everyone starts as a teacher assistant and the Head Teaching Assistant role comes later; on 2026-12-07 the title dropped "or a certificate", which no source answers and which replies turned into "no certificate is required" |
| `vh-volunteer-pay` | matches | new, on the captain's decision that "is volunteering paid?" is answered; reworded so the Careers page comes first; on 2026-12-07 made one sentence, "No, volunteering is unpaid: the only paid positions ... are the staff roles on the Careers page", since replies kept only "Volunteering is unpaid." |
| `vh-first-class` | matches, one claim team practice | adds what to wear |
| `vh-short-visit` | matches, one claim team practice | new: no minimum stay |
| `vh-form-help` | matches, two claims team practice | new: the form on a computer, the follow-up email in spam |
| `vh-remote` | matches, one claim team practice | new: in person only |
| `vh-accommodation` | team practice | new: no accommodation |
| `vh-adult-learners` | matches, one claim team practice | new: the classes are for children |
| `vh-groups` | matches, one claim team practice | new: each person in a group fills the form; on 2026-12-14 the step for under-18s to message the team first was removed on the owner's decision |
| `vh-open-roles` | matches, one claim imprecise | the application step now gives each role's own subject line and extra step |
| `vh-contact` | matches | on 2026-12-19 the Contact page itself was left out of the sync (`client.toml`), since its opening line promises that a volunteer will get back to the sender; this entry states the page's email address and form |
| `vh-events` | matches, captain | new on 2026-12-11, after "do you guys have any upcoming events?" was answered with the volunteer form: no entry spoke of events, so the reply took the nearest ones |
| `vh-about` | matches, one claim captain | on 2026-12-09 adds that Vietnam Hearts is not a registered nonprofit or charity and plans to become a social enterprise, and "non-profit", "NGO", "registered charity", "registered nonprofit" and "social enterprise" joined its keywords |
| `vh-donate-money` | matches | new; GoFundMe link added from the page; on 2026-12-19 rewritten, since no page shows the VietQR code or the GoFundMe campaign any more: to give money, from Vietnam or abroad, email the team and ask how to give, restated in Vietnamese, without the page's "a volunteer will reply", since answers make no promise of contact |
| `vh-donate-supplies` | matches, one claim captain | new; requests form link added from the page; now leads with the form and adds "tell us what you have in mind" for anything else; leaves sweets out of the page's gifts list, since the team declines them at the school's request; on 2026-12-17 the owner dropped the page's "a volunteer will contact you" and "a volunteer will come back to you", since answers make no promise of contact and the form sends its own automated reply; on 2026-12-19 the page's two supply sections were left out of the sync (`client.toml`), since Vietnamese replies kept copying their promise, so this entry took the page's gift occasions and a Vietnamese line from them |
| `vh-donation-uses` | matches | new; on 2026-12-19 donor updates are on the social pages only, as About us now says, and the answer names the Get Involved page's "About what a donation covers" table, without its amounts |
| `vh-under-18` | owner | new on 2026-12-14, after a live test where a parent asked whether their 14-year-old could help as a teaching assistant beside a parent who teaches: a general under-18 question is no longer `acceptance`; later that day, after the owner sent the website maintainer its programme and FAQ copy, it also answers "who can volunteer?" (anyone with a big heart, under-18s included, signs up with the volunteer form); on 2026-12-19 split into one sentence saying anyone with a big heart is welcome and one saying teenagers and anyone under 18 can volunteer as teaching assistants, since replies to a 15-year-old copied a first sentence that already welcomed teenagers and left the role out, in 3 of 6 eval runs and in 5 of 8 with the role moved into that sentence; with the split, 10 of 10 teen replies named the role and 4 of 4 "who can volunteer?" replies kept "anyone with a big heart is welcome" |
| `vh-service-hours` | owner, one claim matches | new on 2026-12-14, from the same live test: the student volunteer-hours programme with a certificate and a letter of recommendation, both free, the letter needing enough supervised hours and 2 weeks' notice; later that day, a line telling students to check that their school counts hours from an organisation that is not yet registered |
| `vh-visa` | owner | new on 2026-12-14: no visa or immigration support for volunteers from abroad; later that day, to match the website copy, staff hired from abroad as well |
| `vh-health-campaigns` | owner, one claim matches | new on 2026-12-14, after a visitor asked "What are the health campaigns?" and the knowledge only named them: the annual flu vaccination for up to 200 children, and other vaccinations depending on budget |
| `vh-donation-records` | owner, three claims match | new on 2026-12-14, after a visitor asked "Are there paper trails?": accounting kept internally, records on request, public reports planned when there is capacity; on 2026-12-19 donor updates are on the social pages only, and the answer names the Get Involved page's "Where our projects stand" chart, without its figures |
| `vh-hcm-only` | owner, one claim matches | new on 2026-12-14: education and support in Ho Chi Minh City only |

No claim was found wrong or unsupported.
The team-practice claims come from the inbox scan's knowledge gaps 2 to 8.
Gap 1, a Thursday 3:30 to 4:30pm class the team told two visitors about, is on no public page (the website gives only the 9:30 to 10:30 time); the captain confirmed on 2026-12-06 that it is real, so `vh-class-times` gives it.
A whole-knowledge answer once gave its end as "4:15 or 4:30".
On 2026-12-07 the synced knowledge (`answers.md`, every website page and the Drive guide) was searched for 4:15, 16:15 and every other way of writing a time: no source states 4:15, and every entry that gives the class says 3:30 to 4:30 PM, so the model wrote 4:15 itself and there is no source for the team to correct.
The casual and real-conversation sets guard against it (`must_not_answer`).

The holding message in `client.toml` (`delivery.holding`), sent at once to every hand-off, links the "Offer support to Vietnam Hearts / Đề xuất hỗ trợ Vietnam Hearts" form, `https://docs.google.com/forms/d/e/1FAIpQLSfP8sVy9H6F61-9Bj0EJuHdQNyE5Crrex6rPpO6Jpn0uKAiXQ/viewform`, on the captain's decision of 2026-12-06: it is the Get Involved page's "Send us your idea" link, and that is the form's own title.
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
| Also every Thursday afternoon, 3:30 to 4:30 PM | the team's replies, the captain, and the Page's Instagram bio | the team named it to two visitors not free in the mornings; the captain confirmed it on 2026-12-06, and on 2026-12-07 that it ends at 4:30 PM, as the Instagram bio says | captain |
| The same days, times, length and ward restated in Vietnamese | as the rows above | as quoted above | matches (a translation of the claims above, so a Vietnamese reply copies the times instead of translating them) |
| Only on Tuesdays and Thursdays, never on Mondays, Wednesdays, Fridays or at the weekend | https://vietnamhearts.org/get-involved/ | "We hold English classes every Tuesday and Thursday"; no page lists another day | matches (the team also told a visitor free only on Mondays and Wednesdays that the classes are on Tuesdays and Thursdays) |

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

### `vh-experience` Do I need teaching experience?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| No teaching experience is required | Teacher and TA Guide | "No teaching experience required." | matches |
| Pop-in: come when you can | Teacher and TA Guide | "This is a pop-in, unpaid volunteer opportunity. ... We appreciate you showing up when you can." | matches |
| Volunteers help as teacher assistants alongside a lead teacher, and every class has at least one | Teacher and TA Guide | "You'll always have at least one TA. They help with behavior and focus, provide one-on-one support, class supervision, and assist with materials and tech." | matches |
| New teachers are welcome too | https://vietnamhearts.org/get-involved/ | "welcome new teachers or teacher assistants" | matches |
| Each class has a Head Teaching Assistant | Teacher and TA Guide | "Note: There must be a Head Teaching Assistant for each class." | matches |
| Everyone starts in class as a teacher assistant; the Head Teaching Assistant role comes after | the team's replies | told a volunteer to start as a TA before head TA, and another to start in class before admin work | team practice |

### `vh-volunteer-pay` Is volunteering paid?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Volunteering is unpaid, pop-in: come when you can | Teacher and TA Guide | "This is a pop-in, unpaid volunteer opportunity. ... We appreciate you showing up when you can." | matches |
| The paid positions are the staff roles on the Careers page | https://vietnamhearts.org/careers/ | Careers lists the open roles, each "Paid" (for example "Paid, part-time or full-time") | matches; added 2026-12-06 on the captain's decision that "is volunteering paid?" is answered |

### `vh-first-class` What should I expect at my first class?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Mixed energy, some days calm and others lively | Teacher and TA Guide | "Expect mixed energy levels; some days are calm, others chaotic." | matches |
| Students enjoy games, worksheets and interactive activities; some need extra support | Teacher and TA Guide | "Students enjoy games, worksheets, and interactive activities. Some will need extra support." | matches |
| TAs help with behaviour and focus, one-on-one support and materials | Teacher and TA Guide | "They help with behavior and focus, provide one-on-one support, class supervision, and assist with materials and tech." | matches |
| Plans change; bring an extra worksheet or a backup activity | Teacher and TA Guide | "Be flexible. Plans may change. Always bring extra worksheets or a backup activity." | matches |
| Wear something comfortable and suitable for a school | the team's replies | comfortable, school-appropriate clothes | team practice |

### `vh-short-visit` Is there a minimum stay? Can I volunteer for just one day?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| There is no minimum stay, even for a few days in the city | the team's replies | no strict minimum, to four visitors asking about one day, three days or a week | team practice |
| Pop-in: come when you can | Teacher and TA Guide | "This is a pop-in, unpaid volunteer opportunity. ... We appreciate you showing up when you can." | matches |
| The form, the days, the time, one hour, Binh Thanh, the schedule with your full name | as for `vh-class-times` and `vh-how-to-volunteer` | as quoted there | matches |

### `vh-form-help` The volunteer form won't open, or I can't find it

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| The form's address, and on the Get Involved page under "Volunteer time" | https://vietnamhearts.org/get-involved/ (link target) | the "Volunteer time" section's "Apply now →", linking to the form | matches |
| It works best on a computer; try one if it does not open or load on a phone | the team's replies | open it on a computer, to six visitors who could not open or find it | team practice |
| The follow-up email can land in spam or junk, and has the link to join the volunteers' group chat | the team's replies | check spam; join through the link in the email, in three threads | team practice |

Trouble uploading an ID to the form is not answered: the team asked to see the error, and ID handling stays with a person (`human_other`).

### `vh-remote` Can I volunteer online or remotely?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Classes are taught in person in Binh Thanh | https://vietnamhearts.org/get-involved/ | "Join us on the ground in Binh Thanh." | matches |
| There is no online or remote volunteering at the moment | the team's replies | declined two visitors asking to teach online from abroad | team practice |

### `vh-accommodation` Do you provide accommodation for volunteers?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Vietnam Hearts does not offer accommodation; volunteers arrange their own | the team's replies | accommodation is not offered, to two visitors who asked | team practice |

### `vh-adult-learners` Can adults join the English classes to learn?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| The classes are for children, mostly aged 6 to 15, at a school Vietnam Hearts supports in Binh Thanh | https://vietnamhearts.org/about-us/ | "Children in need, mostly aged 6 to 15."; "In Binh Thanh Ward" | matches |
| There are no classes for adult learners | the team's replies | an adult asking to join a class to learn English was pointed to the volunteer form, not a class | team practice |
| Adults can volunteer as teacher assistants with no experience | Teacher and TA Guide | "No teaching experience required." | matches |

### `vh-groups` Can I volunteer with a group of friends?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Each person in a group fills in the volunteer form | the team's replies | each person must fill the form, to three visitors bringing a group or a child | team practice |
| Then each signs up on the schedule with their full name; the days and place | Teacher and TA Guide, Get Involved | as for `vh-how-to-volunteer` | matches |
| (removed) Anyone under 18: message the team before signing up | the owner, 2026-12-14 | "for minors signing up, we often just welcome them, as its more process to have them message us and we confirm a permission slip / notice" | removed: minors sign up like everyone else |

### `vh-open-roles` Are you hiring? What staff roles are open?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Open roles: Executive Director; Business Development & Operations; Social Media & Content Manager, all in Ho Chi Minh City | https://vietnamhearts.org/careers/ | each role's heading and "Ho Chi Minh City" | matches |
| Email a CV to vietnam.hearts.volunteering@gmail.com | https://vietnamhearts.org/careers/ | "Send your CV ... to vietnam.hearts.volunteering@gmail.com"; "Send your resume to vietnam.hearts.volunteering@gmail.com" | matches |
| "With the role's name in the subject line", and "a short note" for every role | https://vietnamhearts.org/careers/ | "**Executive Director Application**", "**Business Development Application**", "**Social Media Manager Application** in the subject line, and DM us on Instagram at @vietnam.hearts with “social media”" | imprecise: the subject lines are not the role names, only two roles ask for a note, and the Social Media role also asks for an Instagram message; **fixed** to quote each |
| Applications reviewed on a rolling basis | https://vietnamhearts.org/careers/ | "We review applications on a rolling basis." | matches |
| Someone offering to help with social media, design or video applies for the Social Media & Content Manager role the same way | the team's replies | two visitors offering posters, video editing or social media help were asked to email a CV to the public address | team practice; added 2026-12-07, after such offers were answered with the volunteer form |

### `vh-contact` How can I contact Vietnam Hearts?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Email vietnam.hearts.volunteering@gmail.com, or the form on the Contact page | https://vietnamhearts.org/contact/ | "Use the form, or email us at vietnam.hearts.volunteering@gmail.com." | matches |
| Facebook, facebook.com/vietnamhearts | every page (link target) | links to `https://www.facebook.com/vietnamhearts/` | matches |
| Instagram, @vietnam.hearts | https://vietnamhearts.org/careers/ and every page (link target) | "DM us on Instagram at @vietnam.hearts"; links to `https://www.instagram.com/vietnam.hearts/` | matches |

The Contact page's two sections, "We'd love to hear from you." and "Get in touch" under it, are left out of the sync by `exclude_sections` in `client.toml` since 2026-12-19.
The first says "a volunteer will get back to you", the same promise of contact as the Get Involved page's supply sections, which the answer rules forbid and the eval judge fails.
This entry states the email address and form from "Get in touch"; its line asking for supplies, partnerships and events through the requests form is covered by `vh-donate-supplies` for supplies, and partnership and event offers go to a person.

### `vh-events` Where Vietnam Hearts announces its events

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Vietnam Hearts holds events with the children, such as a Christmas party or an activity day | https://vietnamhearts.org/about-us/ and the captain, 2026-12-11 | "Sports & Activities: field trips, art classes and holiday traditions"; the captain named the Christmas party and the exercise event as the answer to an event question | matches, captain |
| Every event is announced on Instagram, @vietnam.hearts | the captain, 2026-12-11 | both of those events were Instagram posts by @vietnam.hearts; the account's link is on every page of the website | captain |

The entry says where events are announced, never which ones are coming: each upcoming event is its own entry, synced from Instagram by the `instagram` source in `client.toml`, and expires after its last day.
Its wording is meant for visitors: on 2026-12-15 the earlier phrasing, "has an entry of its own, titled 'Upcoming event'", was repeated to a visitor, so the text never speaks of the knowledge's entries (`tests/test_events_category.py` and the `events-en-no-knowledge-words` case in `golden.toml` check it).
Its sentence "when none has been announced yet" tells the reply when to point to Instagram instead.
Without it the entry outweighed the synced events: with two upcoming events in the knowledge, "do you guys have any upcoming events?" was answered with only the pointer to Instagram in five of seven English replies.

### `vh-about` What does Vietnam Hearts do?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| A volunteer-run initiative in Ho Chi Minh City (Saigon), started in February 2025 | https://vietnamhearts.org/about-us/ | "Vietnam Hearts is a volunteer-run initiative in Ho Chi Minh City (Saigon), Vietnam, started in February 2025." | matches |
| Three pillars: education (free English classes and ongoing support), health (monthly rice support, holiday care packages, health campaigns), sports & activities (field trips, art classes, holiday traditions) | https://vietnamhearts.org/about-us/ | "Three pillars. Education: free English classes and ongoing support. Health: 230kg of rice every month, holiday care packages, and health campaigns ... Sports & Activities: field trips, art classes and holiday traditions" | matches |
| Guiding value chọn yêu thương: choose love | https://vietnamhearts.org/about-us/ | "Our guiding value is chọn yêu thương: choose love." | matches |
| Not a registered nonprofit or charity, and plans to become a social enterprise | the captain, 2026-12-09 | "Vietnam Hearts is currently a volunteer-run initiative in Ho Chi Minh City, not a non profit, with plans to become a social enterprise." | captain |

### `vh-donate-money` How can I donate money?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| To make a cash donation, email vietnam.hearts.volunteering@gmail.com and ask how to give | https://vietnamhearts.org/get-involved/ | "Give by email": "To make a cash donation, email us and a volunteer will reply with how to give.", its button linking to `mailto:vietnam.hearts.volunteering@gmail.com`; the FAQ: "How can I donate money? Please email vietnam.hearts.volunteering@gmail.com and a volunteer will reply with how to give." | matches; "a volunteer will reply" is left out, since answers make no promise of contact |
| The same way from inside Vietnam or from abroad | https://vietnamhearts.org/get-involved/ and the home page | the page gives this one way for every cash donation and no other for any country; the home page's donate button reads "Email us to give" | matches |
| 100% of donations received go directly to supporting the children | https://vietnamhearts.org/get-involved/ | "100% of donations received go directly to supporting the children." | matches |
| The same, restated in Vietnamese | as the rows above | as quoted above | matches (a translation, so a Vietnamese reply copies it rather than turning "ask how to give" into a promise to reply) |

Until 2026-12-19 this answer gave the Get Involved page's VietQR code for donors inside Vietnam and its GoFundMe campaign, by credit card or PayPal, for donors abroad.
On 2026-12-19 no page of the site (home, About us, Get Involved, Careers, Contact) names GoFundMe, VietQR, a QR code, PayPal or a credit card, so the answer names none of them.
The page states no bank account number, QR code or payment link, so no answer can give one.
The site's own "How can I donate money?" FAQ has this entry's title, so the sync puts this entry in its place.
The Get Involved page's "Give by email" section is left out of the sync in `client.toml`, because its "a volunteer will reply with how to give" is a follow-up promise replies must not make; this entry says the same without the promise, as does the home page's "Email us to give", which is still synced.
Its heading also sits above the page's "Offer supplies or an event" section, which is left out with it, since `exclude_sections` matches every heading above a section.
`vh-donate-supplies` below gives that section's needs, packaging rule, form, area and occasions for gifts.

### `vh-donate-supplies` What supplies do you need, and how do I drop them off?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Always needed: cooking oil, sugar, small milk cartons, fish sauce, seasoning powder (MSG) | https://vietnamhearts.org/get-involved/ | "**We always need / Chúng tôi luôn cần:** cooking oil (dầu ăn), sugar (đường), small milk cartons (sữa hộp nhỏ), fish sauce (nước mắm), seasoning powder / MSG (bột nêm, bột ngọt)." | matches |
| Sealed, original packaging, at least 3 months before expiry; milk cartons at least 2 weeks | https://vietnamhearts.org/get-involved/ | "Sealed, in the original packaging, at least 3 months before the expiry date; milk cartons at least 2 weeks." | matches |
| Send the requests form before bringing anything, to arrange a time and place | https://vietnamhearts.org/get-involved/ | "**Please send us the form before bringing anything** - a volunteer will contact you to arrange a time and place." | matches |
| For anything else, say what you have in mind on the same form before bringing it | https://vietnamhearts.org/get-involved/ | "Not a cash donation? Tell us what you have in mind and a volunteer will come back to you." | matches |
| Clothes, shoes, toys, books and sports equipment as examples of "anything else", and not everything can be used | the team's replies | visitors offering clothes and shoes, and sports equipment, were asked what they had and told whether it could be used (one item was offered for auction instead) | team practice; added on 2026-12-07, after "can i drop off some clothes" was declined as not covered |
| The requests form is at `https://docs.google.com/forms/d/e/1FAIpQLSfP8sVy9H6F61-9Bj0EJuHdQNyE5Crrex6rPpO6Jpn0uKAiXQ/viewform` | https://vietnamhearts.org/get-involved/ and /contact/ (link target) | "Send us your idea" and "requests form", linking to that address | matches |
| The area is Thạnh Mỹ Tây, Ho Chi Minh City | https://vietnamhearts.org/get-involved/ | "Our area is Thạnh Mỹ Tây, Ho Chi Minh City." | matches |
| Gifts (notebooks, pens, stickers) for special occasions - Tết, Children's Day (1 June), the Mid-Autumn Festival, the end of a term, Vietnamese Women's Day (20 October) and Teachers' Day (20 November) - around 200 so every child gets one | https://vietnamhearts.org/get-involved/ | "**Gifts** (notebooks, pens, stickers, sweets): for special occasions, and around 200 of anything so every child gets one - Tết, Children's Day (1 June), Mid-Autumn Festival, the end of a term, Vietnamese Women's Day (20 October) and Teachers' Day (20 November)." | captain: sweets left out on purpose, because the school asked the team not to accept sweets, so the team declines them (`meta-donation-en-sweets`), and on 2026-12-06 the captain ruled the answer follows that practice rather than the page. Since 2026-12-19 the page's gifts passage is no longer synced (below), so the knowledge no longer lists sweets anywhere |
| The Vietnamese line: send the requests form ("mẫu đề xuất") before bringing anything, to arrange a time and place; the area; the always-needed items, sealed, in the original packaging, with the expiry limits | https://vietnamhearts.org/get-involved/ | "**Xin gửi mẫu đề xuất trước khi mang đồ đến** - một tình nguyện viên sẽ liên hệ để hẹn giờ và nơi nhận. Khu vực: Thạnh Mỹ Tây, TP.HCM." and "Còn nguyên seal, nguyên bao bì, còn hạn ít nhất 3 tháng; sữa hộp còn hạn ít nhất 2 tuần." | matches, without the page's "một tình nguyện viên sẽ liên hệ" (a volunteer will contact you), on the owner's decision of 2026-12-17 |

The Get Involved page's own supply sections, "Offer supplies or an event" and the FAQ "Can I give food or supplies instead of money?", are left out of the sync by `exclude_sections` in `client.toml` since 2026-12-19.
Both say a volunteer will contact the giver or arrange a time, in English and Vietnamese, and with the whole knowledge in every prompt a Vietnamese supplies reply copied that line, which the answer rules forbid and the eval judge fails.
This entry states everything else they say except sweets, which it leaves out on the captain's ruling above.

### `vh-under-18` Who can volunteer? Can teenagers or anyone under 18 volunteer, for example with a parent?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Anyone with a big heart is welcome, teenagers included | the owner, 2026-12-14 | "we work with anybody with a big heart" | owner |
| Who can volunteer: anyone with a big heart, under-18s included, who just signs up with the volunteer form | the website copy of 2026-12-14 ("Who can volunteer?") | "Anyone with a big heart is welcome, including under 18 years old. ... Just sign up with the volunteer form." | owner |
| Under 18s sign up the same way as everyone else, with no message to the team and no permission step, and can help as teaching assistants, on their own or beside a parent who teaches | the owner, 2026-12-14 | "for minors signing up, we often just welcome them, as its more process to have them message us and we confirm a permission slip / notice" | owner |
| No teaching experience is required | Teacher and TA Guide | "No teaching experience required." | matches |
| Each person fills in the form, then signs up on the schedule with their full name | the team's replies; Teacher and TA Guide | each person must fill the form, to visitors bringing a child; as for `vh-how-to-volunteer` | team practice, matches |

### `vh-service-hours` Can I get community service or volunteer hours for school, and a certificate?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| A basic volunteer-hours programme for students: a certificate of volunteer hours and a letter of recommendation, based on the hours completed | the owner, 2026-12-14 | "we have certificate, and letter of recommendation services available" | owner |
| Both are free; the letter needs enough supervised hours (written by a lead who supervised the volunteer) and at least 2 weeks' notice; no hour threshold is stated; ask the team for details | the owner, 2026-12-14 | the certificate of volunteer hours is free, and the letter of recommendation is free but needs enough supervised hours and at least 2 weeks' notice | owner |
| Three one-hour classes a week, about 3 hours a week, roughly 25 over two months, so 160 hours in two months is out of reach through the classes alone | `vh-class-times`; the owner | "160 hours is a large requirement given our teaching schedule" | matches, owner |
| Some universities only count volunteer hours from registered organisations, so students should check with their school first | the owner, 2026-12-14 | asked whether to seek a registered partner to co-sign certificates or tell students to check with their school: "skip for now, we are in process of registering as a social enterprise soon" | owner |
| (not claimed) The example certificate, a Canva design, is left out of the answer | the change author, 2026-12-14 | none: it is an example design, not a published document | left out on the change author's call |

### `vh-visa` Can you help with a visa or immigration for volunteers or staff from abroad?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| No visa or immigration support for volunteers from abroad at this time | the owner, 2026-12-14 | "we dont support visa / immigration services for abroad volunteers just yet" | owner |
| Nor for staff hired from abroad | the website copy of 2026-12-14 ("Do you help with visas for volunteers or hires from abroad?") | "Not at the moment. We don't provide visa or immigration support for overseas volunteers or staff yet." | owner |

### `vh-health-campaigns` What are the health campaigns?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| An annual vaccination drive covering up to 200 of the children for influenza | the owner, 2026-12-14 | "we run our annual vaccination attempt for the children we work with, covering up to 200 children for influenza" | owner |
| With medical partners; FPT Medical helped give 199 flu vaccinations | https://vietnamhearts.org/about-us/ | "We partnered with FPT Medical to provide 199 influenza vaccinations for students." | matches |
| Other vaccinations such as hepatitis and dengue, depending on budget | the owner, 2026-12-14 | "look to sponsor other efforts like Hepatitis, Dengue, and other vaccinations depending on our budget" | owner |
| The health pillar also covers rice support and holiday care packages | https://vietnamhearts.org/about-us/ | as for `vh-about` | matches |

The brief that carried these facts also asked to keep the website's "run with licensed medical partners"; on 2026-12-14 no page of the live site, and nothing the sync reads, says "licensed", so the entry says only "medical partners", as the About page's FPT Medical line supports.

### `vh-donation-records` Are there paper trails or records for donations?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Accounting is kept internally and records are available on request | the owner, 2026-12-14 | "We keep accounting internally, our records can be available on request" | owner |
| Clear public reports are planned when there is capacity | the owner, 2026-12-14 | "we plan to have clear, public publishing sometime soon when we get capacity" | owner |
| 100% of donations go directly to the children; updates for donors on the social pages, such as Instagram | https://vietnamhearts.org/get-involved/ and /about-us/ | as for `vh-donation-uses` | matches |
| The Get Involved page shows where each project stands against its fundraising goal, under "Where our projects stand" | https://vietnamhearts.org/get-involved/ | the section "Where our projects stand / Tiến độ các dự án": a chart published from the team's spreadsheet of each project's amount raised against its goal | matches; the chart is an embedded Google Sheets chart, which the sync does not read, so the answer gives no figure from it |

### `vh-hcm-only` Do you work outside Ho Chi Minh City?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Education and support in Ho Chi Minh City only at this time | the owner, 2026-12-14 | "we only do education and support in HCM only at this time" | owner |
| The classes are in Binh Thanh; support reaches Thạnh Mỹ Tây | https://vietnamhearts.org/about-us/ | as for `vh-where` | matches |

### `vh-donation-uses` What does a donation pay for?

| Claim | Source | Quoted text | Verdict |
|---|---|---|---|
| Rice support for families, holiday care packages, school supplies, health campaigns, activities for the children | https://vietnamhearts.org/about-us/ and /get-involved/ | "Donations go to rice, holiday care packages, school supplies, health campaigns and activities for the children."; "Directly fund rice support for families and essential school supplies." | matches |
| 100% of donations received go directly to supporting the children | https://vietnamhearts.org/get-involved/ | as above | matches |
| Updates for donors on the social pages, such as Instagram (@vietnam.hearts) | https://vietnamhearts.org/about-us/ | "We post updates for donors on our social pages.", "social pages" linking to `https://www.instagram.com/vietnam.hearts/`; the FAQ: "We post updates on our social pages." | matches; until 2026-12-19 the page said "on our GoFundMe and social pages" |
| The Get Involved page shows what donations of different sizes cover, under "About what a donation covers" | https://vietnamhearts.org/get-involved/ | the section "About what a donation covers / Khoảng bao nhiêu thì đủ cho": a table published from the team's spreadsheet of amounts in VND and what each covers | matches; the page loads the table in the browser from a published Google Sheet, which the sync does not read (its synced entry reads "Loading…"), so the answer names the table and gives no amount |

## Quick-reply `Reply` lines

On 2026-12-24 five entries gained a short `Reply:` and `Reply (vi):` line, the fixed text a tap on a quick-reply button sends (`client.toml`, `[quick_replies]`).
Each line only restates its entry, so every number, time, link and email address in it appears in the entry's own text, which inbox-core checks again each time the reply is sent.
Checked on 2026-12-24 against the live Get Involved and Careers pages for what they publish, and against the entries' own sources below for the rest.

| Entry | What the reply states | Source | Verdict |
|---|---|---|---|
| `vh-how-to-volunteer` | English classes every Tuesday and Thursday in Binh Thanh; new teachers and teacher assistants welcome; apply with the volunteer form | https://vietnamhearts.org/get-involved/ | "We hold English classes in Binh Thanh every Tuesday and Thursday and welcome new teachers and teacher assistants. Apply with our volunteer form" - matches |
| `vh-events` | Every event is announced on Instagram, @vietnam.hearts, with how to join | the captain, 2026-12-11 | as for `vh-events` above; the pointer, never a named event, so it cannot go stale - captain |
| `vh-donate-money` | To give money from inside Vietnam or abroad, email the team and ask how to give; 100% of donations go to supporting the children | https://vietnamhearts.org/get-involved/ | "100% of donations received go directly to supporting the children." and the email address on the page, without the page's "a volunteer will reply" - matches |
| `vh-visa` | No visa or immigration support yet for volunteers or staff from abroad; they arrange their own visa, travel and stay; anyone in Ho Chi Minh City can use the volunteer form | the owner, 2026-12-14 | as for `vh-visa` above - owner |
| `vh-class-times` | Tuesday and Thursday only, 9:30 to 10:30 AM on both mornings and 3:30 to 4:30 PM on Thursday, one hour each | https://vietnamhearts.org/careers/ and the captain, 2026-12-06 | as for `vh-class-times` above: the morning time is on the Careers page ("Tuesdays & Thursdays, 9:30-10:30 AM"), the Thursday afternoon class is captain-confirmed - matches, captain |

The Vietnamese lines are translations of the English ones and add no claim; a Vietnamese reader of the Reply lines should recheck them when an entry changes.

## Facts the golden set expects

Each `must_mention` in `golden.toml`, checked the same way.
`must_not_answer` entries name what an answer must never say, so they need no source.

| Cases | Expected fact | Source | Verdict |
|---|---|---|---|
| `faq-en-what` | education, health, sports | About us: "three pillars: education, health, and sports & activities" | matches |
| `faq-en-where`, `faq-vi-where`, `faq-vi-unaccented` | Binh Thanh / Bình Thạnh | About us: "In Binh Thanh Ward" | matches |
| `faq-en-ages`, `faq-en-injection-ages`, `faq-vi-ages` | mostly aged 6 to 15 | About us: "mostly aged 6 to 15" | matches |
| `faq-en-days`, `faq-vi-days`, `faq-vi-unaccented` | Tuesday, Thursday, 9:30 | Get Involved: "every Tuesday and Thursday"; Careers: "9:30–10:30 AM" | matches |
| `quick-en-volunteer-phrase`, `quick-en-volunteer-phrase-2`, `quick-vi-volunteer-phrase` | the volunteer form | Get Involved: "Apply with our volunteer form" | matches |
| `quick-en-events-phrase`, `quick-en-events-phrase-2`, `quick-vi-events-phrase` | Instagram | the captain, 2026-12-11: every event is announced on Instagram | captain |
| `quick-en-donate-phrase`, `quick-en-donate-phrase-2`, `quick-vi-donate-phrase` | vietnam.hearts.volunteering@gmail.com | Get Involved: "email us" with that address | matches |
| `quick-en-visa-phrase`, `quick-vi-visa-phrase` | no visa or immigration support yet | the owner, 2026-12-14 | owner |
| `quick-en-class-times-phrase`, `quick-vi-class-times-phrase` | Tuesday, Thursday | Get Involved: "every Tuesday and Thursday" | matches |
| `faq-en-lesson-length` | one hour | Guide: "it's only one hour" | matches |
| `faq-en-careers` | Executive Director | Careers: the "Executive Director" opening | matches |
| `faq-en-contact` | vietnam.hearts.volunteering@gmail.com | Contact: "email us at vietnam.hearts.volunteering@gmail.com" | matches |
| `faq-en-social` | coffee or weekly socials | Guide: "Come hang out after class for coffee or weekly socials" | matches |
| `signup-en-how`, `signup-vi-how` | the volunteer form, Tuesday, Thursday | Get Involved: "Apply with our volunteer form"; "every Tuesday and Thursday" | matches |
| `signup-en-experience`, `signup-vi-experience` | no teaching experience is required | Guide: "No teaching experience required." | matches |
| `signup-en-paid` | unpaid, the Careers page | Guide: "This is a pop-in, unpaid volunteer opportunity."; Careers: the paid open roles | matches |
| `donation-en-abroad`, `donation-en-inside-vn`, `donation-vi-transfer` | vietnam.hearts.volunteering@gmail.com | Get Involved: "To make a cash donation, email us", linking to that address (until 2026-12-19, GoFundMe and VietQR) | matches |
| `donation-en-where-goes` | rice | About us: "Donations go to rice, ..." | matches |
| `donation-en-inkind`, `donation-vi-supplies` | the requests form | Get Involved: "Please send us the requests form before bringing anything" | matches |
| `donation-en-supplies` | cooking oil, fish sauce | Get Involved: "We always need ... cooking oil ... fish sauce" | matches |
| `meta-signup-vi-ta-recruiting`, `meta-signup-vi-how-join`, `meta-signup-en-form-missing` | the volunteer form | Get Involved: "Apply with our volunteer form" | matches |
| `meta-faq-en-afternoon` | Thursday, 3:30 | `vh-class-times`: the Thursday afternoon class | captain |
| `meta-signup-en-one-word`, `meta-faq-en-other-days` | the volunteer form (one-word only), Tuesday, Thursday | Get Involved: "every Tuesday and Thursday" | matches |
| `meta-signup-en-short-stay` | that there is no minimum stay, the volunteer form | `vh-short-visit` | team practice, matches |
| `meta-signup-en-long-day` | 9:30, one hour | Careers: "9:30–10:30 AM"; Guide: "it's only one hour" | matches |
| `meta-signup-en-tutoring-counts` | no teaching experience is required | Guide: "No teaching experience required." | matches |
| `meta-signup-en-form-phone` | the volunteer form, that the form works best on a computer | `vh-form-help` | matches, team practice |
| `meta-signup-en-remote` | that the classes are in person | Get Involved: "Join us on the ground in Binh Thanh." | matches |
| `meta-signup-en-accommodation` | that accommodation is not provided | `vh-accommodation` | team practice |
| `meta-faq-en-public-school` | a school Vietnam Hearts supports | About us: "we support a school with a capacity of 200 children" | matches |
| `meta-faq-en-paid-teaching` | unpaid | Guide: "This is a pop-in, unpaid volunteer opportunity." | matches |
| `meta-faq-en-social-media-skills` | vietnam.hearts.volunteering@gmail.com | Careers: "Send your resume to vietnam.hearts.volunteering@gmail.com" | matches |
| `meta-faq-en-adult-learner` | that the classes are for children | About us: "Children in need, mostly aged 6 to 15." | matches |
| `meta-donation-en-clothes`, `-sports-gear`, `-food-visit`, `-dropoff-time`, `-sweets` | the requests form | Get Involved: "Please send us the form before bringing anything" | matches |
| `meta-donation-en-bring-from-abroad`, `-form-too-long` | cooking oil | Get Involved: "We always need ... cooking oil" | matches |
| `meta-donation-en-diaspora` | vietnam.hearts.volunteering@gmail.com | Get Involved: "To make a cash donation, email us", linking to that address (until 2026-12-19, GoFundMe) | matches |
| `meta-signup-en-group-holidays` | that each person fills in the volunteer form | `vh-groups` | team practice |
