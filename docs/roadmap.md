# Roadmap

Each phase ends with a gate that ToolStorm measures. A phase that misses its gate gets another
pass before the next one starts.

## Phase 1: ToolStorm core

Gate: every checker verified.

- [x] 50 tools across seven toolkits, and look-alikes up to 1,000+
- [x] 200 tasks with gold sequences and final-state checkers
- [x] Checker verification against reference and broken solutions, in CI
- [x] Load-all runner with record and replay, budget limit and confidence intervals
- [x] Tools served over MCP
- [x] First load-all reading: Opus 5.6 at medium effort, one seed, 32 core tasks
      | Tools | Task success | Prompt tokens per step | Cost |
      |---|---|---|---|
      | 50 | 32/32 | 8,360 | $0.78 |
      | 1,000 | 32/32 | 164,000 | $4.76 |
- [x] Hard suite: 60 tasks and a 1,315-tool catalog of subtle look-alikes, verified
- [x] First load-all reading on the hard suite: medium effort, one seed, 12 tasks (one per
      template)
      | Model | Tools | Task success | Look-alike calls | Cost |
      |---|---|---|---|---|
      | Opus 5.6 | 50 | 12/12 | 0 | $0.74 |
      | Opus 5.6 | 1,000 | 12/12 | 0 | $3.32 |
      | Haiku 5.5 | 50 | 10/12 | 0 | $0.02 |
      | Haiku 5.5 | 1,000 | 9/12 | 67, in 11 of 12 runs | $0.81 |

      All three Haiku failures at 1,000 tools came from tools that use the sandbox by default.
      Its two failures at 50 tools were a wrong assignee and a wrong repo.
- [ ] Full load-all baseline: all tasks, 3 seeds
- [x] Audit of 28 prompts, one per chain, long and hard template: [prompt-audit.md](prompt-audit.md).
      It led to three changes, made after the readings above. Two hard prompts were reworded
      (regional-order-total, hand-over-work), so their recorded runs used the old wording. Email
      checkers now accept required details in the subject as well as the body.
- [ ] GitHub toolkit against a local Gitea, to check that the simulated one behaves alike

## Phase 2: tool router

Gate: Recall@10 of at least 95% at 1,000 tools.

**Met on the core suite (96.3%), not on the hard suite (93.3%).** Latency is within its 100 ms
target: 65 to 84 ms at p95 on a laptop CPU.

- [x] Hybrid retrieval, tool families, lookups, co-usage graph
- [x] Embedding-only baseline
- [x] Separate task split: half of the templates (dev) to choose the settings and build the
      co-usage graph, the other half (test) to report
- [x] First reading on the test templates, measured once with the settings already committed
      (`93b2f3b`). No model calls: the router is given the reference solution's history at each
      step and has to show the next tool among 10.

      | Suite | Tools | Embedding-only | Router | Router, first uses | Router, whole tasks |
      |---|---|---|---|---|---|
      | core | 50 | 94.9% | 98.8% | 96.2% | 91.0% |
      | core | 200 | 72.8% | 97.7% | 92.9% | 83.0% |
      | core | 500 | 58.3% | 96.0% | 87.4% | 70.0% |
      | core | 1,000 | 27.3% | **94.5%** | 82.8% | 59.0% |
      | hard | 50 | 95.6% | 94.2% | 80.0% | 50.0% |
      | hard | 200 | 31.1% | 91.0% | 68.7% | 50.0% |
      | hard | 500 | 26.5% | 89.4% | 63.3% | 50.0% |
      | hard | 1,000 | 21.1% | **89.4%** | 63.3% | 50.0% |

      The first two columns are Recall@10 over all steps. "First uses" counts only steps that need
      a tool the run hasn't used yet. That is the harder and more telling number, because the
      router keeps showing recent tools. "Whole tasks" are those where no step missed its tool.

      Routing a step at 1,000 tools takes 36 ms (core) and 49 ms (hard) at p95 on a laptop CPU,
      within the 100 ms target.
- [x] What each stage adds, at 1,000 tools on the test templates (first uses, core / hard; the
      full router has 82.8% / 63.3%)

      | Removed | Core | Hard |
      |---|---|---|
      | Families | 69.3% | 43.3% |
      | Lookups | 89.5% | 62.7% |
      | Co-usage graph | 80.3% | 63.3% |
      | Searching results | 82.8% | 63.3% |
      | Keeping recent tools | 82.8% | 73.3% |

      Lookups helped on the dev templates and hurt on the core test ones. Keeping recent tools
      costs first uses on the hard suite, but without it recall over all steps falls to 68.2%
      (core) and 82.3% (hard). Searching results made no difference here. These settings
      stay as they are until new dev evidence supports a change: choosing them by this table would
      turn the test templates into dev ones.
- [x] Tool cards written by a model: Haiku 5.5 at low effort, 1,832 tools, $0.34. The model saw
      only published tool definitions. **They don't improve the router, so they are off by default.**
      Recall at 1,000 tools on the dev templates:

      | Suite | Setup | All steps | First uses |
      |---|---|---|---|
      | core | router | 98.0% | 94.0% |
      | core | router + cards | 97.4% | 92.0% |
      | hard | router | 96.2% | 89.3% |
      | hard | router + cards | 95.2% | 86.7% |

      This matches each request against the cards' example requests as well as the tool's own text.
      Adding the examples to keyword search and other weights did no better. The comparison favours
      the router without cards, because its rules were tuned on these templates that way. The cards
      do carry information: with the rules off, on two tasks per dev template, they raise first
      uses from 76% to 82% on core and from 48% to 60% on hard. The rules already cover that gain.
      The test templates were not used, since there was no improvement to confirm.
- [x] Cross-encoder reranker: MiniLM, 6 layers, trained locally on the cards' example requests,
      joined into longer ones. It never saw a benchmark task. On seven providers left out of
      training, its average precision rose from 0.65 to 0.92. It reads each sentence of the
      request next to the 16 best tools and runs on the CPU.

      Second reading on the test templates, measured once with the settings already committed
      (`4c724c8`):

      | Suite | Tools | All steps, before | with reranker | First uses, before | with reranker |
      |---|---|---|---|---|---|
      | core | 50 | 98.8% | 100.0% | 96.2% | 100.0% |
      | core | 200 | 97.7% | 98.9% | 92.9% | 96.6% |
      | core | 500 | 96.0% | 98.1% | 87.4% | 94.1% |
      | core | 1,000 | 94.5% | **96.0%** | 82.8% | 87.4% |
      | hard | 50 | 94.2% | 94.6% | 80.0% | 81.3% |
      | hard | 200 | 91.0% | 91.0% | 68.7% | 68.7% |
      | hard | 500 | 89.4% | 89.4% | 63.3% | 63.3% |
      | hard | 1,000 | 89.4% | **89.4%** | 63.3% | 63.3% |

      On the dev templates at 1,000 tools it raised first uses from 94.0% to 96.4% (core) and from
      89.3% to 91.3% (hard). p95 went from about 30 ms to 138 ms (core) and 115 ms (hard) on a
      laptop CPU. A 2-layer model was faster but no better than having no reranker.
- [x] 12 more hard templates for dev (60 tasks, `--suite hard-dev`). The six dev ones in the hard
      suite were too few to tune on: gains on them didn't carry over to the test ones. The new
      ones are a set of their own, so the hard suite and its readings stay as they are.

      First reading, with the router unchanged since `4c724c8` and the templates committed first
      (`b91878d`). The co-usage graph hasn't seen them either:

      | Tools | All steps | First uses | Whole tasks |
      |---|---|---|---|
      | 50 | 96.1% | 91.0% | 63.3% |
      | 200 | 92.8% | 83.4% | 45.0% |
      | 500 | 91.8% | 81.0% | 25.0% |
      | 1,000 | **92.5%** | 82.8% | 33.3% |

      At 1,000 tools the router without the reranker gets 91.1% / 79.3%, and embedding-only
      24.1% / 19.0%. All 50 misses at 1,000 tools are first uses, from 8 of the 12 templates, and
      45 of them are tools that read or search. In one task per template, the missed tool ranked
      between 11 and 15 in seven of nine cases, and 21 and 31 in the other two: tools for later
      steps and close relatives of tools already shown took the ten places.
- [x] Fill the ten places better. Other versions of a tool the run already uses are left out; after
      a listing, the tool that reads its entries gets a bonus; the best tool of every sentence comes
      before the second best of any; and reading tools get a larger bonus on the first step (0.35,
      was 0.2). The reranker now sees 20 tools instead of 16.

      Recall at 1,000 tools on the dev templates, all steps / first uses:

      | Set | Before | After |
      |---|---|---|
      | core | 98.8% / 96.4% | 99.5% / 98.4% |
      | hard | 96.9% / 91.3% | 97.4% / 92.7% |
      | hard-dev | 92.5% / 82.8% | 97.5% / 94.1% |

      Third reading on the test templates, measured once with the settings already committed
      (`654d83b`):

      | Suite | Tools | All steps, before | now | First uses, before | now | Whole tasks, now |
      |---|---|---|---|---|---|---|
      | core | 50 | 100.0% | 98.8% | 100.0% | 96.2% | 91.0% |
      | core | 200 | 98.9% | 97.9% | 96.6% | 93.3% | 84.0% |
      | core | 500 | 98.1% | 97.5% | 94.1% | 92.0% | 81.0% |
      | core | 1,000 | 96.0% | **96.3%** | 87.4% | 88.2% | 72.0% |
      | hard | 50 | 94.6% | 96.5% | 81.3% | 88.0% | 56.7% |
      | hard | 200 | 91.0% | 93.9% | 68.7% | 78.7% | 60.0% |
      | hard | 500 | 89.4% | 92.3% | 63.3% | 73.3% | 50.0% |
      | hard | 1,000 | 89.4% | **94.2%** | 63.3% | 80.0% | 50.0% |

      The hard suite gains at every size. Core loses up to 1.2 points at 50 to 500 tools, where
      nothing was tuned: the settings were chosen at 1,000 tools only. Dev scores are still higher
      than test ones, most of all on first uses. p95 at 1,000 tools rose from 138 to 162 ms (core)
      and from 115 to 125 ms (hard).
- [x] Routing under 100 ms at p95

      **The times above this point are too low.** Scores were kept from one task to the next, and
      tasks of one template share sentences. `toolstorm recall` now empties the caches before each
      task, as a new request would find them. p95 at 1,000 tools on a laptop CPU, measured that way:

      | Dev set | Before | After | All steps | First uses |
      |---|---|---|---|---|
      | core | 209 ms | **55 ms** | 99.5% | 98.4% |
      | hard | 257 ms | **78 ms** | 97.4% | 92.7% |
      | hard-dev | 394 ms | **80 ms** | 97.5% | 94.1% |

      Recall at 1,000 tools is the same before and after. At 50 to 500 tools it is the same too, with
      two exceptions: hard at 200 tools fell from 98.6% to 97.6% (one template), hard-dev at 50 rose
      from 97.2% to 97.5%. Times vary by 10 to 25% between runs.

      - Each model reads its texts one by one on one thread each, 16 at once, instead of splitting
        a batch between threads. This halved the time. It also stops the rounding of the small model
        from making a pair's score depend on its batch, which is what moved hard at 200 tools.
      - A second small model picks what the reranker reads: 4 or 5 tools per sentence instead of 16.
        It turns a sentence into one vector and compares it with vectors of the tools made in
        advance. Trained like the reranker, on the cards only; average precision on the seven
        left-out providers rose from 0.64 to 0.91. Reading fewer pairs without it cost up to 3
        points on first uses, and using it in place of the reranker cost 6 on the hard set.
      - The request is no longer searched as one long text, only by sentence and clause.

      Fourth reading on the test templates, measured once with the settings already committed
      (`699ba5e`). "Before" is the third reading:

      | Suite | Tools | All steps, before | now | First uses, before | now | Whole tasks, now | p95, now |
      |---|---|---|---|---|---|---|---|
      | core | 50 | 98.8% | 98.8% | 96.2% | 96.2% | 91.0% | 55 ms |
      | core | 200 | 97.9% | 97.9% | 93.3% | 93.3% | 84.0% | 58 ms |
      | core | 500 | 97.5% | 97.5% | 92.0% | 92.0% | 81.0% | 66 ms |
      | core | 1,000 | 96.3% | **96.3%** | 88.2% | 88.2% | 72.0% | **65 ms** |
      | hard | 50 | 96.5% | 96.2% | 88.0% | 86.7% | 50.0% | 68 ms |
      | hard | 200 | 93.9% | 94.8% | 78.7% | 82.0% | 60.0% | 72 ms |
      | hard | 500 | 92.3% | 93.3% | 73.3% | 76.7% | 50.0% | 84 ms |
      | hard | 1,000 | 94.2% | **93.3%** | 80.0% | 76.7% | 50.0% | **84 ms** |

      The speed target is met at every size. Core recall is the same. Hard moved both ways: up 1
      point at 200 and 500 tools, down 0.9 at 1,000, which the dev templates didn't show. With six
      templates, changes of this size can come from one of them. The hard gate is now 1.7 points
      away.
- [x] 12 more hard templates for dev (60 tasks, `--suite hard-dev-2`), since recall on the tuned
      dev sets (97%) no longer predicted the held-out hard score (93%). They cover the 11 real tools
      that no hard dev task needed before, often ask for an effect instead of naming the tool, and
      are a set of their own.

      First reading, with the router unchanged and the templates committed first (`165ac49`):

      | Tools | All steps | First uses | Whole tasks |
      |---|---|---|---|
      | 50 | 92.0% | 84.1% | 58.3% |
      | 200 | 89.6% | 79.2% | 45.0% |
      | 500 | 88.7% | 77.4% | 40.0% |
      | 1,000 | **86.7%** | 73.5% | 38.3% |

      At 1,000 tools the router without the reranker gets 86.2% / 72.4%, and embedding-only
      28.8% / 23.0%. p95 is 91 ms.

      All 75 misses at 1,000 tools are first uses, from 8 of the 12 templates. In 55 of them the
      missed tool ranked between 11 and 17, in the other 20 between 22 and 33. 45 are tools that
      act, such as posting a message, where the first extra set mostly missed tools that read. Of the
      11 newly covered tools only one is ever missed (merging a pull request).
- [ ] Close the gap on `hard-dev-2` without losing recall on the other dev sets

      First try, not adopted. Every other template of `hard-dev-2` was for choosing settings, the
      other six for checking, measured once after the settings were committed (`411ffd7`). All steps
      / first uses, before and after:

      | Tools | Six for choosing | after | Six for checking | after |
      |---|---|---|---|---|
      | 50 | 87.3% / 74.1% | 89.1% / 77.8% | 96.6% / 93.2% | 96.6% / 93.2% |
      | 200 | 87.0% / 73.3% | 90.9% / 81.5% | 92.1% / 84.5% | 89.7% / 79.7% |
      | 500 | 85.5% / 70.4% | 89.1% / 77.8% | 91.7% / 83.8% | 90.3% / 81.1% |
      | 1,000 | 81.9% / 63.0% | **89.1% / 77.8%** | 91.4% / 83.1% | **90.3% / 81.1%** |

      The gain didn't carry over, so the router is unchanged. The losses are a few steps out of 290,
      but no size gained. At 1,000 tools core and hard stayed the same and hard-dev gained 0.3
      points. p95 rose by about 8% on hard and `hard-dev-2`.

      - What `411ffd7` does: it never splits inside quotes, gives a sentence that names no server
        those its line names, and lets the reranker read sentences of over 20 words in pieces.
      - Rejected on the dev sets before that: pushing apart similar tools, a cost for each further
        tool of a server, and a minimum number of places per server. Each cost recall on core, hard
        or hard-dev. Keeping fewer used tools or giving the reranker 25 to 40 tools gained nothing.
      - The six for checking have now been used once. The misses of all 12 had been looked at before
        the split, so they were never fully unseen.
- [x] Count the tools that are really missing in a run (`toolstorm recall --runs`). Recall@10 looks at
      ten tools per step, but in a run every tool shown stays. So this counts, at the first use of
      each tool in the reference solution, whether it was shown at that step or any before, and if
      not, whether `find_tools` finds it. Dev templates, router unchanged, 1,000 tools:

      | Set | First uses in the ten | On hand in a run | Runs with all on hand | Missing | Look-alike shown | Tools shown per run |
      |---|---|---|---|---|---|---|
      | core | 98.4% | 98.4% | 96.0% | 4 of 251 | 4 | 12.2 |
      | hard | 92.7% | 96.0% | 80.0% | 6 of 150 | 0 | 16.2 |
      | hard-dev | 94.1% | 94.8% | 75.0% | 15 of 290 | 10 | 15.3 |
      | hard-dev-2 | 73.5% | **81.6%** | **46.7%** | 52 of 283 | 12 | 15.9 |

      One search finds all 77 missing tools if it names the service and the action ("github update
      issue"), and 57 of them if it names the action only. The other 20 are on
      a service that only a page read during the run names: a search that names no service covers
      those in the request, not those in the instructions found since. In 26 cases a look-alike on
      the same service was on show, such as `slack_notify_user` without `slack_post_message`.

      So keeping tools closes only part of the gap on `hard-dev-2`, and the rest depends on the
      model: whether it searches, makes do with a look-alike, or gives up. No free measurement can
      show that. Sets differ in how much they were tuned on; `hard-dev-2` is the only untuned one.
- [x] Let `find_tools` also search the services named in instructions found during the run. A search
      by action alone now finds all 77 missing tools above, up from 57. Nothing else in the table
      changed. A task that names no service is still searched on all of them.
- [x] What a model does when a tool is missing: Haiku 5.5, medium effort, one seed, all 60
      `hard-dev-2` tasks at 1,000 tools (code at `a9d3b24`, $0.10). 47 of 60 tasks done (78%, 95%
      interval 68 to 88%), 4,190 tokens per step, 16 tools shown and 0.67 searches per run.

      | Tools of the reference solution | Runs | Done |
      |---|---|---|
      | the router offered all of them | 23 | 23 |
      | Haiku found the rest with `find_tools` | 25 | 19 |
      | at least one was never shown | 12 | 5 |

      Of the 62 tools that the router hadn't offered first, Haiku found 49 by searching, did as
      well without 5 (it wrote the whole file instead of appending), and never got 8.

      The 13 failures, read one by one:
      - 4 `free-up-a-day`: used `slack_schedule_message`, which was on show, and didn't search for
        `slack_post_message`. The fifth run of this template searched and succeeded.
      - 2 `let-a-customer-go`: one searched for updating rows only, wasn't offered the tool that
        reads them, and stopped. The other never looked up the Stripe customer and used the
        customer's Postgres number, so it missed a refund.
      - 2 `let-a-customer-go`: the email lacks the words "account closed" that the page asks for.
        One of them guessed the Stripe customer as well.
      - 5 `pass-on-alerts`, with all tools on hand: Haiku kept "URGENT:" in the issue titles. The
        task doesn't say whether that is part of the alert's text, so the wording is at fault. One
        of them also changed the brackets.

      So 6 of 13 failures come from a missing tool. There is no load-all run on these tasks yet, so
      this says nothing about the target of staying within 5 points of the 50-tool score.
- [x] Say in `pass-on-alerts` that "URGENT" isn't part of the text, and run it again: 4 of 5 done,
      up from 0. The fifth moved the area to the front, "[emails] Queue keeps growing".
- [x] Compare with load-all and 50 tools on `hard-dev-2`. Haiku 5.5, medium effort, one seed, 60
      tasks (new runs at `ece8e69`, $0.10; the other 55 router runs are those above):

      | Setup | Tools | Tasks done | Without the exact words | Tokens per step | Cost per run |
      |---|---|---|---|---|---|
      | load-all | 50 | 55 (91.7%) | 60 (100%) | 9,110 | $0.0015 |
      | switchboard | 1,000 | 51 (85.0%) | 53 (88.3%) | 4,150 | $0.0016 |

      The gap is 6.7 points, and the target is 5. It is really wider. All five load-all failures are
      `let-a-customer-go` runs that did everything right but wrote "your account has been closed"
      where the page asks for the words "account closed". That hides two runs where the router's
      missing tools did harm. "Without the exact words" counts the runs that failed only on this
      phrase as done, and there the gap is 11.7 points: 4 runs scheduled a Slack message instead of
      posting it, 2 lacked tools for `let-a-customer-go`, and 1 is the `pass-on-alerts` run above.

      Resampling the 12 templates puts the 6.7 points anywhere from 22 behind to 3 ahead, so one
      seed doesn't settle the size of the gap.
- [x] Let `let-a-customer-go` accept "your account has been closed". The recorded Haiku runs scored
      again: load-all with 50 tools 60 of 60, the router as it was then 53 of 60. So the gap to
      close is **11.7 points**, not 6.7.
- [x] Show the plain counterpart of a tool next to it, such as `slack_post_message` next to
      `slack_schedule_message`: a tool on the same server whose name ends in the same word and that
      needs the same parameters but offers fewer. That gives 31 of 1,000 tools a counterpart.
      Dev templates, 1,000 tools, without and with it:

      | Set | Recall@10 | First uses in the ten | On hand in a run | Runs with all on hand |
      |---|---|---|---|---|
      | core | 99.5% (same) | 98.4% (same) | 98.4% (same) | 96.0% (same) |
      | hard | 97.4% (same) | 92.7% (same) | 96.0% (same) | 80.0% (same) |
      | hard-dev | 97.5% (same) | 94.1% (same) | 94.8% (same) | 75.0% (same) |
      | hard-dev-2 | 87.6 → 88.7% | 75.3 → 77.4% | 81.6 → 83.4% | 46.7 → 55.0% |

      The whole gain is one template, `free-up-a-day`, whose failures suggested the rule. So this
      shows that it does no harm, not that it helps on new tasks. No model has run with it yet.
      It adds no time that can be measured, but p95 on `hard-dev-2` was 136 to 169 ms on this day,
      with and without it. Before it was 91 to 111 ms, on the same laptop.
- [x] Run Haiku with the counterparts (code at `5a385d6`, same 60 tasks and settings, $0.10):

      | Setup | Tools | Tasks done | Tokens per step |
      |---|---|---|---|
      | load-all | 50 | 60 (100%) | 9,110 |
      | switchboard, before | 1,000 | 53 (88.3%) | 4,150 |
      | switchboard, with counterparts | 1,000 | 57 (95.0%) | 4,150 |

      All five `free-up-a-day` runs now post the message, up from one. `pass-on-alerts` gained one
      run and `let-a-customer-go` lost one; the rule touches neither, so that is chance. The gap is
      5.0 points, right at the target, but on tasks that the rule was made from and with one seed.
      That doesn't count as meeting the target: it takes new templates.

      The three failures are all `let-a-customer-go`. `stripe_get_customer` was never shown, and
      Haiku didn't search for it. In two runs it took the customer's Postgres number for the Stripe
      ID and refunded another customer's payment. In the third it had no tool to read rows and gave
      up halfway.
- [ ] Show the tool that looks up an ID next to a tool that needs one, such as `stripe_get_customer`
      next to `stripe_list_payments`, if nothing shown so far can
- [ ] Measure the result on new hard templates, written before looking at any router output
- [ ] Measure p95 again on a quiet machine: the target is under 100 ms
- [x] `find_tools` fallback, and the router in the benchmark's runner (`toolstorm run --setup
      switchboard`, or `embedding-only`). The first request lists the router's ten tools and
      `find_tools`; tools picked later are appended in a system message and stay until the end of
      the run. Changing the `tools` list instead would make Claude Opus 5.6 reject its own earlier
      thinking and restart the prompt cache. So an agent sees more than ten tools in a long run,
      and the recall numbers above, which count ten per step, are a lower bound for it.

      Free check with the scripted reference agent at 1,000 tools, dev templates only:

      | Set | Tasks done | Tools shown per run | Searches per run | Tokens per step | with load-all |
      |---|---|---|---|---|---|
      | core | 100 of 100 | 12.9 | 0.04 | ~2,000 | ~106,000 |
      | hard | 30 of 30 | 15.6 | 0.20 | ~2,800 | ~108,000 |
      | hard-dev | 60 of 60 | 14.3 | 0.27 | ~2,500 | ~108,000 |

      This shows that the parts work together, not how a model does. The reference agent knows
      which tool it needs and searches in the words of that tool's description. Tokens are
      characters / 4 and leave out a model's own text and thinking. Embedding-only, which has no
      `find_tools`, finishes 0 of 30 hard tasks.
- [ ] Hold out whole toolkits
- [x] First runs with a model: Haiku 5.5, medium effort, one seed, the 30 hard test tasks (code at
      `6be27a5`, $1.93 for all four rows)

      | Setup | Tools | Task success | Wrong-tool calls per run | Tokens per step | Cost per run |
      |---|---|---|---|---|---|
      | load-all | 50 | 26 of 30 (87%) | 0 | 9,560 | $0.0021 |
      | load-all | 1,000 | 19 of 30 (63%) | 6.4 | 169,000 | $0.0596 |
      | embedding-only | 1,000 | 0 of 30 | 0.3 | 2,470 | $0.0006 |
      | Switchboard | 1,000 | **27 of 30 (90%)** | 0.2 | 4,350 | $0.0020 |

      Tokens per step are 97% below load-all (target: 90%). Runs saw 14.3 tools on average and
      searched 0.37 times. Success is level with the 50-tool score, but 30 tasks can't prove the
      target of within 5 points: the 95% interval of the difference is -7 to +13 points. Against
      load-all at 1,000 tools the lead is 27 points, with an interval of +7 to +47 if tasks are
      resampled and -3 to +60 if the six templates are. Five of the eight tasks it is ahead by
      come from one template, so more should be run before this is published. Haiku's price is five times higher
      above 100,000 prompt tokens, which widens the cost gap.
- [ ] The same with more templates, three seeds and Opus 5.6

## Phase 3: executor and faults

Gate: zero duplicate side effects at 30% response loss.

- [ ] Outbox ledger, retry rules by tool class, reconcile, policy gate
- [ ] Seeded fault injector

## Phase 4: multi-agent

Gate: zero stale overwrites.

- [ ] Task board, leases, fencing tokens, planner, verifier
- [ ] Multi-agent task tier

## Phase 5: scale

Gate: all metrics over 3 seeds.

- [ ] Context manager
- [ ] 500+ tasks, and a hand check of the hard suite
- [ ] GPT and open-weight model clients
- [ ] Ablations, fault sweep, error analysis

## Phase 6: publish

Gate: an outsider reruns it.

- [ ] Hugging Face dataset, leaderboard, technical report, trace viewer, demo

## Known limits

- **The core suite is too easy to test accuracy.** Its look-alikes announce themselves, and Opus
  5.6 made no mistakes on it at 50 or 1,000 tools. Use it for cost, and as a regression test.
- **The hard suite has had one small reading.** Its rules were fixed before that run and haven't
  changed since. If they do, say so next to the numbers. Twelve tasks can't show whether 10/12
  and 9/12 differ.
- **Sandbox reads are harmless.** The sandbox starts with the same data as the live account, so a
  run that only reads from it can still pass. Real sandboxes hold other data.
- **Look-alikes on other providers are easy to rule out**, because every prompt names the
  provider. In the hard suite 263 of 1,315 tools are on the real providers.
- **Tasks come from 32 core and 12 hard templates.** Instances of one template are alike, so they carry less
  information than unrelated tasks would. Confidence intervals resample tasks, not templates, and
  are too narrow for that reason.
- **Router scores depend on few templates.** Each half has 16 core and 6 hard ones, so a single
  template moves the hard score by several points. The 24 extra hard ones help to choose settings,
  but the reported hard score still rests on 6.
- **The extra hard templates have had no hand check and no run with a model.** Their checkers are
  verified like all others. The same author wrote them and the router, before measuring.
- **The test templates have been used four times** for recall, once per router version, and once
  for runs with a model. Each further use makes them a little less of a surprise.
- **The trained reranker is not in git** (two models, 23 MB each). `toolstorm train-reranker` makes a new one, which
  may differ slightly from the one measured here.
- **The runs with Haiku used the router before its speed-up.** It now shows a slightly different
  set of tools at some steps, so the Switchboard recordings only replay with the older code.
- **Router recall assumes a perfect run so far.** It follows the reference solution, and a real
  agent may take another valid route or ask for a tool again.
- **The router's rules were written on the dev templates of this benchmark**, whose tools share a
  naming style. Real MCP servers will be messier.
- **Selection and argument accuracy ignore reads.** A wrong lookup shows up in task success and in
  the count of look-alike calls, not in these two.
