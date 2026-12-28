// Start the page, and show what the last run found.

import { startChat, prepareChat } from "./chat.js";
import { bars, element, place, shown } from "./draw.js";
import { showProof } from "./proof.js";
import { prepareRun } from "./run.js";
import { showScreen, unlock } from "./screens.js";

async function readResults() {
  const response = await fetch("/results");
  return response.ok ? response.json() : null;
}

function showAnswer({ answer, second_method_agrees, dates_shifted, has_unknown_drugs }) {
  place("headline").textContent = answer.count == null
    ? "Fewer than 10, so we don't say how many"
    : `${shown(answer.count)} patients`;
  place("steps").replaceChildren(...(answer.steps.length ? [bars(answer.steps)] : []));
  place("checks").replaceChildren(
    element("li", second_method_agrees ? "✓ Counted again by a second program that shares no code" : "✗ The second program gives another number"),
    element("li", dates_shifted ? "✓ Every patient's dates are shifted" : "Dates are not shifted in this run"));
  if (has_unknown_drugs) {
    place("checks").append(element("li", "! Some medicines are in no list, not by name and not by code, so this count can be too low. "
      + "drug_names.csv marks them with NOT FOUND.", "warning"));
  }
}

async function showResults() {
  const results = await readResults();
  if (!results) return;
  showAnswer(results);
  showProof(results);
  await startChat();
  unlock("answer", "chat", "proof");
  place("last-run").hidden = false;
}

prepareChat();
// The tests only change the proof, so a chat that has already started stays as it is.
prepareRun(showResults, async () => showProof(await readResults()));
await showResults();
addEventListener("hashchange", showScreen);
showScreen();
