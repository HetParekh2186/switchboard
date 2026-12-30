# Switchboard + ToolStorm

**Switchboard** is an agent runtime that will let any LLM agent work reliably with 1,000+
tools. **ToolStorm** is the benchmark that measures whether it does.

The benchmark comes first, so every part of the runtime is measured from the day it lands.

| Phase | What | Status |
|---|---|---|
| 1 | ToolStorm core: tools, 200 tasks, verified checkers, load-all baseline | Built; first readings on both suites |
| 2 | Tool router: cards, hybrid retrieval, reranker, co-usage graph | In progress; 95% recall gate met on the core suite, not on the hard one |
| 3 | Exactly-once executor and fault injector | |
| 4 | Multi-agent task board: leases, fencing tokens, verifier | |
| 5 | Context manager, 500+ tasks, three model families | |
| 6 | Dataset, leaderboard, technical report | |

There are no publishable results yet: every reading so far is one seed on 12 to 32 tasks. Details and open work: [docs/roadmap.md](docs/roadmap.md).

## Quickstart

Needs Python 3.12 or later.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

toolstorm stats                  # task and tool counts
toolstorm verify                 # check all 200 core checkers
toolstorm verify --suite hard    # check the 60 hard ones
toolstorm verify --suite hard-dev  # check 60 more, used only to choose router settings
toolstorm verify --suite hard-dev-2  # and another 60 for the same purpose
toolstorm run --model reference  # play the gold solutions through the runner
pytest
```

### Run the load-all baseline

This calls the Claude API and costs money. `--budget-usd` stops the run at a limit
(default $5), and running the same command again picks up where it stopped.

```sh
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
toolstorm run --model claude-opus-5-6 --tools 50 --limit 32 --budget-usd 5
```

Add `--suite hard` for the hard suite. Replies are recorded in `recordings/`, so `--replay` repeats a run without API calls.

### Run an agent with the router

Needs the `router` extra and a trained reranker, both described below. `--setup embedding-only` runs the
plain retrieval baseline. `--model reference` tries it without a language model.

```sh
toolstorm run --setup switchboard --model claude-opus-5-6 --suite hard --tools 1000 --split test --limit 6 --budget-usd 2
```

### Measure the tool router

This runs locally, without a language model. The first run downloads a small embedding model.

```sh
pip install -e ".[dev,router]"
toolstorm recall --suite hard --tools 50 1000
toolstorm recall --suite hard --runs    # tools still missing when a run needs them
```

To add the reranker, train it first. It takes about 25 minutes on a laptop GPU. Without it, `recall`
measures the router alone and says so.

```sh
pip install -e ".[dev,train]"
toolstorm train-reranker
```

`toolstorm/cards/` holds a card for every tool, written by a model. `toolstorm cards` writes the
missing ones, which calls the Claude API and costs money.

`toolstorm recall` reports the dev templates by default. Use `--split test` only to report a finished change,
never to choose settings.

### Use the tools from an MCP client

```sh
claude mcp add toolstorm -- /absolute/path/to/.venv/bin/toolstorm serve --tools 200
```

## How ToolStorm works

- **World.** Seven simulated services (code hosting, chat, files, database, calendar, email,
  payments) hold plain JSON state. No real service is ever contacted.
- **Tools.** 50 real tools, plus look-alikes made from them: the same action on another
  provider, in a sandbox account, as a preview, through a retired API, or under another name.
  Tiers of 50, 200, 500 and 1,000 tools each contain the one below.
- **Tasks.** 80 single-call, 84 chain (3 to 8 calls) and 36 long-horizon (20+ calls) tasks,
  each with a gold sequence.
- **Hard suite.** 60 more tasks (4 to 27 calls) where the agent has to find the rules in a file
  or an inbox, treat items differently by condition, and leave some alone. Its 1,000+ tools don't
  announce what is wrong with them: a tool may run in a sandbox or only check the request unless
  a parameter says otherwise, return the first 3 rows, or do something close to the real thing,
  like saving a draft. Every difference is stated in the description, the parameters or the result.
- **Grading.** A checker looks only at the final state. It claims every change it expects, and
  any change left over (a duplicate, a post nobody asked for, a write to the wrong provider)
  fails the task.
- **Selection and argument accuracy.** A call is credited if it has the same effect as a
  reference step, in any order. Only steps that change something or submit an answer count.
- **Verified checkers.** A task counts only if its checker accepts the reference solution and
  rejects broken ones: each step skipped, sent to a look-alike or the wrong provider, repeated,
  or answered wrongly.

## Layout

```
switchboard/
  router/        picks the tools to show at each step
toolstorm/
  world.py       simulated state and diffs
  tools/         toolkits, look-alikes, MCP server
  tasks/         fixtures, templates, checkers, verification
  recall.py      router recall, without a model
  runner/        agent loop, model clients, metrics, experiment grid
tests/
```

`docker compose up -d` starts PostgreSQL (with pgvector) and Redis for the later phases.
Phase 1 doesn't use them.

## License

MIT
