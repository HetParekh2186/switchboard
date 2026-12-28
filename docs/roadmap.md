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
- [ ] Load-all on the hard suite
- [ ] Full load-all baseline: all tasks, 3 seeds
- [ ] Hand audit of a sample of prompts. Verification proves that a checker agrees with its gold
      sequence. It can't show that the prompt asks for the same thing.
- [ ] GitHub toolkit against a local Gitea, to check that the simulated one behaves alike

## Phase 2: tool router

Gate: Recall@10 of at least 95% at 1,000 tools.

- [ ] Tool cards, hybrid retrieval, reranker, co-usage graph
- [ ] Embedding-only baseline
- [ ] Hold out whole toolkits, and train the co-usage graph on a separate task split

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
- **The hard suite is untested on any model.** Its rules were fixed before the first run. If they
  change after a run, say so next to the numbers.
- **Look-alikes on other providers are easy to rule out**, because every prompt names the
  provider. In the hard suite 263 of 1,315 tools are on the real providers.
- **Tasks come from 32 core and 12 hard templates.** Instances of one template are alike, so they carry less
  information than unrelated tasks would. Confidence intervals resample tasks, not templates, and
  are too narrow for that reason.
- **Selection and argument accuracy ignore reads.** A wrong lookup shows up in task success and in
  the count of look-alike calls, not in these two.
