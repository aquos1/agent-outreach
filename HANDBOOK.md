# Product Space outreach handbook

Short guide for the local app at http://localhost:8501. It finds people in Apollo, writes a first line, and enrolls the ones you approve into an Apollo email sequence. The app itself never sends mail. Apollo sends from the Product Space Gmail.

To ask an AI: attach this file, or paste it into the chat, and ask one question. Example: "Using HANDBOOK.md, does Enrich save the person?" You can also search this file for a button name.

## What each page is for

System Health shows whether Apollo is connected and how many credits are left. Contact Discovery finds people. Review Queue is where email actually gets approved.

The campaign this team uses is Client Sourcing. Approving a discovery batch always files those people under Client Sourcing and opens Review Queue there.

## Run one batch

1. Open Contact Discovery.
2. Choose an outreach path. Fill in Companies, Target role, or both. Location, Seniority, and School are optional.
3. Press Find Contacts. This is free and does not email anyone. You get at most 20 people. Anyone already in the shared list is left out.
4. Press Enrich & Continue. This spends Apollo credits and writes the email draft. It does not save anyone and does not send email.
5. Read the drafts. Press Approve and open review. That saves the batch to the shared list and opens Review Queue. Still no email.
6. On Review Queue, uncheck anyone you do not want. Press Approve Selected or Approve All, then Confirm Enrollment. That is the send. Keep in Queue sends nothing.
7. After Apollo accepts them, a popup asks for your name. Type it, press the copy icon, and paste into the outreach sheet. The popup stays until you click outside it.

## Buttons

| Button | What it does | Sends email? |
| --- | --- | --- |
| Find Contacts | Searches Apollo. Keeps the best 20. | No |
| Enrich & Continue | Gets emails and writes drafts. Costs credits. | No |
| Approve and open review | Saves the batch and opens Review Queue. | No |
| Deselect all | Unchecks everyone on the current list. | No |
| Approve Selected | Asks you to confirm the checked people. | Only after Confirm Enrollment |
| Approve All | Asks you to confirm everyone waiting, checked or not. | Only after Confirm Enrollment |
| Confirm Enrollment | Enrolls those people in the Apollo sequence. | Yes |
| Keep in Queue | Closes the confirm box. | No |
| Clear queue | Hides everyone still waiting on this path. | No |
| Save Template | Saves the subject and body used for previews and future drafts. | No |

Deselect all, Approve Selected, and Approve All sit together at the top of the review list. Clear queue stays at the bottom.

## Who stays and who comes back

- People below the top 20 are not saved. A later search can find them.
- People you enrich but do not approve are not saved. Searching them again is free. Enriching them again spends credits again.
- Saved people are not returned by a later search. That includes people you approved and then left unchecked.
- Checked people leave the queue after Apollo enrolls them.
- Unchecked people stay in the queue. A new search adds to the list. It does not replace it.
- Clear queue hides the people still waiting. They stay saved, so search will not find them again. This does not delete them from Apollo and does not unsend anything.

## Search fields

Companies are separated by commas, such as Amazon, Microsoft. If you type companies, Industry keywords are ignored. Use industry keywords only when you are not naming companies.

Target role should be the job phrase you want, such as Head of Product. A title has to contain that phrase. One shared word is not enough, and that person is dropped.

Location is where the person is based, such as Seattle. Seniority can be Director, VP, Head, C-suite, Manager, or Founder. Leave it blank for any level. Several seniorities mean any of those levels.

School is optional. University of Washington, UW, and udub all mean the Seattle university. Leave School blank to include every school. A filled school drops people who have no school on Apollo. There is no "UW plus unknown school" search. Run a second search with School blank for that. Apollo cannot filter by whether you are connected on LinkedIn.

## Credits, sending, and the sheet

Find Contacts costs nothing. Enrich & Continue costs 1 Apollo credit for each person who gets a verified email, up to 20. No email means no credit for that person.

Approve Selected and Approve All do not send by themselves. Confirm Enrollment does. Apollo then sends on its own schedule. It does not fire every email in the same second. The mailbox also has its own daily cap, separate from the 20-person search cap. Check that cap in Apollo, not in this app.

Replies arrive in the Product Space Gmail connected to Apollo. Read them there.

The copy popup has no header row. Columns, in order: Name, Title, Company, Email, LinkedIn URL, Reached out by. Your name fills the last column on every row. The rows and the copy icon stay hidden until the name is filled in. LinkedIn is blank when Apollo has no URL.

## Quick answers

Does Find or Enrich email anyone? No.

Does Approve and open review email anyone? No. It only saves them and opens the queue.

Which button sends? Confirm Enrollment.

What if I close the browser before Approve and open review? Those people are not saved. You can find them again, and enriching them again costs credits again.

What if someone is still in the queue tomorrow? They were left unchecked, or Apollo skipped them. They stay until you enroll them or press Clear queue.

Can I get the same person twice? Not after they are saved. You can, if you only found or enriched them and never pressed Approve and open review.
