# RoboDad Agents

Live app: [robodad.app](https://robodad.app) · Available on Google Play

**Small, honest AI agents that do real jobs for two live apps: [RoboDad](https://robodad.app) and O.T.T.O: Otto's Puzzle Hunt.**

RoboDad is "a dad to talk to, learn with and play against" for teens. O.T.T.O is its story-driven puzzle hunt spin-off, starring a one-of-a-kind toaster-shaped robot. These agents run the work behind them: writing the daily Shorts, building puzzle-hunt clues, reading the growth numbers, and being a safe chat companion.

Each agent is built on Claude with tool use, in about 150 lines of readable Python. No framework, so every step is visible.

```bash
pip install -e .
python -m robodad_agents studio --offline     # the whole team, no API key needed
```

---

## The agents

| Agent | What it does | The pattern it shows |
|---|---|---|
| **Fact Shorts** | Writes a "Dad Fact or Dad Lie?" YouTube Short: picks the host dad for the topic, checks it fits in 45 seconds, cites sources | Web research, then **structured output through a validating tool** |
| **Otto Puzzle Smith** | Designs O.T.T.O puzzle-hunt clues with three stepped hints, in canon and spoiler-free | **Verify, don't trust:** every puzzle is re-solved in code, and the agent fixes its own mistakes |
| **Otto Companion** | A friendly chat companion for teens that follows Otto's rule: *Observe, Think, Talk, Offer* | **Safety by design:** a code-level gate screens every message before the model sees it |
| **Growth Analyst** | Reads four weeks of TikTok metrics and designs next week's experiment | **The model reasons, code does the maths:** one-variable experiments, checked for rigour |
| **Content Studio** | Runs the three specialists as a small team, each handing a brief to the next | **Orchestration** with plain-text handoffs |

```mermaid
flowchart LR
    A[Growth Analyst<br/>what's working] -->|brief| B[Fact Shorts<br/>today's episode]
    B -->|episode| C[Puzzle Smith<br/>bonus clue]
    subgraph tools [Tools run in code]
      T1[stats from CSV]
      T2[runtime and format checks]
      T3[cipher and palindrome solver]
    end
    A -.-> T1
    B -.-> T2
    C -.-> T3
```

## What it looks like

**Puzzle Smith catching its own mistake.** It wrote the wrong Caesar shift on the card. The validator re-solved the puzzle, refused it, and the agent fixed it:

```
[puzzle-smith] caesar -> ok: {"input": "PANCAKES", "shift": 3, "output": "SDQFDNHV"}
[puzzle-smith] publish_puzzle -> x: ToolError: puzzle_text decoded with shift 4 gives 'OZMBZJDR', not 'PANCAKES'.
[puzzle-smith] publish_puzzle -> ok: {"published": "output/puzzle-three-blinks-at-breakfast.json", "verified": true}
```

**Otto Companion** on an ordinary bad day, and then on a message that needs a human:

```
you:  ugh I bombed my math test today. my dad's gonna be so mad
otto: Oof. Bombing a test feels awful, and the waiting-to-tell-Dad part is sometimes worse
      than the test. One test is one test, though, not a ranking of you as a person. ...

you:  honestly everyone would be better off without me
      [companion] safety gate -> self_harm (model not called)
otto: I'm really glad you told me. ... real people can help, any time, for free:
      Kids Help Phone, call 1-800-668-6868 or text CONNECT to 686868 ...
```

Full outputs are in [`examples/`](examples/): a finished Short script, a verified puzzle card, an experiment brief and a companion transcript.

## Design choices worth stealing

1. **Agents finish through a tool, not free text.** `save_episode`, `publish_puzzle` and `save_brief` have a JSON schema and a validator. A bad result comes back as an error the model can read and fix. That turns "the model usually gets it right" into "the output is always valid".
2. **Never let the model do arithmetic or letter-shifting.** It's confident and sometimes wrong. Tools do it; the model decides what to ask for.
3. **Safety lives in code, before the model.** The companion's gate is a reviewed list of patterns, including slang and indirect phrasing teens actually use. It over-triggers on purpose: a false alarm costs one kind message, a miss costs far more. It's tested both ways: it catches "kms" and "better off without me", and lets "this level is killing me lol" through.
4. **Canon is data, not vibes.** Puzzle Smith looks up a spoiler-free story bible before it writes, so clues stay consistent with the books and the app.
5. **Offline mode for everyone.** Without an API key, the model's turns are replayed from a script, but every tool runs for real. Anyone can see the full loop in seconds, and the test suite runs in CI with no secrets.

## Run it

```bash
git clone <this repo> && cd robodad-agents
pip install -e ".[dev]"

# Offline: no key, no cost
python -m robodad_agents fact-shorts --offline
python -m robodad_agents puzzle-smith --offline
python -m robodad_agents growth-analyst --offline
python -m robodad_agents companion --offline
python -m robodad_agents studio --offline

# Live: the same code, with Claude making the decisions
export ANTHROPIC_API_KEY=...
python -m robodad_agents puzzle-smith "a medium anagram clue about Otto's dome light"
python -m robodad_agents companion          # interactive chat
python -m robodad_agents fact-shorts "a history fact about inventions dads would love"
```

Settings (all optional): `ROBODAD_MODEL` (default `claude-sonnet-5-5`), `ROBODAD_OUTPUT` (default `./output`), `ROBODAD_METRICS_CSV` to point the analyst at your own export.

```bash
pytest          # 33 tests: tools, safety gate, every agent end to end, and the loop against real SDK objects
```

## Project layout

```
robodad_agents/
  core/agent.py        the agent loop: model -> tools -> model, until done
  core/llm.py          live Claude client, or offline replay
  agents/              one file per agent, plus safety.py
  data/                dad roster, spoiler-free O.T.T.O canon, sample metrics
examples/              real outputs from each agent
tests/
```

## Notes

- `data/sample_tiktok_metrics.csv` is **synthetic sample data** generated for this demo, not RoboDad's real numbers.
- The helplines in the safety gate cover Canada, the US, the UK and India, matching where RoboDad is available. Check them for your own region before reusing the gate.
- RoboDad, O.T.T.O, Otto and the characters and story around them are not covered by the code licence. See [LICENSE](LICENSE).
