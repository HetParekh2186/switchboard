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
- [ ] Load-all baseline numbers (needs API access)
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
- [ ] 500+ tasks, and a hand-checked hard split
- [ ] GPT and open-weight model clients
- [ ] Ablations, fault sweep, error analysis

## Phase 6: publish

Gate: an outsider reruns it.

- [ ] Hugging Face dataset, leaderboard, technical report, trace viewer, demo

## Known limits

- **Look-alikes announce themselves.** Each description says what makes the tool different, so
  a careful reader can always tell them apart. If load-all scores well at 1,000 tools, harder
  look-alikes come before the router.
- **Schemas are short.** They average about 100 tokens by a characters / 4 estimate. Many real
  MCP tools are longer, so load-all is cheaper here than in practice.
- **Tasks come from 32 templates.** Instances of one template are alike, so 200 tasks carry less
  information than 200 unrelated ones. Confidence intervals resample tasks, not templates, and
  are too narrow for that reason.
- **Selection accuracy follows one gold order.** An agent that does the same steps in another
  valid order scores lower on it. Task success doesn't have this problem.
