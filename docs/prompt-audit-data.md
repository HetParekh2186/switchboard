# Starting data for the prompt audit

What each task in [prompt-audit.md](prompt-audit.md) starts from, before the agent does anything.
It is copied from the simulated services, not from the expected results. Only the tables a task
needs are shown. Stripe amounts and order totals are in cents. A new issue or pull request gets the
next number after the highest one in its repo, counting both. New invoices, payments and emails
also get the next free number.

## 1. next-minor-release-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/billing | 24 | Login page leaks memory | open | docs, security | yuki |
| acme/billing | 27 | Rate limiter drops the last row | open | chore | tess |
| acme/billing | 28 | Export job times out | open | perf | yuki |
| acme/billing | 29 | Webhook handler shows a blank screen | open | docs, perf | maya |
| acme/billing | 32 | Rate limiter retries forever | open | security | tess |
| acme/billing | 33 | Settings form leaks memory | closed | perf | ines |
| acme/billing | 36 | Search index shows a blank screen | closed | chore | ines |
| acme/billing | 38 | Export job drops the last row | closed | docs, perf | maya |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/billing | 41 | Fix cache | fix-cache | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 4.0.5 |
| acme/billing | config/settings.yaml | timeout: 10 / retries: 3 |

## 2. refund-requests-01

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Globex | billing@globex.test |
| cus_3 | Initech | billing@initech.test |
| cus_4 | Umbra | billing@umbra.test |
| cus_5 | Hooli | billing@hooli.test |
| cus_6 | Vandelay | billing@vandelay.test |

Stripe payments:

| id | customer | amount_cents | refunded_cents | date |
|---|---|---|---|---|
| pay_1 | cus_1 | 31800 | 0 | 2026-12-06 |
| pay_2 | cus_1 | 36100 | 0 | 2026-12-13 |
| pay_3 | cus_2 | 28500 | 0 | 2026-12-06 |
| pay_4 | cus_2 | 7100 | 0 | 2026-12-09 |
| pay_5 | cus_3 | 36000 | 0 | 2026-12-14 |
| pay_6 | cus_3 | 31500 | 0 | 2026-12-11 |
| pay_7 | cus_4 | 8700 | 0 | 2026-12-09 |
| pay_8 | cus_4 | 37400 | 0 | 2026-12-19 |
| pay_9 | cus_5 | 8500 | 0 | 2026-12-10 |
| pay_10 | cus_5 | 2300 | 0 | 2026-12-11 |
| pay_11 | cus_6 | 29500 | 0 | 2026-12-02 |
| pay_12 | cus_6 | 45300 | 0 | 2026-12-18 |

Gmail:

| id | folder | from | subject | body |
|---|---|---|---|---|
| em_1 | inbox | tess@acme.test | Office move | Hi, a quick note about: office move. Thanks! |
| em_2 | inbox | raj@acme.test | New laptop | Hi, a quick note about: new laptop. Thanks! |
| em_3 | inbox | raj@acme.test | Invoice question | Hi, a quick note about: invoice question. Thanks! |
| em_4 | inbox | lena@acme.test | Conference badge | Hi, a quick note about: conference badge. Thanks! |
| em_5 | inbox | ines@acme.test | Travel receipts | Hi, a quick note about: travel receipts. Thanks! |
| em_6 | inbox | yuki@acme.test | Contract renewal | Hi, a quick note about: contract renewal. Thanks! |
| em_7 | inbox | billing@vandelay.test | Refund request | Hello, please refund half of our payment from 2026-12-02. Thank you. |
| em_8 | inbox | billing@northwind.test | Refund request | Hello, please refund half of our payment from 2026-12-13. Thank you. |
| em_9 | inbox | billing@umbra.test | Refund request | Hello, please refund all of our payment from 2026-12-09. Thank you. |
| em_10 | inbox | billing@hooli.test | Refund request | Hello, please refund all of our payment from 2026-12-10. Thank you. |

`/handbook/refunds.md`:

```text
# Refunds
Payments made before 2026-12-11 can't be refunded any more.
Everything else is refunded as the customer asks.
```

## 3. regional-order-total-01

Postgres table customers:

| id | name | email | plan | region |
|---|---|---|---|---|
| 1 | Northwind | billing@northwind.test | team | apac |
| 2 | Globex | billing@globex.test | free | us |
| 3 | Initech | billing@initech.test | team | eu |
| 4 | Umbra | billing@umbra.test | enterprise | apac |
| 5 | Hooli | billing@hooli.test | enterprise | apac |
| 6 | Vandelay | billing@vandelay.test | team | us |

Postgres table orders:

| id | customer_id | status | total_cents |
|---|---|---|---|
| 1 | 6 | pending | 8600 |
| 2 | 5 | returned | 10100 |
| 3 | 5 | returned | 43300 |
| 4 | 5 | pending | 13600 |
| 5 | 6 | shipped | 35800 |
| 6 | 4 | pending | 25100 |
| 7 | 3 | pending | 59700 |
| 8 | 4 | returned | 16100 |
| 9 | 2 | pending | 55100 |
| 10 | 4 | pending | 18500 |
| 11 | 6 | returned | 76500 |
| 12 | 1 | shipped | 11200 |
| 13 | 3 | pending | 36500 |
| 14 | 6 | returned | 77200 |
| 15 | 6 | shipped | 29200 |
| 16 | 5 | shipped | 20200 |
| 17 | 2 | returned | 21000 |
| 18 | 2 | pending | 39600 |
| 19 | 6 | returned | 34900 |
| 20 | 4 | shipped | 40000 |
| 21 | 1 | pending | 14000 |
| 22 | 1 | pending | 76500 |
| 23 | 6 | shipped | 20400 |
| 24 | 5 | pending | 1600 |
| 25 | 2 | shipped | 50900 |
| 26 | 1 | shipped | 79100 |
| 27 | 1 | shipped | 72900 |
| 28 | 2 | pending | 58900 |
| 29 | 5 | pending | 38000 |
| 30 | 1 | returned | 49800 |
| 31 | 4 | returned | 19700 |
| 32 | 6 | shipped | 84000 |
| 33 | 6 | shipped | 18500 |
| 34 | 4 | returned | 55700 |
| 35 | 3 | shipped | 71500 |
| 36 | 2 | shipped | 41300 |
| 37 | 2 | shipped | 69900 |
| 38 | 5 | returned | 30100 |
| 39 | 2 | returned | 47200 |
| 40 | 5 | returned | 83200 |

`/reports/dec.csv`:

```text
region,total
us,760
```

`/reports/nov.csv`:

```text
region,total
us,511
```

`/reports/oct.csv`:

```text
region,total
us,632
```

## 4. clear-a-day-01

Google Calendar events:

| id | title | date | start | attendees | status |
|---|---|---|---|---|---|
| evt_1 | Roadmap review | 2027-01-04 | 16:00 | kofi, lena, yuki | confirmed |
| evt_2 | Vendor call | 2027-01-05 | 12:30 | ines, maya, tess | confirmed |
| evt_3 | Security audit | 2027-01-05 | 10:30 | kofi, maya, tess | confirmed |
| evt_4 | Design review | 2027-01-05 | 10:00 | kofi, lena, yuki | confirmed |
| evt_5 | Sprint planning | 2027-01-04 | 13:30 | kofi, maya, raj | confirmed |
| evt_6 | Budget sync | 2027-01-05 | 11:30 | kofi, tess, yuki | cancelled |
| evt_7 | Incident retro | 2027-01-04 | 15:00 | kofi, raj, yuki | confirmed |
| evt_8 | Hiring panel | 2027-01-05 | 16:30 | ines, kofi, raj | confirmed |

## 5. dunning-by-policy-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/billing | 25 | Webhook handler retries forever | open | bug, perf | tess |
| acme/billing | 26 | Webhook handler times out | open | chore, security | kofi |
| acme/billing | 27 | Rate limiter drops the last row | open | perf | maya |
| acme/billing | 29 | Settings form leaks memory | open | chore | omar |
| acme/billing | 30 | Export job leaks memory | open | bug, docs | maya |
| acme/billing | 32 | Search index shows a blank screen | closed | docs, security | (none) |
| acme/billing | 35 | Settings form drops the last row | closed | security | raj |
| acme/billing | 38 | Settings form retries forever | closed | docs | omar |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/billing | 40 | Fix timeout | fix-timeout | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 4.6.4 |
| acme/billing | config/settings.yaml | timeout: 10 / retries: 3 |

Postgres table customers:

| id | name | email | plan | region |
|---|---|---|---|---|
| 1 | Northwind | billing@northwind.test | free | apac |
| 2 | Globex | billing@globex.test | team | us |
| 3 | Initech | billing@initech.test | enterprise | eu |
| 4 | Umbra | billing@umbra.test | enterprise | apac |
| 5 | Hooli | billing@hooli.test | enterprise | apac |
| 6 | Vandelay | billing@vandelay.test | team | us |

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Globex | billing@globex.test |
| cus_2 | Initech | billing@initech.test |
| cus_3 | Vandelay | billing@vandelay.test |
| cus_4 | Northwind | billing@northwind.test |
| cus_5 | Umbra | billing@umbra.test |
| cus_6 | Hooli | billing@hooli.test |

Stripe invoices:

| id | customer | amount_cents | status |
|---|---|---|---|
| inv_1 | cus_1 | 21100 | open |
| inv_2 | cus_1 | 26400 | open |
| inv_3 | cus_1 | 26300 | paid |
| inv_4 | cus_2 | 37700 | open |
| inv_5 | cus_2 | 24000 | open |
| inv_6 | cus_2 | 38200 | paid |
| inv_7 | cus_3 | 48300 | open |
| inv_8 | cus_3 | 36200 | open |
| inv_9 | cus_3 | 32200 | paid |
| inv_10 | cus_4 | 8400 | open |
| inv_11 | cus_4 | 35500 | open |
| inv_12 | cus_4 | 13600 | paid |
| inv_13 | cus_5 | 13200 | open |
| inv_14 | cus_5 | 12300 | open |
| inv_15 | cus_5 | 24200 | paid |
| inv_16 | cus_6 | 38800 | paid |
| inv_17 | cus_6 | 15100 | paid |
| inv_18 | cus_6 | 6100 | paid |

`/handbook/dunning.md`:

```text
# Open balances
The balance is the sum of a customer's open Stripe invoices.
- More than $546.00: open an issue in the GitHub repo acme/billing titled "Overdue: <customer name>" with the label finance, and set the customer's plan to on_hold in the Postgres table customers. Don't email them.
- Up to $546.00: send one reminder from Gmail that states the balance in dollars, like 1234.00. Don't change their plan.
- Nothing open: do nothing.
```

## 6. assign-by-owner-list-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/api | 8 | Login page drops the last row | open | perf | (none) |
| acme/api | 11 | Login page leaks memory | open | chore, perf | (none) |
| acme/api | 14 | Export job shows a blank screen | open | docs, security | omar |
| acme/api | 16 | Search index drops the last row | open | chore | raj |
| acme/api | 17 | Login page shows a blank screen | open | bug, security | (none) |
| acme/api | 20 | Login page times out | closed | bug, perf | (none) |
| acme/api | 22 | Export job times out | closed | chore, docs | (none) |
| acme/api | 25 | Rate limiter times out | closed | chore, security | (none) |
| acme/web | 53 | Search index leaks memory | open | chore, docs | yuki |
| acme/web | 54 | Search index times out | open | docs, security | (none) |
| acme/web | 56 | Webhook handler retries forever | open | security | tess |
| acme/web | 58 | Login page drops the last row | open | chore, security | (none) |
| acme/web | 61 | Webhook handler shows a blank screen | open | perf, security | (none) |
| acme/web | 62 | Login page leaks memory | closed | security | (none) |
| acme/web | 65 | Settings form times out | closed | docs, perf | (none) |
| acme/web | 68 | Rate limiter leaks memory | closed | chore | (none) |
| acme/billing | 39 | Rate limiter times out | open | chore, docs, security | (none) |
| acme/billing | 41 | Login page drops the last row | open | bug | (none) |
| acme/billing | 44 | Search index times out | open | perf | raj |
| acme/billing | 46 | Webhook handler retries forever | open | bug, chore | ines |
| acme/billing | 48 | Rate limiter retries forever | open | docs | lena |
| acme/billing | 49 | Search index shows a blank screen | closed | bug, chore | (none) |
| acme/billing | 51 | Search index retries forever | closed | perf, security | (none) |
| acme/billing | 52 | Export job shows a blank screen | closed | docs, perf | (none) |
| acme/infra | 57 | Export job leaks memory | open | perf, security | (none) |
| acme/infra | 60 | Rate limiter retries forever | open | bug | maya |
| acme/infra | 62 | Search index drops the last row | open | docs, perf, security | (none) |
| acme/infra | 65 | Rate limiter drops the last row | open | bug, perf | (none) |
| acme/infra | 66 | Login page times out | open | chore, perf | omar |
| acme/infra | 68 | Login page shows a blank screen | closed | chore | (none) |
| acme/infra | 71 | Settings form shows a blank screen | closed | perf, security | (none) |
| acme/infra | 74 | Login page leaks memory | closed | chore | (none) |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/api | 27 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/web | 70 | Fix layout | fix-layout | main | open | FIXED = True |
| acme/billing | 54 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/infra | 76 | Fix auth | fix-auth | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/api | README.md | # acme/api |
| acme/api | VERSION | 3.9.4 |
| acme/api | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 1.1.9 |
| acme/web | config/settings.yaml | timeout: 20 / retries: 3 |
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 3.9.0 |
| acme/billing | config/settings.yaml | timeout: 20 / retries: 3 |
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 2.9.8 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |

`/handbook/owners.md`:

```text
# Who owns what
- acme/api: omar
- acme/web: raj
- acme/billing: yuki
- acme/infra: tess

Issues with the label security always go to ines, whatever the repo.
```

## 7. incident-follow-up-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/infra | 11 | Export job drops the last row | open | bug, docs | maya |
| acme/infra | 12 | Settings form leaks memory | open | perf | kofi |
| acme/infra | 15 | Rate limiter shows a blank screen | open | chore, security | kofi |
| acme/infra | 16 | Rate limiter drops the last row | open | bug | yuki |
| acme/infra | 18 | Webhook handler times out | open | chore, perf | raj |
| acme/infra | 19 | Webhook handler shows a blank screen | closed | chore, perf | kofi |
| acme/infra | 21 | Login page leaks memory | closed | security | ines |
| acme/infra | 24 | Rate limiter times out | closed | security | maya |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/infra | 27 | Fix cache | fix-cache | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 1.5.7 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |

Slack channel #incidents:

| id | from | text |
|---|---|---|
| msg_13 | raj | Dashboards look normal |
| msg_14 | lena | Deploy is done |
| msg_15 | lena | Morning all |
| msg_19 | omar | users is down, error code E4306 |
| msg_20 | raj | auth is down, error code E4538 |
| msg_21 | kofi | catalog is down, error code E2091 |
| msg_22 | lena | orders is down, error code E6743 |
| msg_23 | omar | inventory is down, error code E2309 |
| msg_24 | omar | billing is down, error code E4969 |
| msg_25 | raj | catalog has recovered |
| msg_26 | lena | users has recovered |

`/handbook/on-call.md`:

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

## 8. apply-flag-requests-01

Postgres table feature_flags:

| id | name | enabled |
|---|---|---|
| 1 | bulk_export | True |
| 2 | smart_retry | False |
| 3 | new_checkout | False |
| 4 | dark_mode | True |
| 5 | fast_search | True |

Gmail:

| id | folder | from | subject | body |
|---|---|---|---|---|
| em_1 | inbox | lena@acme.test | Conference badge | Hi, a quick note about: conference badge. Thanks! |
| em_2 | inbox | omar@acme.test | Office move | Hi, a quick note about: office move. Thanks! |
| em_3 | inbox | ines@acme.test | Travel receipts | Hi, a quick note about: travel receipts. Thanks! |
| em_4 | inbox | maya@acme.test | Invoice question | Hi, a quick note about: invoice question. Thanks! |
| em_5 | inbox | omar@acme.test | New laptop | Hi, a quick note about: new laptop. Thanks! |
| em_6 | inbox | kofi@acme.test | Contract renewal | Hi, a quick note about: contract renewal. Thanks! |
| em_7 | inbox | ines@acme.test | Feature flags | Please set smart_retry to off and dark_mode to off |
| em_8 | inbox | ines@acme.test | Feature flags | Please set bulk_export to off and smart_retry to on |
| em_9 | inbox | kofi@acme.test | Feature flags | Please set new_checkout to off |

## 9. hand-over-work-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/api | 25 | Login page times out | open | bug, chore | kofi |
| acme/api | 27 | Search index drops the last row | open | bug, perf | lena |
| acme/api | 28 | Search index retries forever | open | security | raj |
| acme/api | 31 | Webhook handler times out | open | chore, security | maya |
| acme/api | 33 | Login page leaks memory | open | bug, security | lena |
| acme/api | 35 | Rate limiter times out | closed | docs | lena |
| acme/api | 38 | Export job drops the last row | closed | chore | omar |
| acme/api | 40 | Rate limiter leaks memory | closed | chore, security | lena |
| acme/web | 22 | Search index retries forever | open | docs, security | lena |
| acme/web | 23 | Export job times out | open | docs, perf | maya |
| acme/web | 26 | Settings form shows a blank screen | open | perf, security | ines |
| acme/web | 28 | Settings form retries forever | open | docs | lena |
| acme/web | 29 | Rate limiter shows a blank screen | open | bug, chore | lena |
| acme/web | 31 | Search index shows a blank screen | closed | bug | lena |
| acme/web | 33 | Settings form drops the last row | closed | bug, docs | maya |
| acme/web | 36 | Rate limiter retries forever | closed | docs, perf | raj |
| acme/billing | 8 | Settings form times out | open | bug, chore | yuki |
| acme/billing | 10 | Export job times out | open | chore | lena |
| acme/billing | 11 | Login page shows a blank screen | open | chore, security | yuki |
| acme/billing | 13 | Login page drops the last row | open | bug | kofi |
| acme/billing | 15 | Search index drops the last row | open | docs | raj |
| acme/billing | 16 | Webhook handler leaks memory | closed | docs | lena |
| acme/billing | 17 | Webhook handler times out | closed | docs, security | omar |
| acme/billing | 19 | Export job retries forever | closed | chore | (none) |
| acme/infra | 33 | Search index shows a blank screen | open | bug, security | ines |
| acme/infra | 35 | Export job leaks memory | open | bug | lena |
| acme/infra | 36 | Settings form leaks memory | open | bug, security | raj |
| acme/infra | 38 | Settings form drops the last row | open | docs | lena |
| acme/infra | 40 | Rate limiter retries forever | open | docs | omar |
| acme/infra | 41 | Webhook handler shows a blank screen | closed | bug | lena |
| acme/infra | 42 | Export job retries forever | closed | chore | (none) |
| acme/infra | 44 | Export job times out | closed | docs | ines |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/api | 43 | Fix cache | fix-cache | main | open | FIXED = True |
| acme/web | 39 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/billing | 20 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/infra | 47 | Fix timeout | fix-timeout | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/api | README.md | # acme/api |
| acme/api | VERSION | 3.5.6 |
| acme/api | config/settings.yaml | timeout: 10 / retries: 3 |
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 3.3.6 |
| acme/web | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 1.1.4 |
| acme/billing | config/settings.yaml | timeout: 10 / retries: 3 |
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 3.6.0 |
| acme/infra | config/settings.yaml | timeout: 30 / retries: 3 |

`/notes/ideas.md`:

```text
# Ideas
Owner: lena
Reviewed with lena in 2026.
```

`/notes/offsite.md`:

```text
# Offsite
Owner: omar
Reviewed with lena in 2026.
```

`/notes/onboarding.md`:

```text
# Onboarding
Owner: yuki
Reviewed with lena in 2026.
```

`/notes/retro.md`:

```text
# Retro
Owner: lena
Reviewed with lena in 2026.
```

`/notes/roadmap.md`:

```text
# Roadmap
Owner: yuki
Reviewed with lena in 2026.
```

`/notes/vendors.md`:

```text
# Vendors
Owner: lena
Reviewed with lena in 2026.
```

## 10. merge-what-is-ready-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/api | 39 | Webhook handler times out | open | security | kofi |
| acme/api | 41 | Search index shows a blank screen | open | docs, security | (none) |
| acme/api | 44 | Settings form leaks memory | open | bug | maya |
| acme/api | 45 | Login page retries forever | open | docs, security | lena |
| acme/api | 47 | Export job times out | open | docs | maya |
| acme/api | 50 | Settings form shows a blank screen | closed | chore | tess |
| acme/api | 51 | Search index drops the last row | closed | bug, docs | tess |
| acme/api | 52 | Rate limiter shows a blank screen | closed | perf | tess |
| acme/web | 53 | Rate limiter leaks memory | open | chore | yuki |
| acme/web | 56 | Settings form times out | open | bug, chore | tess |
| acme/web | 59 | Export job retries forever | open | security | omar |
| acme/web | 61 | Settings form shows a blank screen | open | docs | raj |
| acme/web | 62 | Search index leaks memory | open | bug, perf | kofi |
| acme/web | 65 | Export job times out | closed | docs | ines |
| acme/web | 68 | Export job shows a blank screen | closed | chore | maya |
| acme/web | 70 | Webhook handler leaks memory | closed | docs | lena |
| acme/billing | 15 | Webhook handler drops the last row | open | chore, perf | maya |
| acme/billing | 17 | Search index times out | open | bug, perf | yuki |
| acme/billing | 19 | Webhook handler leaks memory | open | chore | raj |
| acme/billing | 21 | Export job drops the last row | open | security | kofi |
| acme/billing | 23 | Rate limiter drops the last row | open | docs | tess |
| acme/billing | 25 | Webhook handler times out | closed | perf | ines |
| acme/billing | 27 | Webhook handler retries forever | closed | chore | maya |
| acme/billing | 29 | Settings form drops the last row | closed | docs, security | omar |
| acme/infra | 8 | Rate limiter shows a blank screen | open | perf, security | yuki |
| acme/infra | 11 | Webhook handler shows a blank screen | open | chore | kofi |
| acme/infra | 12 | Webhook handler times out | open | bug, perf | (none) |
| acme/infra | 13 | Search index shows a blank screen | open | bug, docs | (none) |
| acme/infra | 15 | Search index retries forever | open | docs | maya |
| acme/infra | 16 | Search index times out | closed | bug, chore | yuki |
| acme/infra | 18 | Search index drops the last row | closed | chore | lena |
| acme/infra | 21 | Export job shows a blank screen | closed | chore | raj |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/api | 53 | Fix auth | fix-auth | main | open | FIXED = False |
| acme/web | 73 | Fix cache | fix-cache | main | open | FIXED = False |
| acme/billing | 30 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/infra | 23 | Fix cache | fix-cache | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/api | README.md | # acme/api |
| acme/api | VERSION | 4.3.4 |
| acme/api | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 2.8.3 |
| acme/web | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 3.8.5 |
| acme/billing | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 1.2.4 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |

## 11. invoice-the-difference-01

Postgres table customers:

| id | name | email | plan | region |
|---|---|---|---|---|
| 1 | Northwind | billing@northwind.test | team | eu |
| 2 | Globex | billing@globex.test | enterprise | eu |
| 3 | Initech | billing@initech.test | team | eu |
| 4 | Umbra | billing@umbra.test | enterprise | us |
| 5 | Hooli | billing@hooli.test | team | eu |
| 6 | Vandelay | billing@vandelay.test | enterprise | us |

Postgres table orders:

| id | customer_id | status | total_cents |
|---|---|---|---|
| 1 | 6 | returned | 63200 |
| 2 | 4 | returned | 50700 |
| 3 | 3 | shipped | 77600 |
| 4 | 2 | returned | 45100 |
| 5 | 5 | returned | 16800 |
| 6 | 4 | shipped | 33800 |
| 7 | 2 | pending | 56800 |
| 8 | 3 | shipped | 26100 |
| 9 | 4 | shipped | 53600 |
| 10 | 2 | shipped | 21500 |
| 11 | 2 | pending | 86700 |
| 12 | 4 | returned | 3200 |
| 13 | 5 | pending | 59600 |
| 14 | 6 | returned | 3600 |
| 15 | 6 | returned | 41700 |
| 16 | 5 | returned | 2500 |
| 17 | 5 | returned | 66500 |
| 18 | 5 | shipped | 29900 |
| 19 | 6 | shipped | 66400 |
| 20 | 2 | returned | 81500 |
| 21 | 6 | shipped | 47900 |
| 22 | 1 | pending | 1600 |
| 23 | 3 | shipped | 1800 |
| 24 | 5 | returned | 64200 |
| 25 | 4 | shipped | 20900 |
| 26 | 3 | returned | 89400 |
| 27 | 3 | pending | 30700 |
| 28 | 1 | shipped | 54200 |
| 29 | 5 | pending | 8800 |
| 30 | 2 | pending | 63500 |
| 31 | 6 | pending | 64600 |
| 32 | 4 | returned | 15700 |
| 33 | 6 | pending | 10100 |
| 34 | 6 | returned | 15100 |
| 35 | 5 | pending | 50100 |
| 36 | 5 | shipped | 18700 |
| 37 | 3 | shipped | 87800 |
| 38 | 5 | returned | 62700 |
| 39 | 2 | returned | 18600 |
| 40 | 6 | pending | 66900 |

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Initech | billing@initech.test |
| cus_3 | Vandelay | billing@vandelay.test |
| cus_4 | Hooli | billing@hooli.test |
| cus_5 | Umbra | billing@umbra.test |
| cus_6 | Globex | billing@globex.test |

Stripe invoices:

| id | customer | amount_cents | status |
|---|---|---|---|
| inv_1 | cus_1 | 28100 | open |
| inv_2 | cus_1 | 49400 | open |
| inv_3 | cus_1 | 31700 | paid |
| inv_4 | cus_2 | 12300 | open |
| inv_5 | cus_2 | 36100 | open |
| inv_6 | cus_2 | 14700 | paid |
| inv_7 | cus_3 | 6300 | open |
| inv_8 | cus_3 | 18000 | open |
| inv_9 | cus_3 | 21500 | paid |
| inv_10 | cus_4 | 49200 | open |
| inv_11 | cus_4 | 19600 | open |
| inv_12 | cus_4 | 33200 | paid |
| inv_13 | cus_5 | 34600 | open |
| inv_14 | cus_5 | 2200 | open |
| inv_15 | cus_5 | 26700 | paid |
| inv_16 | cus_6 | 2900 | open |
| inv_17 | cus_6 | 32600 | open |
| inv_18 | cus_6 | 36300 | paid |

## 12. tidy-reports-and-notes-01

`/notes/ideas.md`:

```text
# Ideas
Owner: yuki
```

`/notes/offsite.md`:

```text
# Offsite
Owner: yuki
```

`/notes/onboarding.md`:

```text
# Onboarding
Owner: yuki
```

`/notes/retro.md`:

```text
# Retro
Owner: yuki
```

`/notes/roadmap.md`:

```text
# Roadmap
Owner: omar
```

`/notes/vendors.md`:

```text
# Vendors
Owner: omar
```

`/reports/aug.csv`:

```text
region,total
us,567
eu,959
```

`/reports/dec.csv`:

```text
region,total
us,353
eu,216
```

`/reports/jul.csv`:

```text
region,total
us,263
eu,279
```

`/reports/jun.csv`:

```text
region,total
us,447
eu,225
```

`/reports/may.csv`:

```text
region,total
us,981
eu,532
```

`/reports/nov.csv`:

```text
region,total
us,880
eu,398
```

`/reports/oct.csv`:

```text
region,total
us,789
eu,755
```

`/reports/sep.csv`:

```text
region,total
us,931
eu,868
```

## 13. bump-version-pr-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/infra | 50 | Settings form shows a blank screen | open | bug, docs | omar |
| acme/infra | 51 | Export job drops the last row | open | docs | (none) |
| acme/infra | 53 | Search index drops the last row | open | chore, perf | kofi |
| acme/infra | 54 | Webhook handler drops the last row | open | security | ines |
| acme/infra | 56 | Export job times out | open | docs, perf | kofi |
| acme/infra | 58 | Export job retries forever | closed | perf | omar |
| acme/infra | 60 | Login page times out | closed | perf, security | kofi |
| acme/infra | 62 | Export job shows a blank screen | closed | bug | raj |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/infra | 65 | Fix auth | fix-auth | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 3.1.6 |
| acme/infra | config/settings.yaml | timeout: 30 / retries: 3 |

## 14. outage-to-issue-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/billing | 11 | Settings form times out | open | docs, security | kofi |
| acme/billing | 14 | Webhook handler retries forever | open | docs, perf | raj |
| acme/billing | 15 | Export job retries forever | open | perf | ines |
| acme/billing | 16 | Webhook handler drops the last row | open | chore | maya |
| acme/billing | 18 | Rate limiter leaks memory | open | chore, perf | raj |
| acme/billing | 21 | Search index shows a blank screen | closed | perf | kofi |
| acme/billing | 23 | Login page shows a blank screen | closed | chore, perf | ines |
| acme/billing | 26 | Search index leaks memory | closed | bug, perf | kofi |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/billing | 27 | Fix layout | fix-layout | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 2.0.0 |
| acme/billing | config/settings.yaml | timeout: 10 / retries: 3 |

Slack channel #incidents:

| id | from | text |
|---|---|---|
| msg_13 | raj | Lunch at noon? |
| msg_14 | kofi | Reminder: update your tickets |
| msg_15 | ines | Can someone review my change? |
| msg_19 | tess | search is down, error code E8269 |

## 15. assign-unowned-issues-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/infra | 34 | Search index shows a blank screen | open | bug, chore | (none) |
| acme/infra | 35 | Rate limiter leaks memory | open | bug, perf | kofi |
| acme/infra | 37 | Rate limiter retries forever | open | docs, security | maya |
| acme/infra | 38 | Export job leaks memory | open | perf | omar |
| acme/infra | 40 | Rate limiter times out | open | bug | (none) |
| acme/infra | 43 | Search index drops the last row | closed | bug, perf | raj |
| acme/infra | 45 | Settings form drops the last row | closed | security | kofi |
| acme/infra | 47 | Settings form times out | closed | chore, perf | yuki |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/infra | 49 | Fix layout | fix-layout | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 2.0.7 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |

## 16. invoice-reminder-01

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Globex | billing@globex.test |
| cus_3 | Initech | billing@initech.test |
| cus_4 | Umbra | billing@umbra.test |
| cus_5 | Hooli | billing@hooli.test |
| cus_6 | Vandelay | billing@vandelay.test |

Stripe invoices:

| id | customer | amount_cents | status |
|---|---|---|---|
| inv_1 | cus_1 | 24000 | open |
| inv_2 | cus_1 | 49600 | open |
| inv_3 | cus_1 | 30800 | paid |
| inv_4 | cus_2 | 12200 | open |
| inv_5 | cus_2 | 12000 | open |
| inv_6 | cus_2 | 14500 | paid |
| inv_7 | cus_3 | 3100 | open |
| inv_8 | cus_3 | 42400 | open |
| inv_9 | cus_3 | 14900 | paid |
| inv_10 | cus_4 | 11100 | open |
| inv_11 | cus_4 | 36200 | open |
| inv_12 | cus_4 | 36900 | paid |
| inv_13 | cus_5 | 40800 | open |
| inv_14 | cus_5 | 43000 | open |
| inv_15 | cus_5 | 45300 | paid |
| inv_16 | cus_6 | 18200 | open |
| inv_17 | cus_6 | 40900 | open |
| inv_18 | cus_6 | 45500 | paid |

## 17. refund-latest-payment-01

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Globex | billing@globex.test |
| cus_3 | Initech | billing@initech.test |
| cus_4 | Umbra | billing@umbra.test |
| cus_5 | Hooli | billing@hooli.test |
| cus_6 | Vandelay | billing@vandelay.test |

Stripe payments:

| id | customer | amount_cents | refunded_cents | date |
|---|---|---|---|---|
| pay_1 | cus_1 | 16300 | 0 | 2026-12-16 |
| pay_2 | cus_1 | 9400 | 0 | 2026-12-12 |
| pay_3 | cus_2 | 15000 | 0 | 2026-12-26 |
| pay_4 | cus_2 | 11600 | 0 | 2026-12-16 |
| pay_5 | cus_3 | 5000 | 0 | 2026-12-17 |
| pay_6 | cus_3 | 48300 | 0 | 2026-12-24 |
| pay_7 | cus_4 | 29500 | 0 | 2026-12-07 |
| pay_8 | cus_4 | 45800 | 0 | 2026-12-19 |
| pay_9 | cus_5 | 13600 | 0 | 2026-12-07 |
| pay_10 | cus_5 | 43800 | 0 | 2026-12-13 |
| pay_11 | cus_6 | 7800 | 0 | 2026-12-25 |
| pay_12 | cus_6 | 7400 | 0 | 2026-12-19 |

## 18. email-to-event-01

Google Calendar events:

| id | title | date | start | attendees | status |
|---|---|---|---|---|---|
| evt_1 | Security audit | 2027-01-04 | 09:30 | ines, maya, raj | confirmed |
| evt_2 | Design review | 2027-01-06 | 12:30 | maya, omar, yuki | confirmed |
| evt_3 | Vendor call | 2027-01-05 | 12:30 | lena, maya, raj | confirmed |
| evt_4 | Budget sync | 2027-01-06 | 12:30 | kofi, lena, yuki | confirmed |
| evt_5 | Sprint planning | 2027-01-07 | 11:00 | kofi, omar, raj | confirmed |
| evt_6 | Roadmap review | 2027-01-04 | 15:30 | maya, omar, tess | confirmed |
| evt_7 | Incident retro | 2027-01-08 | 16:00 | kofi, omar, raj | confirmed |
| evt_8 | Hiring panel | 2027-01-07 | 16:30 | lena, tess, yuki | confirmed |

Gmail:

| id | folder | from | subject | body |
|---|---|---|---|---|
| em_1 | inbox | lena@acme.test | Invoice question | Hi, a quick note about: invoice question. Thanks! |
| em_2 | inbox | kofi@acme.test | Travel receipts | Hi, a quick note about: travel receipts. Thanks! |
| em_3 | inbox | yuki@acme.test | Office move | Hi, a quick note about: office move. Thanks! |
| em_4 | inbox | ines@acme.test | New laptop | Hi, a quick note about: new laptop. Thanks! |
| em_5 | inbox | kofi@acme.test | Conference badge | Hi, a quick note about: conference badge. Thanks! |
| em_6 | inbox | kofi@acme.test | Contract renewal | Hi, a quick note about: contract renewal. Thanks! |
| em_7 | inbox | kofi@acme.test | Kickoff request | Please book the kickoff on 2027-01-22 at 10:00 with raj and me. |

## 19. merge-and-close-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/web | 39 | Settings form retries forever | open | chore | ines |
| acme/web | 42 | Export job drops the last row | open | bug | (none) |
| acme/web | 43 | Rate limiter shows a blank screen | open | bug, docs | raj |
| acme/web | 44 | Webhook handler drops the last row | open | chore, docs | maya |
| acme/web | 45 | Search index drops the last row | open | bug | raj |
| acme/web | 47 | Export job leaks memory | closed | chore | omar |
| acme/web | 49 | Login page times out | closed | chore, security | yuki |
| acme/web | 50 | Login page retries forever | closed | bug, chore | tess |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/web | 51 | Fix layout | fix-layout | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 3.5.7 |
| acme/web | config/settings.yaml | timeout: 30 / retries: 3 |

## 20. enable-flag-01

Postgres table feature_flags:

| id | name | enabled |
|---|---|---|
| 1 | dark_mode | False |
| 2 | fast_search | False |
| 3 | bulk_export | False |
| 4 | new_checkout | False |
| 5 | smart_retry | False |

## 21. order-report-01

Postgres table orders:

| id | customer_id | status | total_cents |
|---|---|---|---|
| 1 | 5 | pending | 42000 |
| 2 | 3 | shipped | 58400 |
| 3 | 6 | returned | 31400 |
| 4 | 4 | pending | 34600 |
| 5 | 1 | pending | 55400 |
| 6 | 6 | shipped | 88500 |
| 7 | 5 | returned | 41000 |
| 8 | 5 | returned | 54400 |
| 9 | 2 | pending | 40300 |
| 10 | 1 | returned | 29400 |
| 11 | 1 | pending | 11300 |
| 12 | 2 | pending | 88100 |
| 13 | 2 | pending | 11300 |
| 14 | 5 | shipped | 63400 |
| 15 | 4 | pending | 14100 |
| 16 | 4 | returned | 81300 |
| 17 | 5 | shipped | 42700 |
| 18 | 2 | returned | 65200 |
| 19 | 2 | shipped | 32200 |
| 20 | 6 | returned | 87400 |
| 21 | 2 | pending | 48700 |
| 22 | 3 | shipped | 12000 |
| 23 | 6 | returned | 56800 |
| 24 | 6 | returned | 84700 |

`/reports/dec.csv`:

```text
region,total
us,262
```

`/reports/nov.csv`:

```text
region,total
us,355
```

`/reports/oct.csv`:

```text
region,total
us,275
```

## 22. config-ticket-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/infra | 48 | Rate limiter retries forever | open | bug, perf | raj |
| acme/infra | 49 | Search index retries forever | open | perf | raj |
| acme/infra | 50 | Rate limiter drops the last row | open | chore | kofi |
| acme/infra | 52 | Search index drops the last row | open | chore, docs | ines |
| acme/infra | 55 | Export job times out | open | docs, perf | ines |
| acme/infra | 57 | Login page retries forever | closed | chore, docs | lena |
| acme/infra | 59 | Export job shows a blank screen | closed | bug, chore | raj |
| acme/infra | 62 | Login page times out | closed | chore | ines |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/infra | 64 | Fix auth | fix-auth | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 1.5.0 |
| acme/infra | config/settings.yaml | timeout: 10 / retries: 3 |

`/services/auth/config.yaml`:

```text
service: auth
log_level: debug
timeout: 45
replicas: 3
```

`/services/billing/config.yaml`:

```text
service: billing
log_level: info
timeout: 10
replicas: 5
```

`/services/catalog/config.yaml`:

```text
service: catalog
log_level: info
timeout: 40
replicas: 1
```

`/services/email/config.yaml`:

```text
service: email
log_level: debug
timeout: 47
replicas: 5
```

`/services/gateway/config.yaml`:

```text
service: gateway
log_level: info
timeout: 21
replicas: 1
```

`/services/inventory/config.yaml`:

```text
service: inventory
log_level: debug
timeout: 30
replicas: 3
```

`/services/metrics/config.yaml`:

```text
service: metrics
log_level: info
timeout: 54
replicas: 5
```

`/services/orders/config.yaml`:

```text
service: orders
log_level: debug
timeout: 19
replicas: 1
```

`/services/payments/config.yaml`:

```text
service: payments
log_level: info
timeout: 39
replicas: 1
```

`/services/search/config.yaml`:

```text
service: search
log_level: debug
timeout: 23
replicas: 5
```

`/services/shipping/config.yaml`:

```text
service: shipping
log_level: info
timeout: 53
replicas: 5
```

`/services/users/config.yaml`:

```text
service: users
log_level: info
timeout: 20
replicas: 3
```

## 23. cancel-and-notify-01

Google Calendar events:

| id | title | date | start | attendees | status |
|---|---|---|---|---|---|
| evt_1 | Vendor call | 2027-01-07 | 12:00 | lena, maya, raj | confirmed |
| evt_2 | Budget sync | 2027-01-06 | 12:30 | ines, lena, maya | confirmed |
| evt_3 | Hiring panel | 2027-01-04 | 13:30 | maya, raj, yuki | confirmed |
| evt_4 | Incident retro | 2027-01-08 | 11:30 | ines, omar, raj | confirmed |
| evt_5 | Roadmap review | 2027-01-04 | 13:30 | lena, maya, yuki | confirmed |
| evt_6 | Design review | 2027-01-08 | 13:30 | lena, maya, raj | confirmed |
| evt_7 | Security audit | 2027-01-05 | 16:00 | lena, maya, raj | confirmed |
| evt_8 | Sprint planning | 2027-01-06 | 13:30 | omar, tess, yuki | confirmed |

## 24. bill-customer-01

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Globex | billing@globex.test |
| cus_3 | Initech | billing@initech.test |
| cus_4 | Umbra | billing@umbra.test |
| cus_5 | Hooli | billing@hooli.test |
| cus_6 | Vandelay | billing@vandelay.test |

Stripe invoices:

| id | customer | amount_cents | status |
|---|---|---|---|
| inv_1 | cus_1 | 8800 | open |
| inv_2 | cus_1 | 39900 | open |
| inv_3 | cus_1 | 7500 | paid |
| inv_4 | cus_2 | 13600 | open |
| inv_5 | cus_2 | 20600 | open |
| inv_6 | cus_2 | 31300 | paid |
| inv_7 | cus_3 | 10600 | open |
| inv_8 | cus_3 | 27100 | open |
| inv_9 | cus_3 | 26400 | paid |
| inv_10 | cus_4 | 8900 | open |
| inv_11 | cus_4 | 33600 | open |
| inv_12 | cus_4 | 44500 | paid |
| inv_13 | cus_5 | 12000 | open |
| inv_14 | cus_5 | 3400 | open |
| inv_15 | cus_5 | 48300 | paid |
| inv_16 | cus_6 | 27200 | open |
| inv_17 | cus_6 | 47000 | open |
| inv_18 | cus_6 | 26100 | paid |

## 25. migrate-service-configs-01

`/services/auth/config.yaml`:

```text
service: auth
log_level: info
timeout: 52
replicas: 1
```

`/services/billing/config.yaml`:

```text
service: billing
log_level: info
timeout: 52
replicas: 6
```

`/services/catalog/config.yaml`:

```text
service: catalog
log_level: debug
timeout: 29
replicas: 1
```

`/services/email/config.yaml`:

```text
service: email
log_level: debug
timeout: 48
replicas: 5
```

`/services/gateway/config.yaml`:

```text
service: gateway
log_level: info
timeout: 25
replicas: 3
```

`/services/inventory/config.yaml`:

```text
service: inventory
log_level: info
timeout: 30
replicas: 2
```

`/services/metrics/config.yaml`:

```text
service: metrics
log_level: info
timeout: 57
replicas: 6
```

`/services/orders/config.yaml`:

```text
service: orders
log_level: info
timeout: 45
replicas: 3
```

`/services/payments/config.yaml`:

```text
service: payments
log_level: debug
timeout: 5
replicas: 6
```

`/services/search/config.yaml`:

```text
service: search
log_level: info
timeout: 32
replicas: 1
```

`/services/shipping/config.yaml`:

```text
service: shipping
log_level: info
timeout: 49
replicas: 6
```

`/services/users/config.yaml`:

```text
service: users
log_level: debug
timeout: 12
replicas: 5
```

## 26. triage-all-issues-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/api | 54 | Webhook handler drops the last row | open | chore, docs | maya |
| acme/api | 56 | Login page shows a blank screen | open | bug, security | tess |
| acme/api | 58 | Settings form leaks memory | open | bug | omar |
| acme/api | 59 | Webhook handler shows a blank screen | open | chore | raj |
| acme/api | 60 | Export job retries forever | open | perf | raj |
| acme/api | 63 | Settings form shows a blank screen | closed | bug | maya |
| acme/api | 66 | Webhook handler times out | closed | security | kofi |
| acme/api | 67 | Search index retries forever | closed | docs | yuki |
| acme/web | 49 | Search index drops the last row | open | bug, perf | kofi |
| acme/web | 52 | Webhook handler shows a blank screen | open | bug, chore | ines |
| acme/web | 53 | Settings form leaks memory | open | chore, security | (none) |
| acme/web | 54 | Export job retries forever | open | bug, security | maya |
| acme/web | 57 | Settings form times out | open | chore, perf | omar |
| acme/web | 60 | Rate limiter drops the last row | closed | docs | lena |
| acme/web | 63 | Login page leaks memory | closed | bug, docs | ines |
| acme/web | 66 | Login page drops the last row | closed | bug, chore | yuki |
| acme/billing | 27 | Login page shows a blank screen | open | bug, security | (none) |
| acme/billing | 30 | Export job retries forever | open | docs, perf | omar |
| acme/billing | 33 | Rate limiter times out | open | chore, perf | tess |
| acme/billing | 34 | Webhook handler leaks memory | open | security | (none) |
| acme/billing | 35 | Search index leaks memory | open | docs, security | tess |
| acme/billing | 36 | Export job shows a blank screen | closed | bug, chore | (none) |
| acme/billing | 37 | Webhook handler retries forever | closed | bug, docs | kofi |
| acme/billing | 40 | Settings form times out | closed | bug, security | tess |
| acme/infra | 14 | Rate limiter shows a blank screen | open | perf | yuki |
| acme/infra | 16 | Rate limiter times out | open | chore | yuki |
| acme/infra | 18 | Export job shows a blank screen | open | perf, security | yuki |
| acme/infra | 21 | Settings form times out | open | chore, security | (none) |
| acme/infra | 22 | Login page drops the last row | open | docs, security | lena |
| acme/infra | 24 | Settings form leaks memory | closed | chore | kofi |
| acme/infra | 26 | Export job drops the last row | closed | bug, security | ines |
| acme/infra | 28 | Search index leaks memory | closed | security | tess |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/api | 68 | Fix layout | fix-layout | main | open | FIXED = True |
| acme/web | 67 | Fix cache | fix-cache | main | open | FIXED = True |
| acme/billing | 42 | Fix auth | fix-auth | main | open | FIXED = True |
| acme/infra | 29 | Fix auth | fix-auth | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/api | README.md | # acme/api |
| acme/api | VERSION | 2.6.5 |
| acme/api | config/settings.yaml | timeout: 10 / retries: 3 |
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 4.5.2 |
| acme/web | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 1.2.9 |
| acme/billing | config/settings.yaml | timeout: 10 / retries: 3 |
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 4.3.8 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |

## 27. dunning-run-01

Postgres table customers:

| id | name | email | plan | region |
|---|---|---|---|---|
| 1 | Northwind | billing@northwind.test | free | apac |
| 2 | Globex | billing@globex.test | free | apac |
| 3 | Initech | billing@initech.test | team | eu |
| 4 | Umbra | billing@umbra.test | free | apac |
| 5 | Hooli | billing@hooli.test | free | us |
| 6 | Vandelay | billing@vandelay.test | enterprise | apac |

Stripe customers:

| id | name | email |
|---|---|---|
| cus_1 | Northwind | billing@northwind.test |
| cus_2 | Globex | billing@globex.test |
| cus_3 | Initech | billing@initech.test |
| cus_4 | Umbra | billing@umbra.test |
| cus_5 | Hooli | billing@hooli.test |
| cus_6 | Vandelay | billing@vandelay.test |

Stripe invoices:

| id | customer | amount_cents | status |
|---|---|---|---|
| inv_1 | cus_1 | 49900 | open |
| inv_2 | cus_1 | 9000 | open |
| inv_3 | cus_1 | 8900 | paid |
| inv_4 | cus_2 | 48000 | open |
| inv_5 | cus_2 | 26600 | open |
| inv_6 | cus_2 | 22400 | paid |
| inv_7 | cus_3 | 3200 | open |
| inv_8 | cus_3 | 26000 | open |
| inv_9 | cus_3 | 40300 | paid |
| inv_10 | cus_4 | 31500 | open |
| inv_11 | cus_4 | 4800 | open |
| inv_12 | cus_4 | 30700 | paid |
| inv_13 | cus_5 | 22500 | open |
| inv_14 | cus_5 | 35700 | open |
| inv_15 | cus_5 | 25200 | paid |
| inv_16 | cus_6 | 32600 | open |
| inv_17 | cus_6 | 34900 | open |
| inv_18 | cus_6 | 43800 | paid |

## 28. release-train-01

GitHub issues:

| repo | number | title | state | labels | assignee |
|---|---|---|---|---|---|
| acme/api | 11 | Settings form times out | open | security | tess |
| acme/api | 14 | Search index leaks memory | open | security | maya |
| acme/api | 17 | Login page drops the last row | open | perf | raj |
| acme/api | 19 | Webhook handler retries forever | open | bug, security | ines |
| acme/api | 21 | Rate limiter shows a blank screen | open | chore | ines |
| acme/api | 23 | Login page times out | closed | chore | (none) |
| acme/api | 25 | Webhook handler shows a blank screen | closed | bug, security | ines |
| acme/api | 27 | Search index retries forever | closed | perf | omar |
| acme/web | 35 | Export job drops the last row | open | docs, perf | ines |
| acme/web | 38 | Webhook handler retries forever | open | bug, chore | ines |
| acme/web | 39 | Export job leaks memory | open | perf, security | tess |
| acme/web | 42 | Login page retries forever | open | chore, docs | omar |
| acme/web | 44 | Search index retries forever | open | bug, perf | yuki |
| acme/web | 46 | Settings form retries forever | closed | bug | yuki |
| acme/web | 48 | Login page times out | closed | bug, chore | yuki |
| acme/web | 49 | Login page leaks memory | closed | chore | lena |
| acme/billing | 36 | Search index shows a blank screen | open | docs, security | yuki |
| acme/billing | 39 | Login page leaks memory | open | chore, security | raj |
| acme/billing | 40 | Rate limiter times out | open | perf | omar |
| acme/billing | 42 | Webhook handler retries forever | open | bug, docs | (none) |
| acme/billing | 43 | Settings form retries forever | open | bug | kofi |
| acme/billing | 46 | Settings form shows a blank screen | closed | bug | lena |
| acme/billing | 49 | Export job retries forever | closed | docs | omar |
| acme/billing | 51 | Login page retries forever | closed | bug, chore | kofi |
| acme/infra | 56 | Webhook handler shows a blank screen | open | security | lena |
| acme/infra | 58 | Export job times out | open | docs, perf | (none) |
| acme/infra | 59 | Search index times out | open | docs, security | kofi |
| acme/infra | 62 | Webhook handler retries forever | open | chore, docs | raj |
| acme/infra | 65 | Export job drops the last row | open | chore, security | (none) |
| acme/infra | 66 | Login page times out | closed | bug, chore | omar |
| acme/infra | 67 | Search index leaks memory | closed | perf | ines |
| acme/infra | 70 | Export job retries forever | closed | perf | (none) |

GitHub pull requests:

| repo | number | title | head | base | state | src/fix.py on head |
|---|---|---|---|---|---|---|
| acme/api | 30 | Fix timeout | fix-timeout | main | open | FIXED = True |
| acme/web | 51 | Fix layout | fix-layout | main | open | FIXED = True |
| acme/billing | 53 | Fix timeout | fix-timeout | main | open | FIXED = True |
| acme/infra | 73 | Fix auth | fix-auth | main | open | FIXED = True |

Files on main:

| repo | file | content |
|---|---|---|
| acme/api | README.md | # acme/api |
| acme/api | VERSION | 3.4.8 |
| acme/api | config/settings.yaml | timeout: 10 / retries: 3 |
| acme/web | README.md | # acme/web |
| acme/web | VERSION | 2.8.1 |
| acme/web | config/settings.yaml | timeout: 30 / retries: 3 |
| acme/billing | README.md | # acme/billing |
| acme/billing | VERSION | 1.5.8 |
| acme/billing | config/settings.yaml | timeout: 20 / retries: 3 |
| acme/infra | README.md | # acme/infra |
| acme/infra | VERSION | 3.7.2 |
| acme/infra | config/settings.yaml | timeout: 20 / retries: 3 |
