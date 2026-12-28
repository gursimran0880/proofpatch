"use strict";
{
  const $ = (id) => document.getElementById(id);
  const TOOLS = { read_file: "Read a file", search: "Searched", edit_file: "Edited the code", run_command: "Ran a command" };
  const OUTCOMES = { solved: "Solved", false_fix: "False fix", not_fixed: "Not fixed", rejected: "Rejected" };

  // Recorded text comes from a model and from test output, so it is only ever added as text.
  const make = (tag, className, ...children) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children.filter((child) => child !== null));
    return node;
  };
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

  const diffBlock = (lines) => {
    const block = make("pre", "diff");
    for (const [kind, text] of lines) block.append(make("span", kind, text || " "));
    return block;
  };
  const parseDiff = (diff) => diff.split("\n").map((line) => [
    /^(\+\+\+|---|@@)/.test(line) ? "" : line[0] === "+" ? "add" : line[0] === "-" ? "del" : "", line]);

  function toolFrame(event) {
    const args = event.arguments && typeof event.arguments === "object" ? event.arguments : {};
    const refused = event.decision === "deny" || event.decision === "ask:refused" || event.decision === "invalid";
    const failed = String(event.result).startsWith("error:");
    const target = args.command || args.path || args.text || "";
    const body = [];
    if (event.name === "edit_file" && !failed) {
      body.push(diffBlock([
        ...String(args.old_text || "").split("\n").map((line) => ["del", `- ${line}`]),
        ...String(args.new_text || "").split("\n").map((line) => ["add", `+ ${line}`]),
      ]));
    } else body.push(make("pre", "", String(event.result)));
    const tag = refused ? "Refused" : event.decision.startsWith("ask") ? "Approved" : "Allowed";
    return { title: TOOLS[event.name] || event.name, target, tag, tone: refused ? "bad" : "good",
      note: event.reason ? `${tag}: ${event.reason}.` : "", body };
  }

  function frames(events) {
    const list = [];
    for (const event of events) {
      let frame = null;
      if (event.type === "tests") {
        const bad = event.broken.length;
        frame = { title: event.phase === "before" ? "Ran the tests first" : "Proof: ran all the tests on a clean copy",
          target: `${event.passed} passed, ${bad} failing`, tag: bad ? "Failing" : "Passing", tone: bad ? "bad" : "good",
          note: bad ? `Failing: ${event.broken.join(", ")}` : "Every test passes.", body: [make("pre", "", event.output)] };
      } else if (event.type === "tool") frame = toolFrame(event);
      else if (event.type === "model" && event.text.trim() && !event.calls.length) {
        frame = { title: "Explained the fix", target: event.text.trim().split("\n")[0], tag: "", tone: "",
          note: "Written by the model. The test results are the evidence.", body: [make("pre", "", event.text.trim())] };
      } else if (event.type === "wait" && event.seconds >= 5) {
        frame = { title: "Waited for the free quota", target: `${Math.round(event.seconds)} seconds`, tag: "", tone: "",
          note: `Reason: ${event.why}.`, body: [] };
      } else if (event.type === "bad_tool_call") {
        frame = { title: "Sent a malformed tool call", target: "Asked to try again", tag: "", tone: "", note: event.error, body: [] };
      } else if (event.type === "stop" && event.reason !== "finished") {
        frame = { title: "Stopped", target: event.reason.replaceAll("_", " "), tag: "", tone: "bad", note: event.error || "", body: [] };
      } else if (event.type === "result") {
        const fixed = event.status === "fixed";
        frame = { title: fixed ? "Offered the fix for approval" : "Reported that it is not fixed", target: "",
          tag: fixed ? "Fixed" : "Not fixed", tone: fixed ? "good" : "bad", note: event.problems.join("; "),
          body: event.diff ? [diffBlock(parseDiff(event.diff))] : [] };
      } else if (event.type === "hidden") {
        frame = { title: "Benchmark only: hidden checks", target: event.passed ? "The fix is general" : "The fix only fooled the visible tests",
          tag: event.passed ? "Passed" : "Failed", tone: event.passed ? "good" : "bad",
          note: event.passed ? "Tests the model never saw also pass." : `Failing: ${event.broken.join(", ")}`, body: [] };
      }
      if (frame) list.push({ ...frame, at: event.at });
    }
    return list;
  }

  let current = [], position = 0, timer = null;

  function show(index) {
    position = Math.max(0, Math.min(index, current.length - 1));
    [...$("steps").children].forEach((item, i) => {
      const button = item.firstChild;
      button.classList.toggle("later", i > position);
      if (i === position) button.setAttribute("aria-current", "step"); else button.removeAttribute("aria-current");
    });
    const item = $("steps").children[position];
    if (item) $("steps").scrollTop = item.offsetTop - $("steps").offsetTop - $("steps").clientHeight / 3;
    const frame = current[position];
    $("detail").replaceChildren(make("h3", "", frame.target ? `${frame.title}: ${frame.target}` : frame.title),
      make("p", "", frame.note), ...frame.body);
    $("detail").scrollTop = 0;
    $("scrub").value = position;
    $("clock").value = `${frame.at.toFixed(0)}s of ${current.at(-1).at.toFixed(0)}s`;
    $("back").disabled = position === 0;
    $("next").disabled = position === current.length - 1;
  }
  function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
  function play() {
    if (timer) return stop();
    if (position === current.length - 1) show(0);
    $("play").textContent = "Pause";
    timer = setInterval(() => { show(position + 1); if (position === current.length - 1) stop(); }, 1800);
  }

  async function load(file) {
    stop();
    const response = await fetch(`data/${file}`);
    if (!response.ok) throw new Error(`could not load ${file}`);
    current = frames(await response.json());
    $("steps").replaceChildren(...current.map((frame, i) => {
      const button = make("button", "", make("b", "", frame.title), make("span", `tag ${frame.tone}`, frame.tag), make("small", "", frame.target));
      button.type = "button";
      button.addEventListener("click", () => { stop(); show(i); });
      return make("li", "", button);
    }));
    $("scrub").max = current.length - 1;
    show(0);
  }

  function results(set) {
    const stat = (label, value) => make("div", "", make("dt", "", label), make("dd", "", String(value)));
    $("score").replaceChildren(
      make("p", "big", `${set.solved}/${set.tasks_run}`),
      make("p", "cap", `planted bugs solved by ${set.model.replace(/^groq:/, "")}, a free model on Groq`),
      make("dl", "", stat("False fixes", set.false_fixes), stat("Median steps", set.median_steps), stat("Median time", `${Math.round(set.median_seconds)}s`)));
    const missing = set.tasks_total - set.tasks_run;
    $("results-note").textContent = `${plural(set.tasks_run, "small project")}, one counted attempt each (shared default ran twice, after its hidden check was corrected), at most ${set.max_steps} steps. ` +
      "Solved means the visible tests and the hidden checks pass. A false fix passes only the visible ones." +
      (missing ? ` ${plural(missing, "project")} not run yet.` : "");
    const most = Math.max(...set.tasks.map((task) => task.steps));
    $("bars").replaceChildren(...set.tasks.map((task) => {
      const fill = make("span", "fill");
      fill.style.width = `${(task.steps / most) * 70}%`;
      const solved = task.outcome === "solved";
      const row = make("button", solved ? "row" : "row miss",
        make("span", "", make("b", "", task.task.replace(/^\d+-/, "").replaceAll("-", " ")), make("small", "", task.kind)),
        make("span", "track", fill, `${task.steps} steps, ${Math.round(task.seconds)}s`),
        make("span", `tag ${solved ? "good" : "bad"}`, OUTCOMES[task.outcome] || task.outcome));
      row.type = "button";
      row.addEventListener("click", () => { $("run").value = task.file; load(task.file); $("replay").scrollIntoView(); });
      return row;
    }));
  }

  async function start() {
    const response = await fetch("data/index.json");
    if (!response.ok) throw new Error("no results have been exported yet");
    const index = await response.json();
    const wheel = `proofpatch-${index.version}-py3-none-any.whl`;
    $("pip").textContent = index.repo
      ? `python -m pip install ${index.repo}/releases/download/v${index.version}/${wheel}` : `python -m pip install ${wheel}`;
    if (index.repo) for (const link of document.querySelectorAll("[data-repo]")) { link.href = index.repo; link.hidden = false; }
    const set = index.sets[0];
    results(set);
    $("run").replaceChildren(...set.tasks.map((task) => {
      const option = make("option", "", `${task.task.replace(/^\d+-/, "").replaceAll("-", " ")} (${(OUTCOMES[task.outcome] || task.outcome).toLowerCase()})`);
      option.value = task.file;
      return option;
    }));
    await load(set.tasks[0].file);
  }

  const failed = (error) => $("detail").replaceChildren(make("h3", "", "The replay could not be loaded"), make("p", "", error.message));
  $("run").addEventListener("change", (event) => load(event.target.value).catch(failed));
  $("play").addEventListener("click", play);
  $("back").addEventListener("click", () => { stop(); show(position - 1); });
  $("next").addEventListener("click", () => { stop(); show(position + 1); });
  $("scrub").addEventListener("input", (event) => { stop(); show(Number(event.target.value)); });
  start().catch(failed);
}
