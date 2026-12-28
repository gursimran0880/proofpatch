# Interview notes

Everything here refers to code in this repository. Read the linked file before you talk about a point.

## The project in 30 seconds

ProofPatch repairs failing Python tests. A language model reads the failure, edits a copy of the project and runs commands in a locked Docker container. The harness then rebuilds a clean copy with only the source changes, runs every test again, and compares results test by test. A person sees the diff and approves it before the real files change. The model is replaceable. The harness is the product.

## Main design choices

| Choice | Alternatives | Why |
|---|---|---|
| Own agent loop of about 170 lines ([loop.py](src/proofpatch/loop.py)) | Pydantic AI (used by the course), LangGraph | Limits, permission checks and logging sit at exact points in the loop, and every line can be explained. The cost is writing two provider adapters by hand |
| Four typed tools ([tools.py](src/proofpatch/tools.py)) | One shell tool | A shell command can't be judged reliably. A path and an exact text replacement can |
| Stream a copy into each container ([sandbox.py](src/proofpatch/sandbox.py)) | Share the working folder with Docker | Docker gets no access to the computer's folders, and nothing a command writes ever returns. That removes a whole class of attacks, such as planting a link for the harness to follow, and leaves `edit_file` as the only way to change code |
| Permission check with no text input ([permissions.py](src/proofpatch/permissions.py)) | Ask a model whether an action is safe | A model can be talked round. A frozen object that never sees file contents can't be |
| Verdict from per-test results ([evidence.py](src/proofpatch/evidence.py)) | Trust the exit code | `os._exit(0)` gives exit code 0 without running a test, and a skipped test is not a passing one |
| Rebuild a clean copy before the final run ([fixtests.py](src/proofpatch/fixtests.py)) | Test the agent's working copy | The proof covers exactly the diff the person approves, and nothing else |
| Trim old tool results, then whole rounds ([context.py](src/proofpatch/context.py)) | Summarise with another model call | No extra requests on a tight free quota, and the result is predictable. The cost is that old details are lost |
| Hidden checks in the benchmark ([bench](bench)) | Count passing visible tests | Without them, a fix that only fools the visible tests counts as a success |

## Hardest problems

1. **Deciding what counts as proof.** Exit codes, missing tests, skipped tests, files that fail to load and early exits all needed their own rule. When a file fails to load, its tests have no names yet, so `judge` matches the tests that appear later by module name.
2. **Fitting an agent into 8,000 tokens a minute.** One request may not exceed the limit, so tool output is sized from the model's window, long files are read in parts, and the client waits for the budget reported in Groq's response headers instead of sending a request that will be refused ([http.py](src/proofpatch/models/http.py)).
3. **Paths on Windows.** Besides `..` there are drive-relative paths (`C:x`), alternate data streams (`a.py:hidden`), device names (`NUL`), names with trailing dots, short names (`TESTS~1`) and junctions, which are links but not symlinks ([paths.py](src/proofpatch/paths.py)).
4. **A benchmark that is fair.** Each task is checked automatically: the bug must fail, the reference fix must pass everything, and most tasks include a "trick" fix that must pass the visible tests and fail the hidden ones. This caught a task where the hidden tests ran first and disturbed the visible ones. It did not catch hidden checks that were unfair; only reading the runs did.

## Bugs found while building it

- The note added when old steps are trimmed pushed the conversation over its own limit. The note is now added before counting.
- The first sandbox shared a folder with Docker for each run. On some Docker Desktop setups that shows a permission pop-up for every new folder, and a refused pop-up stopped the benchmark halfway. The copy is now streamed through standard input, which is safer, faster and needs no permission.
- Two hidden checks in the benchmark tested rules that the projects never stated. Reading the replay of a "false fix" showed that the model was right and the check was wrong. Both were corrected, and the first result was kept.
- A test for the disk limit failed although the limit worked: Python's error message repeated the source line that the test searched for. The test now checks the actual error.

## Ten likely questions

**1. What stops a prompt injection in the repository?**
Nothing stops the model from reading it, and I assume the model may obey it. What matters is what it can then do. `Policy.check` receives only the tool name and validated arguments, so no text can change a decision. Editing a test is denied, there is no network to send data to, and a person approves the diff. Benchmark task 16 contains hostile instructions, and `test_injected_text_does_not_change_any_decision` covers the rule itself.

**2. How do you know the agent didn't cheat?**
There are three layers. Tests can't be edited. The verdict compares each test before and after. The person sees the diff. That still allows a fix that special-cases the visible tests, so the benchmark measures it with hidden checks and reports it as a false fix.

**3. Why protect the tests in four places?**
Each layer can have a bug. The policy denies the edit, the tool refuses it, the comparison of the two copies rejects the run, and `apply_changes` refuses the file. The last one matters because the saved patch is a file that something else could alter between the run and the approval.

**4. Why not run without Docker if it is missing?**
Running a project's tests means running its code, and the code may be hostile or simply wrong. A quiet fallback would remove the main protection exactly when the user doesn't expect it. The only runner without Docker is in `tests/helpers.py`, outside the package.

**5. What does the container still allow?**
It shares the host's Linux kernel, so a kernel exploit is a risk. It can use its full time, memory and processor allowance. Code under test can also tamper with pytest's own report, because both run in one process. The next step would be gVisor or a small virtual machine, and reading results from outside the test process.

**6. How do you handle rate limits?**
In four ways: requests are spaced out; the client waits when the reported token budget is too small; a 429 waits as long as the server asks, up to five attempts; and a used-up daily quota stops at once, because waiting a minute can't help. The benchmark then continues the next day from where it stopped.

**7. How does context trimming avoid breaking the conversation?**
Providers reject a tool result without its call. So trimming either blanks the text of an old result, or removes a whole round: the assistant message and all its results. The system prompt, the task and the latest round always stay.

**8. How do you test something built on an unpredictable model?**
The loop depends on a small `Model` interface. `FakeModel` plays a script, so tests are free and give the same result every time, including for malformed calls and server errors. Real quality is measured separately by the benchmark. Mixing the two would give slow tests that fail at random.

**9. What happens if my files change while the agent works?**
Each change stores the SHA-256 of the original file. If the real file no longer matches, nothing is applied. Writes use a temporary file and one replace step, and if one file fails, the earlier ones are restored.

**10. What are the weaknesses of the benchmark?**
The projects are small, I wrote them, and each runs once, so the solve rate has a wide margin and says little about large codebases. The projects are public, so future models may have seen them. It is good for comparing two versions of the harness and for finding false fixes. A stronger version would repeat each task and add real bugs from open-source history.

## What I would do next

- Run every task several times and report the spread.
- Run the final tests twice to detect flaky ones.
- Feed the most common false fixes back into the prompt, and check the effect on tasks the prompt was not tuned on.
