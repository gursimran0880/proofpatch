"use strict";
{
  const $ = (id) => document.getElementById(id);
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
  const label = (task) => task.task.replace(/^\d+-/, "").replaceAll("-", " ").replace(/^(csv|lru)\b/, (word) => word.toUpperCase());
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const TICK = 250; // One notch of the slider, in milliseconds of replay.
  const SIGNS = { add: "+", del: "-" };
  let run = null, time = 0, speed = 1, playing = false, visible = false, answer = null, wanted = "", before = 0, focus = -1, frame = 0;

  // Redraws only the rows that changed, so a long file stays smooth and text can be selected.
  function fill(list, rows, draw) {
    rows.forEach((row, i) => {
      const key = JSON.stringify(row), old = list.children[i];
      if (old && old.dataset.key === key) return;
      const node = draw(row, i);
      node.dataset.key = key;
      if (old) old.replaceWith(node); else list.append(node);
    });
    while (list.children.length > rows.length) list.lastChild.remove();
  }
  const caret = (on) => (on ? make("i", "caret") : null);

  function ending() {
    const lines = [];
    if (answer !== null) {
      lines.push({ text: `Apply this fix to ${run.name}? Type yes to continue: ${answer}`, tone: "typed" });
      lines.push(answer.trim().toLowerCase() === "yes" ? { text: "Approved. This is a replay, so no files changed on your computer.", tone: "good" }
        : { text: "Not applied. The project stays as it was.", tone: "" });
    }
    if (run.hidden) lines.push(run.hidden.passed ? { text: "Benchmark check: tests the model never saw also pass.", tone: "good" }
      : { text: "Benchmark check: a hidden test still fails, so this run counts as a miss.", tone: "bad" });
    return lines;
  }

  function draw() {
    if (!run) return;
    const view = Replay.look(run, time), finished = view.over || (view.asking && answer !== null);
    const status = finished ? "Finished" : view.status;
    if ($("status").textContent !== status) $("status").textContent = status;
    $("took").textContent = view.took;
    $("pulse").classList.toggle("on", view.active);
    $("score").hidden = !view.score;
    if (view.score) {
      $("score").textContent = `${view.score.passed} passed, ${view.score.failing} failing`;
      $("score").className = view.score.failing ? "score is-bad" : "score";
    }

    const count = $("steps").children.length;
    fill($("steps"), run.steps.slice(0, view.step + 1).map((step, i) => ({ i, now: i === view.step, known: time >= step.known })), ({ i, now, known }) => {
      const step = run.steps[i];
      const button = make("button", `${known && step.bad ? "is-bad" : ""}${step.sub ? "" : " lone"}`, icon(known ? step.icon : "clock"), make("b", "", step.title), make("small", "", known ? step.sub : "Running"));
      button.type = "button";
      if (now) button.setAttribute("aria-current", "step");
      button.addEventListener("click", () => { go(step.at + 1); $("steps").children[Math.min(i, $("steps").children.length - 1)].firstChild.focus(); });
      return make("li", "", button);
    });
    if ($("steps").children.length !== count) $("steps").scrollTop = $("steps").scrollHeight;

    fill($("tabs"), view.tabs.map((file) => ({ file, now: file === view.file })), ({ file, now }) => make("span", now ? "now" : "", file));
    $("empty").hidden = Boolean(view.file);
    const painted = Replay.paint(view.lines);
    fill($("lines"), painted.map((pieces, i) => ({ pieces, mark: view.marks[i] || "", number: view.first + i, caret: i === view.caret })), (row) =>
      make("div", row.mark, make("span", "number", String(row.number)), make("span", "sign", SIGNS[row.mark] || ""),
        make("code", "", ...row.pieces.map(([kind, text]) => make("span", kind, text)), caret(row.caret))));
    if (view.focus !== focus) {
      focus = view.focus;
      const row = $("lines").children[Math.max(0, focus - 1)], box = $("code");
      if (row) {
        const top = row.offsetTop, bottom = top + row.offsetHeight * 2;
        if (bottom > box.scrollTop + box.clientHeight) box.scrollTop = bottom - box.clientHeight;
        else if (top < box.scrollTop) box.scrollTop = Math.max(0, top - row.offsetHeight * 2);
      }
    }

    fill($("terminal-lines"), finished ? [...view.terminal, ...ending()] : view.terminal, (row) =>
      make("div", `${row.tone}${/^([=_]{3}|[.FEsx]+ +\[)/.test(row.text) ? " wide" : ""}`, row.text || " ", caret(row.caret)));
    $("ask").hidden = !(view.asking && answer === null);

    const seconds = `${Math.round(view.seconds)}s of ${Math.round(run.seconds)}s`;
    $("clock").value = seconds;
    $("scrub").value = Math.ceil(time / TICK);
    $("scrub").setAttribute("aria-valuetext", seconds);
    const label = playing ? "Pause" : time >= run.length ? "Play again" : "Play";
    if ($("play").textContent.trim() !== label) $("play").replaceChildren(icon(playing ? "pause" : "play"), make("span", "", label));
  }

  function tick(now) {
    if (!playing) return;
    // A slow or hidden page pauses the replay instead of skipping ahead.
    if (visible) time = Math.min(run.length, time + Math.min(now - before, 250) * speed);
    before = now;
    if (time >= run.length) playing = false;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function play(on) {
    cancelAnimationFrame(frame);
    if (on) { before = performance.now(); frame = requestAnimationFrame(tick); }
    playing = on;
    draw();
  }
  function go(to) {
    time = Math.max(0, Math.min(to, run.length));
    answer = null;
    $("answer").value = "";
    draw();
  }

  async function load(task) {
    play(false);
    wanted = task.file;
    const response = await fetch(`data/${task.file}`);
    if (!response.ok) throw new Error(`could not load ${task.file}`);
    const events = await response.json();
    if (task.file !== wanted) return; // A newer choice was made while this one loaded.
    run = Replay.build(label(task), events);
    $("scrub").max = Math.ceil(run.length / TICK);
    $("question").textContent = `Apply this fix to ${run.name}? Type yes to continue:`;
    $("code").scrollTop = 0;
    focus = -1;
    // Without motion the finished run is shown, and Play still plays it.
    go(calm.matches ? run.length : 0);
    play(!calm.matches);
  }

  function results(set) {
    const misses = set.false_fixes === 1 ? " One fix passed only the visible tests, so it counts as a miss."
      : set.false_fixes ? ` ${set.false_fixes} fixes passed only the visible tests, so they count as misses.` : "";
    $("results-lead").textContent = `${set.solved} of ${set.tasks_run} planted bugs solved. Solved means the hidden checks pass too.${misses}`;
    const missing = set.tasks_total - set.tasks_run;
    $("results-note").textContent = `Choose a project to replay its run. A typical run took ${plural(set.median_steps, "step")} and ${Math.round(set.median_seconds)} seconds with ${set.model.split("/").at(-1)}, free on Groq. ` +
      `${plural(set.tasks_run, "small project")}, one counted attempt each (shared default ran twice, after its hidden check was corrected), at most ${set.max_steps} steps.` +
      (missing ? ` ${plural(missing, "project")} not run yet.` : "");
    $("results-list").replaceChildren(...set.tasks.map((task) => {
      const solved = task.outcome === "solved";
      const row = make("button", solved ? "row" : "row is-bad", icon(solved ? "pass" : "false-fix"),
        make("span", "name", make("b", "", label(task)), solved ? null : `, ${(OUTCOMES[task.outcome] || task.outcome).toLowerCase()}`),
        make("span", "", `${plural(task.steps, "step")}, ${Math.round(task.seconds)}s`));
      row.type = "button";
      row.addEventListener("click", () => { $("run").value = task.file; load(task).catch(failed); $("run").scrollIntoView(); });
      return make("li", "", row);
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
    $("run").addEventListener("change", (event) => load(set.tasks.find((task) => task.file === event.target.value)).catch(failed));
    await load(set.tasks[0]);
  }

  const failed = (error) => {
    run = null;
    for (const id of ["steps", "tabs", "lines"]) $(id).replaceChildren();
    $("status").textContent = "The replay could not be loaded";
    $("took").textContent = "";
    $("score").hidden = $("ask").hidden = true;
    $("terminal-lines").replaceChildren(make("div", "bad", error.message));
  };
  $("play").addEventListener("click", () => {
    if (!run) return;
    if (!playing && time >= run.length) go(0);
    play(!playing);
  });
  $("speed").addEventListener("click", () => { speed = speed === 4 ? 1 : speed * 2; $("speed").textContent = `${speed}x speed`; });
  $("scrub").addEventListener("input", (event) => {
    if (!run) return;
    const to = Number(event.target.value) * TICK; // Read first: pausing redraws the slider.
    play(false);
    go(to);
  });
  $("ask").addEventListener("submit", (event) => { event.preventDefault(); answer = $("answer").value; draw(); $("terminal").focus(); });
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; }, { threshold: 0.25 }).observe($("stage"));
  start().catch(failed);
}
