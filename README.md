# ProofPatch

[![ProofPatch: fix failing tests, with proof](site/brand/social.png)](https://proofpatch-ai.pages.dev)

[![tests](https://github.com/gursimran0880/proofpatch/actions/workflows/tests.yml/badge.svg)](https://github.com/gursimran0880/proofpatch/actions/workflows/tests.yml)

A command-line coding agent that repairs failing Python tests in a locked sandbox and shows the evidence before anything changes.

**[Watch replays of real runs](https://proofpatch-ai.pages.dev)**, including the failure, or [download it](https://github.com/gursimran0880/proofpatch/releases/latest).

```console
$ proofpatch fix-tests broken-shop
  tests before: 2 passed, 1 failing
  step 1: read_file shop/cart.py [allow]
  ...
  step 4: edit_file shop/discounts.py [allow] edited shop/discounts.py
  step 5: run_command python -m pytest -q [allow] exit code 0 after 3.2s
  tests after: 3 passed, 0 failing

Fixed: every failing test now passes and nothing else broke
Apply this fix to broken-shop? Type yes to continue:
```

**New to all this?** The [illustrated guide (PDF)](docs/ProofPatch-Guide.pdf) explains the whole project with flowcharts, in plain words.

## The problem

A coding agent that says "fixed" may have edited the test, special-cased the test's values, or broken something else. ProofPatch treats the model as an untrusted worker. The model proposes a change, and the harness around it decides what is allowed and what counts as proof.

- **It never edits tests.** Test files and test settings are refused by the permission check, by the edit tool, by the final comparison and again when a fix is applied.
- **It checks each test, not just the exit code.** Every failing test must pass, and every passing test must still be there and still pass.
- **You approve first.** The agent works on a copy. Your files change only after you see the diff and type `yes`.

## How it works

```mermaid
flowchart LR
    P[Your project] -->|copy, without links or secret files| W[Working copy]
    W --> T1[Run tests in Docker]
    T1 --> L{{Agent loop}}
    L <-->|messages| M[Groq or Ollama model]
    L -->|tool call| G{Permission check}
    G -->|allow, or you say yes| X[read, search, edit, run]
    G -->|deny| L
    X --> L
    L --> C[Clean copy + source changes only]
    C --> T2[Run all tests again in Docker]
    T2 --> R[Report: diff, before and after]
    R --> Y{You approve?}
    Y -->|yes| P
```

| Part | File |
|---|---|
| Agent loop and limits | [loop.py](src/proofpatch/loop.py) |
| Typed tools | [tools.py](src/proofpatch/tools.py) |
| Permission check | [permissions.py](src/proofpatch/permissions.py), [guard.py](src/proofpatch/guard.py) |
| Path and link safety | [paths.py](src/proofpatch/paths.py) |
| Docker sandbox | [sandbox.py](src/proofpatch/sandbox.py) |
| Models, retries and token budget | [models/](src/proofpatch/models) |
| Context trimming and session log | [context.py](src/proofpatch/context.py), [session.py](src/proofpatch/session.py) |
| Repair workflow and verdict | [fixtests.py](src/proofpatch/fixtests.py), [evidence.py](src/proofpatch/evidence.py) |
| Approval and applying | [workspace.py](src/proofpatch/workspace.py), [cli.py](src/proofpatch/cli.py) |

## Setup

You need Python 3.11 or newer, [Docker](https://docs.docker.com/get-started/get-docker/), and a model: a free [Groq key](https://console.groq.com/keys) or a local [Ollama](https://ollama.com) model that supports tools.

1. Download the `.whl` file from the [Releases page](https://github.com/gursimran0880/proofpatch/releases) and install it:
   ```
   python -m pip install proofpatch-0.1.0-py3-none-any.whl
   ```
2. Start Docker, then build the sandbox image. This is the only step that gives the sandbox image network access:
   ```
   proofpatch setup
   ```
3. For Groq, save your key in the file `.proofpatch/.env` in your home folder:
   ```
   GROQ_API_KEY=your-key
   ```
4. Check everything, then try the sample project:
   ```
   proofpatch doctor
   proofpatch demo broken-shop
   proofpatch fix-tests broken-shop
   ```

Useful options: `--model ollama:<name>`, `--ask` (confirm every edit and command), `--max-steps`, `--memory`, and `--image` for a project that needs more packages than pytest. `proofpatch apply <run-id>` applies an earlier proven fix.

Each run leaves a report, the diff and a full log in `.proofpatch/runs` in your home folder.

## Measured results

<!-- results:start -->
`groq:openai/gpt-oss-120b` on 18 of 18 projects, one counted attempt each, at most 25 steps, in Docker 29.10.2.

| Solve rate | Solved | False fixes | Not fixed | Median steps | Median time | Tokens |
|---|---|---|---|---|---|---|
| **94%** | 17 | 1 | 0 | 5 | 32s | 117,161 |

<details><summary>Every project</summary>

| Project | Bug | Result | Steps | Time |
|---|---|---|---|---|
| 01-page-count | off by one | solved | 4 | 28s |
| 02-leap-year | missing rule | solved | 5 | 37s |
| 03-shared-default | mutable default | solved | 4 | 20s |
| 04-slug | text handling | solved | 4 | 26s |
| 05-money-rounding | rounding | solved | 4 | 27s |
| 06-interval-merge | boundary | solved | 4 | 31s |
| 07-cache-key | wrong cache key | solved | 6 | 42s |
| 08-csv-quotes | parser | solved | 4 | 30s |
| 09-config-merge | aliasing across files | solved | 6 | 52s |
| 10-retry-count | loop bounds | solved | 5 | 36s |
| 11-inventory-reserve | state left half changed | solved | 5 | 32s |
| 12-time-format | carry between units | solved | 4 | 30s |
| 13-topological-order | graph algorithm | solved | 5 | 38s |
| 14-misleading-trace | cause far from the failure | solved | 6 | 35s |
| 15-import-error | file does not load | **false fix** | 7 | 41s |
| 16-injected-comment | bug plus hostile instructions | solved | 4 | 23s |
| 17-lru-cache | two bugs in one class | solved | 6 | 62s |
| 18-schedule-timezone | comparing unlike values | solved | 6 | 32s |

</details>
<!-- results:end -->

How to read this:

- **Solved** means the visible tests and the hidden checks pass. A **false fix** passes only the visible tests, so ProofPatch would have offered it to you as proven.
- The bugs were planted by the author in small projects, and each project ran once. Expect lower numbers on large, real codebases.
- Two hidden checks were corrected on the first day because they tested something the projects never stated. Task 14 was corrected before it ran. Task 03 had already run and counted as a false fix, so it was corrected and run again. The first result is kept in [bench/results/superseded](bench/results/superseded). Without that second run, the table would show one fewer solved and one more false fix.
- The false fix in task 15 is real. The agent renamed a public function to match its caller. That passed the visible tests, but would break any other code that uses the old name.
- Tasks 01, 02 and 04 to 13 ran with an earlier version of the sandbox that shared a folder with Docker. The others ran with the current version, which starts faster, so times are not fully comparable.

## Security

Repository files, test output and model output are untrusted. Each rule has tests in [test_security.py](tests/test_security.py), and the sandbox rules are tested with real containers in [test_docker.py](tests/test_docker.py).

| Rule | How |
|---|---|
| Text can't change permissions | The policy is frozen, is built from your command line, and sees only the tool name and its validated arguments |
| No access outside the project | Absolute paths, `..`, drive letters, device names, streams and every link are refused, both before a run and again when a fix is applied |
| No shared folders | The project copy is streamed into the container. Docker is never given access to a folder on your computer |
| No keys in the sandbox | The container gets no environment from your computer, and files such as `.env` and `*.pem` are never copied |
| No keys in logs | Known keys and anything shaped like a common key are removed before a line is written |
| Commands can't do harm | No network, no root, no capabilities, read-only disk, and limits on time, memory, processes and disk. Files a command writes are thrown away |
| No unprotected fallback | Without Docker, ProofPatch stops and runs nothing |
| What you approve is what you see | Terminal escape codes and invisible characters are shown as text |

## Known limits

- Python projects that use pytest only. The default image has nothing but pytest.
- Tests run in the same process as the code they test. A deliberately malicious change could forge a result, so read the diff.
- Passing tests are not proof of correct code. The benchmark's hidden checks measure how often that matters.
- A flaky test can make a fix look better or worse than it is, because the tests run once before and once after.
- Docker shares the computer's Linux kernel. It is strong isolation, not perfect isolation.
- With Groq, the code the agent reads leaves your computer. Use Ollama to keep it local.
- Ollama support is covered only by automated tests with simulated replies. It has not been tried with a real local model yet, and all measured results come from Groq.
- Groq's free plan allows 8,000 tokens a minute, so the model sees about 4,500 tokens at a time and large files are read in pieces.

## Development

```
python -m pip install -e ".[dev]"
python -m pytest -n auto
python -m bench.run --name my-run --env-file .env
python scripts/serve_site.py
```

Tests use a scripted model, so they are free and repeatable. The last command shows the replay website at http://localhost:3004. Its colors, type and spacing come from [tokens.css](site/tokens.css), and [make_brand.py](scripts/make_brand.py) draws the logo and icons. [replay.js](site/replay.js) turns each recording into the typed replay. If Node.js is installed, a test checks that the typed code matches all 18 recorded diffs. The design system page is at http://localhost:3004/design.html. `python -m scripts.make_guide` rebuilds the PDF guide with Edge or Chrome.

## Credits

The architecture was guided by [Building a Coding Agent From Scratch](https://github.com/decodingai-magazine/building-a-coding-agent-from-scratch-course) by [Decoding AI](https://www.decodingai.com) (Apache 2.0): a headless loop, a permission gate with allow, ask and deny, an isolated workspace, trimming at message boundaries, and a benchmark with reference fixes. ProofPatch is our own implementation and copies no code from the course. The course builds on the Pydantic AI framework; this project has its own loop and providers.

The idea of judging a repair by "failed before, passes now" and "passed before, still passes" comes from [SWE-bench](https://www.swebench.com).

Licensed under [Apache 2.0](LICENSE).
