"use strict";
// Run by tests/test_site.py: replays every recorded run and compares the typed code with the recorded diff.
const assert = require("node:assert");
const fs = require("node:fs");
const { build, look, paint } = require("../site/replay.js");

const icons = fs.readFileSync("site/icons.svg", "utf-8");
const linesAt = (run, time) => look(run, time).terminal.map((row) => row.text);
const folder = "site/data";
const files = fs.readdirSync(folder).filter((name) => name !== "index.json");
for (const file of files) {
  const events = JSON.parse(fs.readFileSync(`${folder}/${file}`, "utf-8"));
  const run = build(file.replace(/^.*--\d+-|\.json$/g, "").replaceAll("-", " "), events);
  assert(Number.isInteger(run.length), `${file}: rounding could hide the last step`);
  assert(run.length < 60000, `${file}: too long to watch`);
  for (const step of run.steps) assert(icons.includes(`id="${step.icon}"`), `${file}: no icon ${step.icon}`);

  // At every moment, the editor and terminal hold only recorded text.
  for (let time = 0; time <= run.length; time += 101) {
    const view = look(run, time);
    assert.deepStrictEqual(paint(view.lines).map((row) => row.map(([, text]) => text).join("")), view.lines, file);
  }
  const written = {};
  for (const part of run.parts) if (part.kind === "open") written[part.file] = part.lines; else if (part.kind === "edit") written[part.file] = part.after;
  const last = run.parts.filter((part) => part.kind === "edit").at(-1);
  assert.deepStrictEqual(look(run, last.at + last.length).lines, last.after, file);

  // Each hunk of the recorded diff must match the finished file at its own line numbers.
  let path = "", number = 0, checked = 0;
  for (const line of events.find((event) => event.type === "result").diff.split("\n")) {
    if (line.startsWith("+++ b/")) path = line.slice(6);
    else if (line.startsWith("@@")) number = Number(/\+(\d+)/.exec(line)[1]);
    else if (/^[+ ]/.test(line)) { assert.strictEqual(written[path][number - 1], line.slice(1), `${file} ${path}:${number}`); number++; checked++; }
  }
  assert(checked > 0, file);
  const end = look(run, run.length);
  assert(end.asking && end.score.failing === 0 && end.step === run.steps.length - 1, file);
}

// Cases that the published runs do not contain.
const start = { type: "tests", at: 1, phase: "before", passed: 0, broken: ["t"], output: "1 failed" };
const tool = (name, args, result, decision = "allow") => ({ type: "tool", at: 2, name, arguments: args, result, decision, reason: "why" });
const odd = build("odd", [start,
  tool("run_command", { command: "curl x" }, "refused", "deny"), tool("read_file", { path: "../x" }, "error: outside the project"),
  tool("edit_file", { path: "new.py", old_text: "", new_text: "a = 1\n" }, "created new.py"),
  tool("read_file", { path: "b.py" }, "b.py, lines 40-41 of 90:\nx = 1\ny = 2"),
  tool("edit_file", { path: "b.py", old_text: "not in the part that was read", new_text: "z" }, "edited b.py"),
  tool("search", { text: "x" }, "b.py:40: x = 1"), tool("other", null, "?"),
  { type: "wait", at: 3, seconds: 20, why: "quota" }, { type: "bad_tool_call", at: 4, error: "not JSON" },
  { type: "stop", at: 5, reason: "step_limit", error: "" }, { type: "result", at: 6, status: "not_fixed", problems: ["t still fails"], diff: "" }]);
for (let time = 0; time <= odd.length; time += 50) look(odd, time);
const text = linesAt(odd, odd.length), final = look(odd, odd.length);
for (const line of ["Refused: why", "error: outside the project", "b.py:40: x = 1", "not JSON", "t still fails"]) assert(text.includes(line), line);
assert(final.over && !final.asking);
assert(odd.steps.some((step) => step.sub === "Refused: curl x" && step.bad));
assert.strictEqual(look(odd, odd.parts.find((part) => part.kind === "open").at + 500).first, 40);
console.log(`${files.length} runs`);
