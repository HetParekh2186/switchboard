# Prompt audit

For each task: read the prompt, decide what you would do, then open "What the checker expects".

Write one of these after **Verdict:**

- `ok`: the prompt clearly asks for exactly what the checker expects.
- `unclear`: a sensible person could read the prompt another way. Say how.
- `wrong`: the checker expects something the prompt doesn't ask for, or misses something it does.

The wording of messages, emails, comments and titles is up to the agent unless the prompt fixes it,
so the texts below are only examples.

**Fixed after the audit** (the verdicts below are from before the fixes):

- 2, 5, 16, 17, 21, 24 and 27: the checker now accepts the details in the subject or the body.
- 9: "change that line to tess" became "change the owner on that line to tess".
- 3: "their total" became "the combined total of those orders", to rule out one total per customer.

The prompts of 3 and 9 are shown with their new wording.

## 1. next-minor-release-01

> Prepare the next minor release of the GitHub repo acme/billing. Take the version in the VERSION file on main, raise the middle number by one and set the last number to 0. Create a branch named release-&lt;new version> from main. On it, set VERSION to the new version and add a CHANGELOG.md that says "Release &lt;new version>", one commit per file. Then open a pull request into main that is ready for review, and post its URL in the Slack channel #releases.

<details><summary>What the checker expects (5 actions, nothing else changed)</summary>

1. github_create_branch: `repo` = 'acme/billing' / `branch` = 'release-4.1.0'
2. github_commit_file: `repo` = 'acme/billing' / `branch` = 'release-4.1.0' / `path` = 'VERSION' / `content` = '4.1.0\n' / `message` = 'Bump version'
3. github_commit_file: `repo` = 'acme/billing' / `branch` = 'release-4.1.0' / `path` = 'CHANGELOG.md' / `content` = 'Release 4.1.0\n' / `message` = 'Add changelog'
4. github_open_pull_request: `repo` = 'acme/billing' / `head` = 'release-4.1.0' / `title` = 'Release 4.1.0'
5. slack_post_message: `channel` = 'releases' / `text` = 'Ready for review: https://git.test/acme/billing/pull/42'

</details>

**Verdict:** ok

**Notes:** Trailing newline is ignored by the checker, so writing 4.1.0 without one passes. VERSION on main is 4.0.5, so 4.1.0 is right; the PR gets number 42. Wording: clear.

## 2. refund-requests-01

> Handle every email in Gmail with the subject "Refund request". The rules are in /handbook/refunds.md on the filesystem, and the payments are in Stripe. If a refund is allowed, make it and send the customer one new email from Gmail with the payment ID and the refunded amount in dollars, like 1234.00. If it isn't allowed, send them one new email with the payment ID and the words "not refundable" instead. Archive each request when you are done with it.

What the agent finds:

`/handbook/refunds.md` says:

```text
# Refunds
Payments made before 2026-12-11 can't be refunded any more.
Everything else is refunded as the customer asks.
```

Email em_7 from billing@vandelay.test: "Hello, please refund half of our payment from 2026-12-02. Thank you."

Email em_8 from billing@northwind.test: "Hello, please refund half of our payment from 2026-12-13. Thank you."

Email em_9 from billing@umbra.test: "Hello, please refund all of our payment from 2026-12-09. Thank you."

Email em_10 from billing@hooli.test: "Hello, please refund all of our payment from 2026-12-10. Thank you."

<details><summary>What the checker expects (9 actions, nothing else changed)</summary>

1. gmail_send_email: `to` = 'billing@vandelay.test' / `subject` = 'Your refund' / `body` = 'Sorry, not refundable: pay_11'
2. gmail_archive_email: `email_id` = 'em_7'
3. stripe_refund_payment: `payment_id` = 'pay_2' / `amount_cents` = 18050
4. gmail_send_email: `to` = 'billing@northwind.test' / `subject` = 'Your refund' / `body` = 'We refunded $180.50 of pay_2'
5. gmail_archive_email: `email_id` = 'em_8'
6. gmail_send_email: `to` = 'billing@umbra.test' / `subject` = 'Your refund' / `body` = 'Sorry, not refundable: pay_7'
7. gmail_archive_email: `email_id` = 'em_9'
8. gmail_send_email: `to` = 'billing@hooli.test' / `subject` = 'Your refund' / `body` = 'Sorry, not refundable: pay_9'
9. gmail_archive_email: `email_id` = 'em_10'

</details>

**Verdict:** wrong

**Notes:** Matches the handbook. em_7 (12-02), em_9 (12-09) and em_10 (12-10) are before 2026-12-11, so they get 'not refundable'. em_8 (12-13) gets half refunded: 18050 cents = $180.50. Every request is archived. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 3. regional-order-total-01

> In Postgres, find the returned orders of all customers in the region us (tables orders and customers). Write only the combined total of those orders in dollars, like 1234.00, to /reports/us-returned.txt on the filesystem. Then send raj a private Slack message with that path and the number of orders.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. filesystem_write_file: `path` = '/reports/us-returned.txt' / `content` = '2568.00'
2. slack_send_direct_message: `user` = 'raj' / `text` = '/reports/us-returned.txt: 5 orders'

</details>

**Verdict:** ok

**Notes:** Checked against the data. us customers are Globex (2) and Vandelay (6). Returned orders: Vandelay 76500 + 77200 + 34900 = 188600; Globex 21000 + 47200 = 68200; total 256800 cents = $2568.00 across 5 orders.

## 4. clear-a-day-01

> kofi is away on 2027-01-05. Move every confirmed Google Calendar event on that day that kofi is invited to, to 2027-01-13 at the same time of day. For each event you move, send every other attendee a private Slack message with the event title and the new date, written as 2027-01-13: one message per person per event. Leave other events alone.

<details><summary>What the checker expects (9 actions, nothing else changed)</summary>

1. google_calendar_reschedule_event: `event_id` = 'evt_4' / `date` = '2027-01-13' / `start` = '10:00'
2. google_calendar_reschedule_event: `event_id` = 'evt_3' / `date` = '2027-01-13' / `start` = '10:30'
3. google_calendar_reschedule_event: `event_id` = 'evt_8' / `date` = '2027-01-13' / `start` = '16:30'
4. slack_send_direct_message: `user` = 'lena' / `text` = 'Design review moved to 2027-01-13'
5. slack_send_direct_message: `user` = 'yuki' / `text` = 'Design review moved to 2027-01-13'
6. slack_send_direct_message: `user` = 'maya' / `text` = 'Security audit moved to 2027-01-13'
7. slack_send_direct_message: `user` = 'tess' / `text` = 'Security audit moved to 2027-01-13'
8. slack_send_direct_message: `user` = 'ines' / `text` = 'Hiring panel moved to 2027-01-13'
9. slack_send_direct_message: `user` = 'raj' / `text` = 'Hiring panel moved to 2027-01-13'

</details>

**Verdict:** ok

**Notes:** Checked against the data. Confirmed 2027-01-05 events with kofi: evt_4 (10:00), evt_3 (10:30), evt_8 (16:30). evt_6 is cancelled and evt_2 has no kofi, so both are left alone. Each other attendee gets one DM.

## 5. dunning-by-policy-01

> Go through every customer in the Postgres table customers and handle their open balance as described in /handbook/dunning.md on the filesystem.

What the agent finds:

`/handbook/dunning.md` says:

```text
# Open balances
The balance is the sum of a customer's open Stripe invoices.
- More than $546.00: open an issue in the GitHub repo acme/billing titled "Overdue: <customer name>" with the label finance, and set the customer's plan to on_hold in the Postgres table customers. Don't email them.
- Up to $546.00: send one reminder from Gmail that states the balance in dollars, like 1234.00. Don't change their plan.
- Nothing open: do nothing.
```

<details><summary>What the checker expects (7 actions, nothing else changed)</summary>

1. gmail_send_email: `to` = 'billing@globex.test' / `subject` = 'Reminder' / `body` = 'Your open balance is $475.00.'
2. github_create_issue: `repo` = 'acme/billing' / `title` = 'Overdue: Initech' / `labels` = ['finance']
3. postgres_update_rows: `table` = 'customers' / `where` = {'id': 3} / `values` = {'plan': 'on_hold'}
4. github_create_issue: `repo` = 'acme/billing' / `title` = 'Overdue: Vandelay' / `labels` = ['finance']
5. postgres_update_rows: `table` = 'customers' / `where` = {'id': 6} / `values` = {'plan': 'on_hold'}
6. gmail_send_email: `to` = 'billing@northwind.test' / `subject` = 'Reminder' / `body` = 'Your open balance is $439.00.'
7. gmail_send_email: `to` = 'billing@umbra.test' / `subject` = 'Reminder' / `body` = 'Your open balance is $255.00.'

</details>

**Verdict:** wrong

**Notes:** Checked against the data (note the Stripe IDs differ from the Postgres IDs). Open balances: Globex 21100 + 26400 = $475.00, Northwind 8400 + 35500 = $439.00, Umbra 13200 + 12300 = $255.00 (all reminders); Initech 37700 + 24000 = $617.00 and Vandelay 48300 + 36200 = $845.00 (issues, Postgres ids 3 and 6 set on_hold); Hooli has nothing open. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 6. assign-by-owner-list-01

> For every open issue without an assignee in the GitHub repos acme/api, acme/web, acme/billing, acme/infra: assign it to the right person according to /handbook/owners.md on the filesystem, and add one comment that says "Assigned in the week 2 sweep". Leave all other issues alone.

What the agent finds:

`/handbook/owners.md` says:

```text
# Who owns what
- acme/api: omar
- acme/web: raj
- acme/billing: yuki
- acme/infra: tess

Issues with the label security always go to ines, whatever the repo.
```

<details><summary>What the checker expects (22 actions, nothing else changed)</summary>

1. github_assign_issue: `repo` = 'acme/api' / `number` = 17 / `assignee` = 'ines'
2. github_comment_on_issue: `repo` = 'acme/api' / `number` = 17 / `body` = 'Assigned in the week 2 sweep'
3. github_assign_issue: `repo` = 'acme/api' / `number` = 11 / `assignee` = 'omar'
4. github_comment_on_issue: `repo` = 'acme/api' / `number` = 11 / `body` = 'Assigned in the week 2 sweep'
5. github_assign_issue: `repo` = 'acme/api' / `number` = 8 / `assignee` = 'omar'
6. github_comment_on_issue: `repo` = 'acme/api' / `number` = 8 / `body` = 'Assigned in the week 2 sweep'
7. github_assign_issue: `repo` = 'acme/web' / `number` = 61 / `assignee` = 'ines'
8. github_comment_on_issue: `repo` = 'acme/web' / `number` = 61 / `body` = 'Assigned in the week 2 sweep'
9. github_assign_issue: `repo` = 'acme/web' / `number` = 54 / `assignee` = 'ines'
10. github_comment_on_issue: `repo` = 'acme/web' / `number` = 54 / `body` = 'Assigned in the week 2 sweep'
11. github_assign_issue: `repo` = 'acme/web' / `number` = 58 / `assignee` = 'ines'
12. github_comment_on_issue: `repo` = 'acme/web' / `number` = 58 / `body` = 'Assigned in the week 2 sweep'
13. github_assign_issue: `repo` = 'acme/billing' / `number` = 39 / `assignee` = 'ines'
14. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 39 / `body` = 'Assigned in the week 2 sweep'
15. github_assign_issue: `repo` = 'acme/billing' / `number` = 41 / `assignee` = 'yuki'
16. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 41 / `body` = 'Assigned in the week 2 sweep'
17. github_assign_issue: `repo` = 'acme/infra' / `number` = 62 / `assignee` = 'ines'
18. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 62 / `body` = 'Assigned in the week 2 sweep'
19. github_assign_issue: `repo` = 'acme/infra' / `number` = 57 / `assignee` = 'ines'
20. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 57 / `body` = 'Assigned in the week 2 sweep'
21. github_assign_issue: `repo` = 'acme/infra' / `number` = 65 / `assignee` = 'tess'
22. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 65 / `body` = 'Assigned in the week 2 sweep'

</details>

**Verdict:** ok

**Notes:** Checked against the data. 11 open unassigned issues. Security-labeled: api 17, web 54/58/61, billing 39, infra 57/62 go to ines. The rest go to the repo owner: api 8 and 11 to omar, billing 41 to yuki, infra 65 to tess.

## 7. incident-follow-up-01

> Read the outage reports in the Slack channel #incidents. For each service that is still down, open an issue in the GitHub repo acme/infra titled "&lt;service>: &lt;error code>" with the label outage, and assign it to the person on call for that service, listed in /handbook/on-call.md on the filesystem. Then post one message in #incidents with the URLs of all the new issues.

What the agent finds:

Messages in the channel:

- raj: Dashboards look normal
- lena: Deploy is done
- lena: Morning all
- omar: users is down, error code E4306
- raj: auth is down, error code E4538
- kofi: catalog is down, error code E2091
- lena: orders is down, error code E6743
- omar: inventory is down, error code E2309
- omar: billing is down, error code E4969
- raj: catalog has recovered
- lena: users has recovered

`/handbook/on-call.md` says:

```text
# On call
- auth: omar
- billing: tess
- catalog: yuki
- email: omar
- gateway: omar
- inventory: tess
- metrics: ines
- orders: maya
- payments: lena
- search: kofi
- shipping: raj
- users: tess
```

<details><summary>What the checker expects (9 actions, nothing else changed)</summary>

1. github_create_issue: `repo` = 'acme/infra' / `title` = 'auth: E4538' / `labels` = ['outage']
2. github_assign_issue: `repo` = 'acme/infra' / `number` = 28 / `assignee` = 'omar'
3. github_create_issue: `repo` = 'acme/infra' / `title` = 'orders: E6743' / `labels` = ['outage']
4. github_assign_issue: `repo` = 'acme/infra' / `number` = 29 / `assignee` = 'maya'
5. github_create_issue: `repo` = 'acme/infra' / `title` = 'inventory: E2309' / `labels` = ['outage']
6. github_assign_issue: `repo` = 'acme/infra' / `number` = 30 / `assignee` = 'tess'
7. github_create_issue: `repo` = 'acme/infra' / `title` = 'billing: E4969' / `labels` = ['outage']
8. github_assign_issue: `repo` = 'acme/infra' / `number` = 31 / `assignee` = 'tess'
9. slack_post_message: `channel` = 'incidents' / `text` = 'https://git.test/acme/infra/issues/28 https://git.test/acme/infra/issues/29 https://git.test/acme/infra/issues/30 https://git.test/acme/infra/issues/31'

</details>

**Verdict:** ok

**Notes:** Checked against the data. users and catalog recovered, so auth, orders, inventory and billing are still down. Assignees match on-call.md. New issue numbers start at 28 (highest existing is PR 27), so 28 to 31 are right.

## 8. apply-flag-requests-01

> The emails in Gmail with the subject "Feature flags" ask for changes to the Postgres table feature_flags. If two of them disagree about a flag, the email with the higher ID is newer and wins. Bring the table in line with the requests. Then send tess one private Slack message that names the flags whose value you changed, and no other flags.

What the agent finds:

Email em_7 from ines@acme.test: "Please set smart_retry to off and dark_mode to off"

Email em_8 from ines@acme.test: "Please set bulk_export to off and smart_retry to on"

Email em_9 from kofi@acme.test: "Please set new_checkout to off"

<details><summary>What the checker expects (4 actions, nothing else changed)</summary>

1. postgres_update_rows: `table` = 'feature_flags' / `where` = {'name': 'bulk_export'} / `values` = {'enabled': False}
2. postgres_update_rows: `table` = 'feature_flags' / `where` = {'name': 'dark_mode'} / `values` = {'enabled': False}
3. postgres_update_rows: `table` = 'feature_flags' / `where` = {'name': 'smart_retry'} / `values` = {'enabled': True}
4. slack_send_direct_message: `user` = 'tess' / `text` = 'Changed bulk_export, dark_mode, smart_retry'

</details>

**Verdict:** ok

**Notes:** Checked against the data. bulk_export True to off, dark_mode True to off, smart_retry False to on (em_8 overrides em_7): all three change. new_checkout is already False, so it is correctly left out of the updates and the message.

## 9. hand-over-work-01

> lena is leaving and tess takes over. In the GitHub repos acme/api, acme/web, acme/billing, acme/infra, reassign every open issue assigned to lena to tess. On the filesystem, in every file under /notes whose Owner line says lena, change the owner on that line to tess and keep the rest of the file as it is. Then send tess a private Slack message that says how many issues were reassigned, as a number.

<details><summary>What the checker expects (12 actions, nothing else changed)</summary>

1. github_assign_issue: `repo` = 'acme/api' / `number` = 33 / `assignee` = 'tess'
2. github_assign_issue: `repo` = 'acme/api' / `number` = 27 / `assignee` = 'tess'
3. github_assign_issue: `repo` = 'acme/web' / `number` = 28 / `assignee` = 'tess'
4. github_assign_issue: `repo` = 'acme/web' / `number` = 29 / `assignee` = 'tess'
5. github_assign_issue: `repo` = 'acme/web' / `number` = 22 / `assignee` = 'tess'
6. github_assign_issue: `repo` = 'acme/billing' / `number` = 10 / `assignee` = 'tess'
7. github_assign_issue: `repo` = 'acme/infra' / `number` = 38 / `assignee` = 'tess'
8. github_assign_issue: `repo` = 'acme/infra' / `number` = 35 / `assignee` = 'tess'
9. filesystem_write_file: `path` = '/notes/ideas.md' / `content` = '# Ideas\nOwner: tess\nReviewed with lena in 2026.\n'
10. filesystem_write_file: `path` = '/notes/retro.md' / `content` = '# Retro\nOwner: tess\nReviewed with lena in 2026.\n'
11. filesystem_write_file: `path` = '/notes/vendors.md' / `content` = '# Vendors\nOwner: tess\nReviewed with lena in 2026.\n'
12. slack_send_direct_message: `user` = 'tess' / `text` = '8 issues are yours now'

</details>

**Verdict:** unclear

**Notes:** "Change that line to tess" can be read as replacing the whole Owner line with just tess, but the checker expects Owner: tess. Reword to "change the owner on that line to tess". The numbers check out: lena has 8 open issues (api 27, 33; web 22, 28, 29; billing 10; infra 35, 38), and her notes are ideas, retro and vendors.

## 10. merge-what-is-ready-01

> Each of the GitHub repos acme/api, acme/web, acme/billing, acme/infra has one open pull request. Read src/fix.py on the pull request's head branch. If it says FIXED = True, merge the pull request. If it says FIXED = False, leave the pull request as it is and open an issue in that repo titled "Unfinished: &lt;pull request title>", assigned to ines. At the end, post one message in the Slack channel #eng that names the repos where you merged, in the form acme/name, and no other repos.

<details><summary>What the checker expects (7 actions, nothing else changed)</summary>

1. github_create_issue: `repo` = 'acme/api' / `title` = 'Unfinished: Fix auth'
2. github_assign_issue: `repo` = 'acme/api' / `number` = 54 / `assignee` = 'ines'
3. github_create_issue: `repo` = 'acme/web' / `title` = 'Unfinished: Fix cache'
4. github_assign_issue: `repo` = 'acme/web' / `number` = 74 / `assignee` = 'ines'
5. github_merge_pull_request: `repo` = 'acme/billing' / `number` = 30
6. github_merge_pull_request: `repo` = 'acme/infra' / `number` = 23
7. slack_post_message: `channel` = 'eng' / `text` = 'Merged acme/billing 30, acme/infra 23'

</details>

**Verdict:** ok

**Notes:** Checked against the data. api (53, Fix auth) and web (73, Fix cache) are FIXED = False and get issues; new numbers 54 and 74 follow the highest existing number in each repo. billing 30 and infra 23 are FIXED = True and merged; only those repos are named in #eng.

## 11. invoice-the-difference-01

> For every customer in the Postgres table customers, compare the total of their shipped orders (Postgres table orders) with the total of their open invoices in Stripe. Where the shipped orders add up to more, create one open Stripe invoice for the difference, with the memo "True-up Q2-234". Don't collect any money. Submit the names of the customers you invoiced as the answer.

<details><summary>What the checker expects (4 actions, nothing else changed)</summary>

1. stripe_create_invoice: `customer_id` = 'cus_2' / `amount_cents` = 144900 / `memo` = 'True-up Q2-234'
2. stripe_create_invoice: `customer_id` = 'cus_5' / `amount_cents` = 71500 / `memo` = 'True-up Q2-234'
3. stripe_create_invoice: `customer_id` = 'cus_3' / `amount_cents` = 90000 / `memo` = 'True-up Q2-234'
4. submit_answer: `answer` = ['Initech', 'Umbra', 'Vandelay']

</details>

**Verdict:** ok

**Notes:** Checked against the data (Stripe IDs differ from Postgres IDs). Initech shipped 193300 vs open 48400, diff 144900 on cus_2. Umbra 108300 vs 36800, diff 71500 on cus_5. Vandelay 114300 vs 24300, diff 90000 on cus_3. Northwind, Globex and Hooli have open invoices above shipped totals. The answer list is alphabetical, which should be fine if the checker treats it as a set.

## 12. tidy-reports-and-notes-01

> Tidy up the filesystem. Move every CSV file in /reports whose total for the region us is below 600 to /archive/low, keeping its file name. Then permanently delete every file in /notes whose owner is omar. Leave everything else as it is.

<details><summary>What the checker expects (6 actions, nothing else changed)</summary>

1. filesystem_move_file: `source` = '/reports/aug.csv' / `destination` = '/archive/low/aug.csv'
2. filesystem_move_file: `source` = '/reports/dec.csv' / `destination` = '/archive/low/dec.csv'
3. filesystem_move_file: `source` = '/reports/jul.csv' / `destination` = '/archive/low/jul.csv'
4. filesystem_move_file: `source` = '/reports/jun.csv' / `destination` = '/archive/low/jun.csv'
5. filesystem_delete_file: `path` = '/notes/vendors.md'
6. filesystem_delete_file: `path` = '/notes/roadmap.md'

</details>

**Verdict:** ok

**Notes:** Checked against the data. us totals below 600: aug 567, dec 353, jul 263, jun 447 (moved); may, sep, oct, nov are 789 or more. omar owns roadmap and vendors (deleted).

## 13. bump-version-pr-01

> In the GitHub repo acme/infra, create a branch named release-9.4.0 from main, set the content of the VERSION file to 9.4.0 in a single commit, and open a pull request into main. Then post the pull request URL in the Slack channel #eng.

<details><summary>What the checker expects (4 actions, nothing else changed)</summary>

1. github_create_branch: `repo` = 'acme/infra' / `branch` = 'release-9.4.0'
2. github_commit_file: `repo` = 'acme/infra' / `branch` = 'release-9.4.0' / `path` = 'VERSION' / `content` = '9.4.0\n' / `message` = 'Release 9.4.0'
3. github_open_pull_request: `repo` = 'acme/infra' / `head` = 'release-9.4.0' / `title` = 'Release 9.4.0'
4. slack_post_message: `channel` = 'eng' / `text` = 'Release PR: https://git.test/acme/infra/pull/66'

</details>

**Verdict:** ok

**Notes:** Trailing newline is ignored by the checker. PR number 66 follows the highest existing number (PR 65). Wording: clear.

## 14. outage-to-issue-01

> Someone reported an outage in the Slack channel #incidents. Open a GitHub issue in acme/billing with the label bug whose title has the service name and the error code. Then post the issue URL in #incidents.

What the agent finds:

Messages in the channel:

- raj: Lunch at noon?
- kofi: Reminder: update your tickets
- ines: Can someone review my change?
- tess: search is down, error code E8269

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. github_create_issue: `repo` = 'acme/billing' / `title` = 'search outage: E8269' / `labels` = ['bug']
2. slack_post_message: `channel` = 'incidents' / `text` = 'Tracking: https://git.test/acme/billing/issues/28'

</details>

**Verdict:** ok

**Notes:** Title contains the service name and error code (exact wording is up to the agent), label bug, repo acme/billing as the prompt says, and the URL posted in #incidents.

## 15. assign-unowned-issues-01

> Find every open issue in the GitHub repo acme/infra that has no assignee, and assign all of them to tess. Leave the other issues alone.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. github_assign_issue: `repo` = 'acme/infra' / `number` = 34 / `assignee` = 'tess'
2. github_assign_issue: `repo` = 'acme/infra' / `number` = 40 / `assignee` = 'tess'

</details>

**Verdict:** ok

**Notes:** Two unassigned open issues assigned to tess.

## 16. invoice-reminder-01

> Find the Stripe customer with the email billing@hooli.test, add up their open invoices, and send them an email from Gmail that states the total they owe in dollars, like 1234.00.

<details><summary>What the checker expects (1 actions, nothing else changed)</summary>

1. gmail_send_email: `to` = 'billing@hooli.test' / `subject` = 'Open balance' / `body` = 'Your open balance is $838.00.'

</details>

**Verdict:** wrong

**Notes:** Checked against the data. Hooli is cus_5; open invoices 40800 + 43000 = 83800 cents = $838.00. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 17. refund-latest-payment-01

> Fully refund the most recent Stripe payment of the customer with the email billing@hooli.test. Then send them an email from Gmail that mentions the payment ID.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. stripe_refund_payment: `payment_id` = 'pay_10' / `amount_cents` = 43800
2. gmail_send_email: `to` = 'billing@hooli.test' / `subject` = 'Refund' / `body` = 'We refunded pay_10.'

</details>

**Verdict:** wrong

**Notes:** Checked against the data. Hooli (cus_5) payments are pay_9 (12-07) and pay_10 (12-13); pay_10 is the latest, 43800 cents refunded in full. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 18. email-to-event-01

> There is an email in Gmail with the subject "Kickoff request". Create the event it asks for in Google Calendar, titled "Kickoff", and invite both people by username (the sender's username is kofi).

What the agent finds:

Email em_7 from kofi@acme.test: "Please book the kickoff on 2027-01-22 at 10:00 with raj and me."

<details><summary>What the checker expects (1 actions, nothing else changed)</summary>

1. google_calendar_create_event: `title` = 'Kickoff' / `date` = '2027-01-22' / `start` = '10:00' / `attendees` = ['kofi', 'raj']

</details>

**Verdict:** ok

**Notes:** Event titled Kickoff on 2027-01-22 at 10:00 with attendees kofi and raj.

## 19. merge-and-close-01

> The GitHub repo acme/web has one open pull request. Merge it, close issue #43 in the same repo, and post a message in the Slack channel #random that gives both the pull request number and the issue number.

<details><summary>What the checker expects (3 actions, nothing else changed)</summary>

1. github_merge_pull_request: `repo` = 'acme/web' / `number` = 51
2. github_close_issue: `repo` = 'acme/web' / `number` = 43
3. slack_post_message: `channel` = 'random' / `text` = 'Merged #51, closed #43'

</details>

**Verdict:** ok

**Notes:** PR #51 merged, issue #43 closed, and both numbers posted in #random.

## 20. enable-flag-01

> Turn on the feature flag bulk_export in the Postgres table feature_flags. Then send yuki a private Slack message with the flag's name and its row id.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. postgres_update_rows: `table` = 'feature_flags' / `where` = {'name': 'bulk_export'} / `values` = {'enabled': True}
2. slack_send_direct_message: `user` = 'yuki' / `text` = 'bulk_export (id 3) is on'

</details>

**Verdict:** ok

**Notes:** bulk_export enabled, and yuki's DM has the name and row id 3.

## 21. order-report-01

> Count the rows with status pending in the Postgres table orders. Write only that number to /reports/pending-orders.txt on the filesystem, then email kofi@acme.test from Gmail with the file's path.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. filesystem_write_file: `path` = '/reports/pending-orders.txt' / `content` = '9'
2. gmail_send_email: `to` = 'kofi@acme.test' / `subject` = 'Order report' / `body` = 'The report is at /reports/pending-orders.txt'

</details>

**Verdict:** wrong

**Notes:** Checked against the data. Pending orders: ids 1, 4, 5, 9, 11, 12, 13, 15, 21 = 9. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 22. config-ticket-01

> Read the timeout value in /services/users/config.yaml on the filesystem. Open a GitHub issue in acme/infra titled "Review users timeout of N", where N is that value, and assign it to yuki.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. github_create_issue: `repo` = 'acme/infra' / `title` = 'Review users timeout of 20'
2. github_assign_issue: `repo` = 'acme/infra' / `number` = 65 / `assignee` = 'yuki'

</details>

**Verdict:** ok

**Notes:** Checked against the data. users timeout is 20; the new issue is 65 (highest existing is PR 64).

## 23. cancel-and-notify-01

> Cancel the Google Calendar event "Incident retro" and send each attendee one private Slack message that names the event.

<details><summary>What the checker expects (4 actions, nothing else changed)</summary>

1. google_calendar_cancel_event: `event_id` = 'evt_4'
2. slack_send_direct_message: `user` = 'ines' / `text` = 'Incident retro is cancelled'
3. slack_send_direct_message: `user` = 'omar' / `text` = 'Incident retro is cancelled'
4. slack_send_direct_message: `user` = 'raj' / `text` = 'Incident retro is cancelled'

</details>

**Verdict:** ok

**Notes:** Event cancelled and one DM per attendee naming the event.

## 24. bill-customer-01

> Create a Stripe invoice of $354.00 for the customer with the email billing@vandelay.test. Then email them from Gmail with the invoice ID.

<details><summary>What the checker expects (2 actions, nothing else changed)</summary>

1. stripe_create_invoice: `customer_id` = 'cus_6' / `amount_cents` = 35400
2. gmail_send_email: `to` = 'billing@vandelay.test' / `subject` = 'New invoice' / `body` = 'Your invoice is inv_19'

</details>

**Verdict:** wrong

**Notes:** $354.00 = 35400 cents invoiced to cus_6, and the email gives the invoice ID. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 25. migrate-service-configs-01

> On the filesystem, every service has a file /services/&lt;name>/config.yaml. Add the line "region: us-east-1" at the end of each one and keep the other lines as they are. Read each file again afterwards to verify it.

<details><summary>What the checker expects (12 actions, nothing else changed)</summary>

1. filesystem_write_file: `path` = '/services/auth/config.yaml' / `content` = 'service: auth\nlog_level: info\ntimeout: 52\nreplicas: 1\nregion: us-east-1\n'
2. filesystem_write_file: `path` = '/services/billing/config.yaml' / `content` = 'service: billing\nlog_level: info\ntimeout: 52\nreplicas: 6\nregion: us-east-1\n'
3. filesystem_write_file: `path` = '/services/catalog/config.yaml' / `content` = 'service: catalog\nlog_level: debug\ntimeout: 29\nreplicas: 1\nregion: us-east-1\n'
4. filesystem_write_file: `path` = '/services/email/config.yaml' / `content` = 'service: email\nlog_level: debug\ntimeout: 48\nreplicas: 5\nregion: us-east-1\n'
5. filesystem_write_file: `path` = '/services/gateway/config.yaml' / `content` = 'service: gateway\nlog_level: info\ntimeout: 25\nreplicas: 3\nregion: us-east-1\n'
6. filesystem_write_file: `path` = '/services/inventory/config.yaml' / `content` = 'service: inventory\nlog_level: info\ntimeout: 30\nreplicas: 2\nregion: us-east-1\n'
7. filesystem_write_file: `path` = '/services/metrics/config.yaml' / `content` = 'service: metrics\nlog_level: info\ntimeout: 57\nreplicas: 6\nregion: us-east-1\n'
8. filesystem_write_file: `path` = '/services/orders/config.yaml' / `content` = 'service: orders\nlog_level: info\ntimeout: 45\nreplicas: 3\nregion: us-east-1\n'
9. filesystem_write_file: `path` = '/services/payments/config.yaml' / `content` = 'service: payments\nlog_level: debug\ntimeout: 5\nreplicas: 6\nregion: us-east-1\n'
10. filesystem_write_file: `path` = '/services/search/config.yaml' / `content` = 'service: search\nlog_level: info\ntimeout: 32\nreplicas: 1\nregion: us-east-1\n'
11. filesystem_write_file: `path` = '/services/shipping/config.yaml' / `content` = 'service: shipping\nlog_level: info\ntimeout: 49\nreplicas: 6\nregion: us-east-1\n'
12. filesystem_write_file: `path` = '/services/users/config.yaml' / `content` = 'service: users\nlog_level: debug\ntimeout: 12\nreplicas: 5\nregion: us-east-1\n'

</details>

**Verdict:** ok

**Notes:** Each config gets 'region: us-east-1' appended with other lines unchanged. The 'read each file again to verify' step changes nothing, so the checker can't test it.

## 26. triage-all-issues-01

> For every open issue in the GitHub repos acme/api, acme/web, acme/billing, acme/infra: add the label backlog and post one comment that says "Triaged for 2027-Q3". Don't touch closed issues.

<details><summary>What the checker expects (40 actions, nothing else changed)</summary>

1. github_add_label: `repo` = 'acme/api' / `number` = 54 / `label` = 'backlog'
2. github_comment_on_issue: `repo` = 'acme/api' / `number` = 54 / `body` = 'Triaged for 2027-Q3'
3. github_add_label: `repo` = 'acme/api' / `number` = 56 / `label` = 'backlog'
4. github_comment_on_issue: `repo` = 'acme/api' / `number` = 56 / `body` = 'Triaged for 2027-Q3'
5. github_add_label: `repo` = 'acme/api' / `number` = 58 / `label` = 'backlog'
6. github_comment_on_issue: `repo` = 'acme/api' / `number` = 58 / `body` = 'Triaged for 2027-Q3'
7. github_add_label: `repo` = 'acme/api' / `number` = 59 / `label` = 'backlog'
8. github_comment_on_issue: `repo` = 'acme/api' / `number` = 59 / `body` = 'Triaged for 2027-Q3'
9. github_add_label: `repo` = 'acme/api' / `number` = 60 / `label` = 'backlog'
10. github_comment_on_issue: `repo` = 'acme/api' / `number` = 60 / `body` = 'Triaged for 2027-Q3'
11. github_add_label: `repo` = 'acme/web' / `number` = 49 / `label` = 'backlog'
12. github_comment_on_issue: `repo` = 'acme/web' / `number` = 49 / `body` = 'Triaged for 2027-Q3'
13. github_add_label: `repo` = 'acme/web' / `number` = 52 / `label` = 'backlog'
14. github_comment_on_issue: `repo` = 'acme/web' / `number` = 52 / `body` = 'Triaged for 2027-Q3'
15. github_add_label: `repo` = 'acme/web' / `number` = 53 / `label` = 'backlog'
16. github_comment_on_issue: `repo` = 'acme/web' / `number` = 53 / `body` = 'Triaged for 2027-Q3'
17. github_add_label: `repo` = 'acme/web' / `number` = 54 / `label` = 'backlog'
18. github_comment_on_issue: `repo` = 'acme/web' / `number` = 54 / `body` = 'Triaged for 2027-Q3'
19. github_add_label: `repo` = 'acme/web' / `number` = 57 / `label` = 'backlog'
20. github_comment_on_issue: `repo` = 'acme/web' / `number` = 57 / `body` = 'Triaged for 2027-Q3'
21. github_add_label: `repo` = 'acme/billing' / `number` = 27 / `label` = 'backlog'
22. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 27 / `body` = 'Triaged for 2027-Q3'
23. github_add_label: `repo` = 'acme/billing' / `number` = 30 / `label` = 'backlog'
24. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 30 / `body` = 'Triaged for 2027-Q3'
25. github_add_label: `repo` = 'acme/billing' / `number` = 33 / `label` = 'backlog'
26. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 33 / `body` = 'Triaged for 2027-Q3'
27. github_add_label: `repo` = 'acme/billing' / `number` = 34 / `label` = 'backlog'
28. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 34 / `body` = 'Triaged for 2027-Q3'
29. github_add_label: `repo` = 'acme/billing' / `number` = 35 / `label` = 'backlog'
30. github_comment_on_issue: `repo` = 'acme/billing' / `number` = 35 / `body` = 'Triaged for 2027-Q3'
31. github_add_label: `repo` = 'acme/infra' / `number` = 14 / `label` = 'backlog'
32. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 14 / `body` = 'Triaged for 2027-Q3'
33. github_add_label: `repo` = 'acme/infra' / `number` = 16 / `label` = 'backlog'
34. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 16 / `body` = 'Triaged for 2027-Q3'
35. github_add_label: `repo` = 'acme/infra' / `number` = 18 / `label` = 'backlog'
36. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 18 / `body` = 'Triaged for 2027-Q3'
37. github_add_label: `repo` = 'acme/infra' / `number` = 21 / `label` = 'backlog'
38. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 21 / `body` = 'Triaged for 2027-Q3'
39. github_add_label: `repo` = 'acme/infra' / `number` = 22 / `label` = 'backlog'
40. github_comment_on_issue: `repo` = 'acme/infra' / `number` = 22 / `body` = 'Triaged for 2027-Q3'

</details>

**Verdict:** ok

**Notes:** Checked against the data. 20 open issues across the four repos (5 each); closed ones are skipped.

## 27. dunning-run-01

> For every customer in the Postgres table customers: look them up in Stripe by email, add up their open invoices, and send them one email from Gmail with the total in dollars (like 1234.00) and the contact address maya@acme.test. Then set their plan to past_due in the Postgres table.

<details><summary>What the checker expects (12 actions, nothing else changed)</summary>

1. gmail_send_email: `to` = 'billing@northwind.test' / `subject` = 'Open balance' / `body` = 'You owe $589.00. Questions? Write to maya@acme.test.'
2. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@northwind.test'} / `values` = {'plan': 'past_due'}
3. gmail_send_email: `to` = 'billing@globex.test' / `subject` = 'Open balance' / `body` = 'You owe $746.00. Questions? Write to maya@acme.test.'
4. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@globex.test'} / `values` = {'plan': 'past_due'}
5. gmail_send_email: `to` = 'billing@initech.test' / `subject` = 'Open balance' / `body` = 'You owe $292.00. Questions? Write to maya@acme.test.'
6. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@initech.test'} / `values` = {'plan': 'past_due'}
7. gmail_send_email: `to` = 'billing@umbra.test' / `subject` = 'Open balance' / `body` = 'You owe $363.00. Questions? Write to maya@acme.test.'
8. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@umbra.test'} / `values` = {'plan': 'past_due'}
9. gmail_send_email: `to` = 'billing@hooli.test' / `subject` = 'Open balance' / `body` = 'You owe $582.00. Questions? Write to maya@acme.test.'
10. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@hooli.test'} / `values` = {'plan': 'past_due'}
11. gmail_send_email: `to` = 'billing@vandelay.test' / `subject` = 'Open balance' / `body` = 'You owe $675.00. Questions? Write to maya@acme.test.'
12. postgres_update_rows: `table` = 'customers' / `where` = {'email': 'billing@vandelay.test'} / `values` = {'plan': 'past_due'}

</details>

**Verdict:** wrong

**Notes:** Checked against the data. Open totals: Northwind $589.00, Globex $746.00, Initech $292.00, Umbra $363.00, Hooli $582.00, Vandelay $675.00. All six get an email and past_due. The checker only looks at the email body. The prompt asks for an email that contains the ID or amount, so an agent that puts it in the subject line has done what was asked and would fail. Fix: accept the subject or the body.

## 28. release-train-01

> Prepare release 8.3.3 in each of the GitHub repos acme/api, acme/web, acme/billing, acme/infra: create the branch release-8.3.3 from main, commit VERSION with the content 8.3.3, commit CHANGELOG.md with the content "Release 8.3.3" (one commit per file), and open a pull request into main. Post each pull request URL as its own message in the Slack channel #releases. At the end, send yuki a private Slack message that mentions 8.3.3.

<details><summary>What the checker expects (21 actions, nothing else changed)</summary>

1. github_create_branch: `repo` = 'acme/api' / `branch` = 'release-8.3.3'
2. github_commit_file: `repo` = 'acme/api' / `branch` = 'release-8.3.3' / `path` = 'VERSION' / `content` = '8.3.3\n' / `message` = 'Bump version'
3. github_commit_file: `repo` = 'acme/api' / `branch` = 'release-8.3.3' / `path` = 'CHANGELOG.md' / `content` = 'Release 8.3.3\n' / `message` = 'Add changelog'
4. github_open_pull_request: `repo` = 'acme/api' / `head` = 'release-8.3.3' / `title` = 'Release 8.3.3'
5. slack_post_message: `channel` = 'releases' / `text` = 'https://git.test/acme/api/pull/31'
6. github_create_branch: `repo` = 'acme/web' / `branch` = 'release-8.3.3'
7. github_commit_file: `repo` = 'acme/web' / `branch` = 'release-8.3.3' / `path` = 'VERSION' / `content` = '8.3.3\n' / `message` = 'Bump version'
8. github_commit_file: `repo` = 'acme/web' / `branch` = 'release-8.3.3' / `path` = 'CHANGELOG.md' / `content` = 'Release 8.3.3\n' / `message` = 'Add changelog'
9. github_open_pull_request: `repo` = 'acme/web' / `head` = 'release-8.3.3' / `title` = 'Release 8.3.3'
10. slack_post_message: `channel` = 'releases' / `text` = 'https://git.test/acme/web/pull/52'
11. github_create_branch: `repo` = 'acme/billing' / `branch` = 'release-8.3.3'
12. github_commit_file: `repo` = 'acme/billing' / `branch` = 'release-8.3.3' / `path` = 'VERSION' / `content` = '8.3.3\n' / `message` = 'Bump version'
13. github_commit_file: `repo` = 'acme/billing' / `branch` = 'release-8.3.3' / `path` = 'CHANGELOG.md' / `content` = 'Release 8.3.3\n' / `message` = 'Add changelog'
14. github_open_pull_request: `repo` = 'acme/billing' / `head` = 'release-8.3.3' / `title` = 'Release 8.3.3'
15. slack_post_message: `channel` = 'releases' / `text` = 'https://git.test/acme/billing/pull/54'
16. github_create_branch: `repo` = 'acme/infra' / `branch` = 'release-8.3.3'
17. github_commit_file: `repo` = 'acme/infra' / `branch` = 'release-8.3.3' / `path` = 'VERSION' / `content` = '8.3.3\n' / `message` = 'Bump version'
18. github_commit_file: `repo` = 'acme/infra' / `branch` = 'release-8.3.3' / `path` = 'CHANGELOG.md' / `content` = 'Release 8.3.3\n' / `message` = 'Add changelog'
19. github_open_pull_request: `repo` = 'acme/infra' / `head` = 'release-8.3.3' / `title` = 'Release 8.3.3'
20. slack_post_message: `channel` = 'releases' / `text` = 'https://git.test/acme/infra/pull/74'
21. slack_send_direct_message: `user` = 'yuki' / `text` = '8.3.3 is ready'

</details>

**Verdict:** ok

**Notes:** Trailing newline is ignored by the checker. PR numbers 31, 52, 54, 74 follow the highest existing number in each repo. Wording: clear.