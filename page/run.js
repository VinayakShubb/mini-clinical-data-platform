// Choose a folder and follow the real run: which step is busy, and which files it has made.

import { element, place } from "./draw.js";
import { goTo } from "./screens.js";

const STATIONS = [
  ["Read", "Reading the four files"],
  ["Clean", "Cleaning every row"],
  ["Hide", "Hiding who the patients are"],
  ["Check", "Checking that no row is missing"],
  ["Count", "Answering the question in two ways"],
  ["Attack", "Attacking our own counts"],
];
const LAST = STATIONS.length;

// A made-up person: the value as written, after cleaning, and after hiding.
const RECORD = [
  ["Patient", "Asha Rao", "Asha Rao", "P8c41f0d27be95a36"],
  ["Born", "1980-03-14", "1980-03-14", "aged 40 at first dose"],
  ["Medicine", "Glucophage 500 MG Oral Tablet", "metformin", "metformin"],
  ["First dose", "2020-06-02T09:30:00Z", "2020-06-02", "2020-09-11"],
  ["HbA1c", "48 mmol/mol", "6.5 %", "6.5 %"],
];

const OWNER = "Stays with the data owner", PAGE = "Shown on this page";
const FILES = {
  "clean.duckdb": ["The clean records, with made-up IDs. Every question is counted in here.", OWNER],
  "removed_rows.csv": ["Which rows were removed and why, never the bad value.", OWNER],
  "drug_names.csv": ["Every medicine name, and the generic name we gave it.", OWNER],
  "report.md": ["What each cleaning rule did.", OWNER],
  "results.json": ["The answer and the report, with small numbers hidden.", PAGE],
  "bad_inputs.json": ["The bad rows we added, and how each was caught.", PAGE],
  "attack.json": ["Our 1,200 attacks, and which ones won.", PAGE],
};

const wait = milliseconds => new Promise(done => setTimeout(done, milliseconds));

function drawTube() {
  place("tube").replaceChildren(...STATIONS.map(([name], position) => {
    const station = element("li");
    station.append(element("i", undefined, "capsule"), element("i", undefined, "capsule"),
      element("span", position + 1, "port"), element("b", name));
    return station;
  }));
}

function showStep(step) {
  [...place("tube").children].forEach((station, position) => {
    station.className = position + 1 < step ? "done" : position + 1 === step ? "busy" : "";
    station.querySelector(".port").textContent = position + 1 < step ? "✓" : position + 1;
  });
  place("now").textContent = step > LAST ? "Done. Your data is ready for questions." : `${STATIONS[step - 1][1]}…`;
  showRecord(step);
}

function showRecord(step) {
  const version = Math.min(step, 3);
  const fields = element("dl");
  for (const [name, ...values] of RECORD) {
    const value = element("dd", values[version - 1]);
    if (version > 1 && values[version - 1] !== values[version - 2]) value.className = "changed";
    fields.append(element("dt", name), value);
  }
  place("record").replaceChildren(fields);
  place("record").classList.toggle("counted", step > 4);
  if (step > 4) place("record").append(element("p", "Now just 1 in a count", "stamp"));
}

// A line is "Step 2 of 5: ..." or "Created report.md (4 KB)". The same lines show in the terminal.
function showProgress(lines) {
  const made = lines.map(line => line.match(/^Created (\S+) \((.+)\)$/)).filter(Boolean);
  for (const [, name, size] of made.slice(place("shelf").children.length)) {
    const [holds, who] = FILES[name];
    const file = element("li");
    file.append(element("code", name), element("span", size, "size"), element("span", holds, "holds"),
      element("span", who, who === PAGE ? "tag open" : "tag"));
    place("shelf").append(file);
  }
  return Number(lines.findLast(line => line.startsWith("Step"))?.match(/\d/)[0] || 0);
}

async function post(address) {
  try {
    const response = await fetch(address, { method: "POST" });
    const reply = await response.json();
    return response.ok ? reply : { message: reply.detail };
  } catch {
    return { message: "The server stopped. Start api.py again and reload this page." };
  }
}

// Ask for the progress until the work is finished, and once more for the last files.
async function follow(work, whenItMoves) {
  let busy = true;
  work.then(() => busy = false);
  for (let last = false; !last;) {
    await wait(300);
    last = !busy;
    const response = await fetch("/progress").catch(() => null);
    if (response?.ok) whenItMoves(showProgress(await response.json()));
  }
  return work;
}

async function chooseFolder(whenCounted, whenTested) {
  const say = text => place("folder-status").textContent = place("run-status").textContent = text;
  place("choose-folder").disabled = true;
  place("see-answer").hidden = place("try-again").hidden = true;
  place("shelf").replaceChildren();
  say("A folder window is open. Choose the folder there.");

  let shownStep = 0;
  const reply = await follow(post("/choose-folder"), step => {
    if (step === shownStep) return;
    if (!shownStep) goTo("pipeline");
    say("This takes about a minute.");
    showStep(shownStep = step);
  });
  place("choose-folder").disabled = false;
  if (!reply.ready) {
    place("now").textContent = "The run stopped";
    place("tube").querySelector(".busy")?.classList.replace("busy", "failed");
    place("try-again").hidden = false;
    say(reply.message);
    return;
  }
  await whenCounted();
  place("see-answer").hidden = false;
  say("The answer is ready. The last station adds bad rows to a copy and attacks our own counts.");
  showStep(LAST);
  const tests = await follow(post("/test-folder"), () => {});
  await whenTested();
  showStep(LAST + 1);
  say((tests.problems || [tests.message]).join(" "));
}

export function prepareRun(whenCounted, whenTested) {
  drawTube();
  place("choose-folder").addEventListener("click", () => chooseFolder(whenCounted, whenTested));
}
