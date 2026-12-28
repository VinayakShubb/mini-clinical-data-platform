// The proof: attacks on our own counts, every row accounted for, and the bad rows we added.

import { element, place, send, shown, table } from "./draw.js";

const ATTACKS_PER_COLUMN = 10;

// 400 attacks of one kind, filled column by column. An attack keeps its square on all three strips.
function strip(attacks, defence, questions) {
  const columns = Math.ceil(attacks.length / ATTACKS_PER_COLUMN);
  const won = attacks.map((attack, position) => [attack.exposed[defence], position]).filter(([exposed]) => exposed);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${columns} ${ATTACKS_PER_COLUMN}`);
  const squares = {
    all: attacks.map((_, position) => position),
    won: won.map(([, position]) => position),
  };
  for (const [name, positions] of Object.entries(squares)) {
    const path = svg.appendChild(document.createElementNS(svg.namespaceURI, "path"));
    path.setAttribute("class", name);
    path.setAttribute("d", positions.map(position =>
      `M${Math.floor(position / ATTACKS_PER_COLUMN) + .08},${position % ATTACKS_PER_COLUMN + .08}h.84v.84h-.84z`).join("") || "M0,0");
  }
  const result = `${questions} questions: ${won.length} of ${attacks.length} attacks won`;
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", result);
  const made = element("div");
  made.append(svg, element("p", result));
  return made;
}

function showAttacks({ defences, attacks, example }) {
  place("attack-title").textContent = `We attacked our own counts ${shown(attacks.length)} times`;
  const kinds = [...new Set(attacks.map(attack => attack.questions))];
  // Attacks that beat the simplest rule come first, so its strip fills from the left.
  const sorted = [...attacks].sort((a, b) => b.exposed[0] - a.exposed[0]);
  place("defences").replaceChildren(...defences.map((name, defence) => {
    const row = element("div", undefined, "defence");
    const heading = row.appendChild(element("header"));
    heading.append(element("h3", name), element("span", `${shown(attacks.filter(attack => attack.exposed[defence]).length)} attacks won`));
    const strips = row.appendChild(element("div", undefined, "strips"));
    strips.append(...kinds.map(kind => strip(sorted.filter(attack => attack.questions === kind), defence, kind)));
    return row;
  }));
  place("live").hidden = !example;
  place("sum").replaceChildren();
  place("verdict").textContent = "";
  place("run-attack").onclick = () => runAttack(example);
}

function inWords({ drug, min_age_at_first_drug: age, gender, diagnosis }) {
  const parts = [`${drug}, first dose at ${age} or over`];
  if (gender) parts.push(gender === "F" ? "women" : "men");
  if (diagnosis) parts.push(`diagnosis ${diagnosis}`);
  return parts.join(", ");
}

async function runAttack(questions) {
  place("run-attack").disabled = true;
  place("sum").replaceChildren();
  place("verdict").textContent = "";
  let refusedAt = 0;
  for (const [number, question] of questions.entries()) {
    const reply = await send(question);
    const line = element("li");
    line.append(element("span", number === 1 || number === 2 ? "−" : "+", "value"), element("span", inWords(question)),
      reply.count == null ? element("span", "Refused", "stamp") : element("span", reply.count, "value"));
    place("sum").append(line);
    if (reply.count == null) { refusedAt = number + 1; break; }
    await new Promise(done => setTimeout(done, 900));
  }
  place("verdict").textContent = refusedAt
    ? `Stopped at question ${refusedAt}. Each count looks harmless, but this one would have completed the sum.`
    : "All four were answered. The attack won.";
  place("run-attack").disabled = false;
}

export function showProof({ files, rules, bad_inputs, attack }) {
  place("files").replaceChildren(table(["File", "Rows read", "Rows kept", "Rows removed"],
    files.map(file => [file.file, file.read, file.kept, file.removed])));
  const touched = rules.filter(rule => rule.rows !== 0);
  place("rules").replaceChildren(table(["File", "What happened", "Rule", "Rows"],
    touched.map(rule => [rule.file, rule.action, rule.rule, rule.rows])));
  place("untouched").textContent = `${rules.length - touched.length} more checks ran and found nothing.`;

  place("attack-section").hidden = place("stolen").hidden = !attack;
  if (attack) {
    showAttacks(attack);
    place("stolen-text").textContent = `If someone copied the clean dataset itself, gender and two diagnoses with ages would fit one patient only ${attack.singled_out_percent}% of the time. So it stays with the data owner, and only counts go out.`;
  }
  place("bad-section").hidden = !bad_inputs;
  if (bad_inputs) {
    place("copies").textContent = `Tried on a copy of some patients. The answer there is ${bad_inputs.answer_clean_copy} without the bad rows and ${bad_inputs.answer_bad_copy} with them.`;
    place("bad").replaceChildren(table(["Bad input", "Response", "Caught"],
      bad_inputs.outcomes.map(outcome => [outcome.input, outcome.response, outcome.caught ? "✓ Yes" : "✗ No"])));
  }
}
