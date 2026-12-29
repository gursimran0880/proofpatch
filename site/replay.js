"use strict";
// Turns one recorded run into a timeline, and works out what is on screen at any moment of it.
// Everything shown depends on the time alone, so playing, pausing and dragging always agree.
const Replay = (() => {
  const TOOLS = {
    read_file: ["read", "Read a file"], search: ["search", "Searched"],
    edit_file: ["edit", "Edited the code"], run_command: ["command", "Ran a command"],
  };
  const LOOKING = 900, DELETING = 600; // Milliseconds an edit shows the old lines, then removes them.
  const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
  const linesOf = (text) => String(text ?? "").replace(/\s+$/, "").split("\n");

  // Keystrokes are uneven, as at a real keyboard: slower after spaces, symbols and new lines.
  function keystrokes(text, pace, longest) {
    const ends = [];
    let sum = 0;
    for (let i = 0; i < text.length; i++) {
      const c = text[i], indent = c === " " && text[i - 1] === " ";
      sum += c === "\n" ? 7 : indent ? 0.12 : /[()[\]{}:,"'#]/.test(c) ? 1.7 : c === " " ? 1.4 : 0.7 + ((i * 7919) % 13) / 18;
      ends.push(sum);
    }
    return { text, ends, typing: Math.min(longest, sum * pace) };
  }
  function typedSoFar({ text, ends, typing }, elapsed) {
    if (elapsed >= typing) return text;
    const goal = (elapsed / typing) * ends.at(-1);
    return text.slice(0, ends.filter((end) => end <= goal).length);
  }

  // Finds the changed lines, so only those are deleted and typed again.
  function change(file, args) {
    const oldText = String(args.old_text ?? ""), newText = String(args.new_text ?? "");
    const known = file ? `${file.lines.join("\n")}\n` : "", found = oldText ? known.indexOf(oldText) : -1;
    const whole = found < 0 ? oldText : known;
    const next = found < 0 ? newText : known.slice(0, found) + newText + known.slice(found + oldText.length);
    const before = whole.replace(/\n$/, "").split("\n"), after = next.replace(/\n$/, "").split("\n");
    const shorter = Math.min(before.length, after.length);
    let top = 0, end = 0;
    while (top < shorter && before[top] === after[top]) top++;
    while (end < shorter - top && before.at(-1 - end) === after.at(-1 - end)) end++;
    return { before, after, top, first: found < 0 ? 1 : file.first, gone: before.length - top - end,
      came: after.slice(top, after.length - end), tail: before.slice(before.length - end) };
  }

  function build(name, events) {
    const parts = [], steps = [], files = {};
    let at = 0, last = 0;
    const step = (icon, title, sub, more) => steps.push({ icon, title, sub, at, known: at, bad: false, ...more });
    const add = (kind, exact, more) => { // Whole milliseconds, so the last part always finishes.
      const length = Math.round(exact);
      parts.push({ kind, at, length, step: Math.max(0, steps.length - 1), ...more });
      at += length;
    };
    const hold = (length) => add("hold", length);
    const print = (lines, tone) => { add("print", 260 + lines.length * 60, { lines, tone }); hold(700); };
    const wait = (label, took, shortest, longest, real) => add("wait", clamp(took * 230, shortest, longest), { label, took, real });
    const command = (text, more) => { const keys = keystrokes(text, 62, 2600); add("command", keys.typing + 400, { ...keys, ...more }); };

    step("command", "Started the repair", name);
    command(`proofpatch fix-tests ${name.replaceAll(" ", "-")}`);
    for (const event of events) {
      const real = event.at, took = Math.max(0, real - last);
      if (event.type === "tests") {
        const bad = event.broken.length, first = event.phase === "before";
        const where = first ? "Running the tests in the sandbox" : "Running every test on a clean copy";
        step(bad ? "fail" : first ? "pass" : "proof", first ? "Ran the tests first" : "Ran all the tests on a clean copy", `${event.passed} passed, ${bad} failing`, { bad: bad > 0 });
        wait(where, took, 700, 1500, real);
        steps.at(-1).known = at;
        add("score", 0, { passed: event.passed, failing: bad });
        print([...(first ? [] : ["All tests, on a clean copy:"]), ...linesOf(event.output)]);
      } else if (event.type === "model") {
        wait("The model is thinking", took, 500, 1500, real);
        const text = linesOf(event.text).map((line) => line.trimEnd()).join("\n");
        if (!event.calls.length) step("explain", "Explained the fix", "Written by the model");
        if (text) { add("say", clamp(text.length * 13, 900, 4200), { text }); hold(900); }
      } else if (event.type === "tool") {
        const args = event.arguments && typeof event.arguments === "object" ? event.arguments : {};
        const refused = ["deny", "ask:refused", "invalid"].includes(event.decision);
        const result = String(event.result), failed = refused || result.startsWith("error:");
        const [icon, title] = TOOLS[event.name] || ["command", event.name];
        const target = String(args.command || args.path || args.text || "");
        step(icon, title, refused ? `Refused: ${target}` : target, { bad: failed });
        if (event.name === "run_command") {
          command(target, { real });
          if (!failed) wait("Running it in the sandbox", took, 500, 1300, real);
          const [exit, ...output] = linesOf(result);
          print(failed ? [refused ? `Refused: ${event.reason}` : exit] : output.length ? output : [exit], failed ? "bad" : "");
        } else if (failed) print([refused ? `Refused: ${event.reason}` : linesOf(result)[0]], "bad");
        else if (event.name === "read_file") {
          const [head, ...lines] = result.split("\n");
          files[target] = { lines, first: Number(/lines (\d+)-/.exec(head)?.[1] || 1) };
          add("open", 350 + lines.length * 45, { file: target, ...files[target], real });
          hold(550);
        } else if (event.name === "edit_file") {
          const edit = change(files[target], args), keys = keystrokes(edit.came.join("\n"), 34, 8500);
          files[target] = { lines: edit.after, first: edit.first };
          add("edit", LOOKING + DELETING + keys.typing + 500, { file: target, ...edit, ...keys, real });
        } else print([`${title}: ${target}`, ...linesOf(result)]);
      } else if (event.type === "wait" && event.seconds >= 5) {
        step("clock", "Waited for the free quota", `${Math.round(event.seconds)} seconds`);
        wait("Waiting for the free quota", event.seconds, 700, 1500, real);
      } else if (event.type === "bad_tool_call") {
        step("fail", "Sent a malformed tool call", "Asked to try again", { bad: true });
        print(linesOf(event.error), "bad");
      } else if (event.type === "stop" && event.reason !== "finished") {
        step("fail", "Stopped", event.reason.replaceAll("_", " "), { bad: true });
        if (event.error) print(linesOf(event.error), "bad");
      } else if (event.type === "result") {
        const fixed = event.status === "fixed";
        step(fixed ? "approve" : "fail", fixed ? "Offered the fix for approval" : "Reported that it is not fixed", fixed ? "Your turn" : "", { bad: !fixed });
        add("result", 400, { fixed, lines: fixed ? ["Fixed: every failing test now passes and nothing else broke"] : ["Not fixed. The project was not changed.", ...event.problems], real });
      }
      if (event.type !== "hidden" && event.type !== "start") last = real;
    }
    return { name, parts, steps, length: at, seconds: last, hidden: events.find((event) => event.type === "hidden") || null };
  }

  const toneOf = (line) => /^(E |FAILED|ERROR|=+ (FAILURES|ERRORS)|_+ ERROR)/.test(line) || /\b\d+ (failed|errors?)\b/.test(line) ? "bad"
    : /^\d+ passed/.test(line) ? "good" : /^([=_]{3}|All tests, on)/.test(line) ? "quiet" : "";

  function look(run, time) {
    const view = { file: "", tabs: [], first: 1, lines: [], marks: {}, caret: -1, focus: 0, terminal: [], status: "Ready", took: "", active: false, score: null, step: 0, seconds: 0, asking: false, over: false };
    const open = (part) => { view.file = part.file; view.first = part.first; if (!view.tabs.includes(part.file)) view.tabs.push(part.file); };
    const print = (text, tone, caret) => view.terminal.push({ text, tone: tone || "", caret: Boolean(caret) });
    for (const part of run.parts) {
      if (part.at > time) break;
      const elapsed = time - part.at, running = elapsed < part.length, share = running ? elapsed / part.length : 1;
      view.step = part.step;
      if (part.real !== undefined) view.seconds = part.real;
      view.active = running && part.kind !== "hold";
      view.caret = -1;
      if (part.kind === "command") {
        print(`$ ${typedSoFar(part, elapsed)}`, "typed", running);
        view.status = "Typing a command"; view.took = "";
      } else if (part.kind === "wait") {
        view.status = part.label; view.took = `${part.took.toFixed(1)}s in the real run`;
        if (running) print(`${part.label} ${".".repeat(1 + (Math.floor(elapsed / 260) % 3))}`, "quiet");
      } else if (part.kind === "score") view.score = part;
      else if (part.kind === "print") {
        for (const line of part.lines.slice(0, Math.ceil(share * part.lines.length))) print(line, part.tone || toneOf(line));
        view.status = "Reading the output"; view.took = "";
      } else if (part.kind === "open") {
        open(part);
        const shown = Math.ceil(share * part.lines.length);
        view.lines = part.lines.slice(0, shown); view.focus = shown;
        view.marks = running && shown ? { [shown - 1]: "now" } : {};
        view.status = `Reading ${part.file}`; view.took = "";
      } else if (part.kind === "edit") {
        open(part);
        view.status = `Editing ${part.file}`; view.took = ""; view.marks = {};
        if (elapsed < LOOKING + DELETING) {
          const left = Math.ceil(part.gone * Math.min(1, 1 - (elapsed - LOOKING) / DELETING));
          view.lines = [...part.before.slice(0, part.top + left), ...part.tail];
          for (let i = 0; i < left; i++) view.marks[part.top + i] = "del";
          view.focus = part.top + left;
        } else {
          const typed = part.came.length ? typedSoFar(part, elapsed - LOOKING - DELETING).split("\n") : [];
          view.lines = [...part.before.slice(0, part.top), ...typed, ...part.tail];
          typed.forEach((_, i) => { view.marks[part.top + i] = "add"; });
          view.focus = part.top + typed.length;
          if (running) view.caret = view.focus - 1;
        }
      } else if (part.kind === "say") {
        const shown = part.text.slice(0, Math.ceil(share * part.text.length)).split("\n");
        print("The model says:", "quiet");
        shown.forEach((line, i) => print(line, "", running && i === shown.length - 1));
        view.status = "Listening to the model"; view.took = "";
      } else if (part.kind === "result") {
        part.lines.forEach((line) => print(line, part.fixed ? "good" : "bad"));
        view.status = part.fixed ? "Waiting for you" : "Finished"; view.took = ""; view.active = false;
        view.asking = part.fixed && !running;
        view.over = !part.fixed && !running;
      }
    }
    return view;
  }

  // Splits Python lines into plain, keyword, string and comment pieces.
  const PIECES = /(#.*$)|("""|"(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?)|\b(def|return|if|elif|else|for|while|in|not|and|or|is|class|from|import|raise|try|except|finally|with|as|yield|lambda|None|True|False|self)\b/g;
  function paint(lines) {
    let quoted = false;
    return lines.map((line) => {
      const quotes = (line.match(/"""/g) || []).length;
      if (quoted || quotes) {
        if (quotes % 2) quoted = !quoted;
        return [["string", line]];
      }
      const pieces = [];
      let from = 0;
      for (const match of line.matchAll(PIECES)) {
        if (match.index > from) pieces.push(["", line.slice(from, match.index)]);
        pieces.push([match[1] ? "comment" : match[2] ? "string" : "word", match[0]]);
        from = match.index + match[0].length;
      }
      if (from < line.length) pieces.push(["", line.slice(from)]);
      return pieces;
    });
  }
  return { build, look, paint };
})();
if (typeof module === "object") module.exports = Replay;
