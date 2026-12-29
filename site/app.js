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
  const SVG = "http://www.w3.org/2000/svg";
  const icon = (name) => {
    const node = document.createElementNS(SVG, "svg"), use = document.createElementNS(SVG, "use");
    node.setAttribute("class", "icon");
    node.setAttribute("aria-hidden", "true");
    use.setAttribute("href", `icons.svg#${name}`);
    node.append(use);
    return node;
  };
  const ICONS = { read_file: "read", search: "search", edit_file: "edit", run_command: "command" };
  const label = (task) => task.task.replace(/^\d+-/, "").replaceAll("-", " ").replace(/^(csv|lru)\b/, (word) => word.toUpperCase());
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
    return { icon: ICONS[event.name] || "command", title: TOOLS[event.name] || event.name, target, tag, tone: refused ? "bad" : "good",
      note: event.reason ? `${tag}: ${event.reason}.` : "", body };
  }

  function frames(events) {
    const list = [];
    for (const event of events) {
      let frame = null;
      if (event.type === "tests") {
        const bad = event.broken.length;
        frame = { icon: bad ? "fail" : event.phase === "before" ? "pass" : "proof", title: event.phase === "before" ? "Ran the tests first" : "Proof: ran all the tests on a clean copy",
          target: `${event.passed} passed, ${bad} failing`, tag: bad ? "Failing" : "Passing", tone: bad ? "bad" : "good",
          note: bad ? `Failing: ${event.broken.join(", ")}` : "Every test passes.", body: [make("pre", "", event.output)] };
      } else if (event.type === "tool") frame = toolFrame(event);
      else if (event.type === "model" && event.text.trim() && !event.calls.length) {
        frame = { icon: "explain", title: "Explained the fix", target: event.text.trim().split("\n")[0], tag: "", tone: "",
          note: "Written by the model. The test results are the evidence.", body: [make("pre", "", event.text.trim())] };
      } else if (event.type === "wait" && event.seconds >= 5) {
        frame = { icon: "clock", title: "Waited for the free quota", target: `${Math.round(event.seconds)} seconds`, tag: "", tone: "",
          note: `Reason: ${event.why}.`, body: [] };
      } else if (event.type === "bad_tool_call") {
        frame = { icon: "fail", title: "Sent a malformed tool call", target: "Asked to try again", tag: "", tone: "", note: event.error, body: [] };
      } else if (event.type === "stop" && event.reason !== "finished") {
        frame = { icon: "fail", title: "Stopped", target: event.reason.replaceAll("_", " "), tag: "", tone: "bad", note: event.error || "", body: [] };
      } else if (event.type === "result") {
        const fixed = event.status === "fixed";
        frame = { icon: fixed ? "approve" : "fail", title: fixed ? "Offered the fix for approval" : "Reported that it is not fixed", target: "",
          tag: fixed ? "Fixed" : "Not fixed", tone: fixed ? "good" : "bad", note: event.problems.join("; "),
          body: event.diff ? [diffBlock(parseDiff(event.diff))] : [] };
      } else if (event.type === "hidden") {
        frame = { icon: event.passed ? "pass" : "false-fix", title: "Benchmark only: hidden checks", target: event.passed ? "The fix is general" : "The fix only fooled the visible tests",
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
  const playing = (on) => $("play").replaceChildren(icon(on ? "pause" : "play"), make("span", "", on ? "Pause" : "Play"));
  function stop() { clearInterval(timer); timer = null; playing(false); }
  function play() {
    if (timer) return stop();
    if (position === current.length - 1) show(0);
    playing(true);
    timer = setInterval(() => { show(position + 1); if (position === current.length - 1) stop(); }, 1800);
  }

  async function load(file) {
    stop();
    const response = await fetch(`data/${file}`);
    if (!response.ok) throw new Error(`could not load ${file}`);
    current = frames(await response.json());
    $("steps").replaceChildren(...current.map((frame, i) => {
      const button = make("button", `${frame.tone === "bad" ? "is-bad" : ""}${frame.target ? "" : " lone"}`, icon(frame.icon), make("b", "", frame.title), make("span", `tag ${frame.tone}`, frame.tag), make("small", "", frame.target));
      button.type = "button";
      button.addEventListener("click", () => { stop(); show(i); });
      return make("li", "", button);
    }));
    $("scrub").max = current.length - 1;
    show(0);
  }

  function results(set) {
    const pill = (name, value, text, tone = "") => make("li", `pill ${tone}`, make("i", "", icon(name)), make("span", "", make("b", "", String(value)), ` ${text}`));
    $("score").replaceChildren(
      pill("pass", `${set.solved} of ${set.tasks_run}`, "planted bugs solved"),
      pill("false-fix", set.false_fixes, set.false_fixes === 1 ? "false fix" : "false fixes", "bad"),
      pill("clock", `${set.median_steps} steps, ${Math.round(set.median_seconds)}s`, "in a typical run"),
      pill("model", set.model.split("/").at(-1), "free on Groq"));
    const missing = set.tasks_total - set.tasks_run;
    $("results-note").textContent = `${plural(set.tasks_run, "small project")}, one counted attempt each (shared default ran twice, after its hidden check was corrected), at most ${set.max_steps} steps. ` +
      "Solved means the visible tests and the hidden checks pass. A false fix passes only the visible ones." +
      (missing ? ` ${plural(missing, "project")} not run yet.` : "");
    $("tiles").replaceChildren(...set.tasks.map((task) => {
      const solved = task.outcome === "solved";
      const tile = make("button", solved ? "tile" : "tile miss", icon(solved ? "pass" : "false-fix"),
        make("b", "", label(task)), make("span", "cap", task.kind),
        make("span", "tag", `${OUTCOMES[task.outcome] || task.outcome}, ${plural(task.steps, "step")}, ${Math.round(task.seconds)}s`));
      tile.type = "button";
      tile.addEventListener("click", () => { $("run").value = task.file; load(task.file).catch(failed); $("replay").scrollIntoView(); });
      return tile;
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
      const option = make("option", "", `${label(task)} (${(OUTCOMES[task.outcome] || task.outcome).toLowerCase()})`);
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
  for (const button of document.querySelectorAll("[data-copy]")) {
    button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(button.previousElementSibling.textContent); button.textContent = "Copied"; }
      catch { button.textContent = "Select it"; }
      setTimeout(() => { button.textContent = "Copy"; }, 1600);
    });
  }
  start().catch(failed);
}
