// Typed questions, and the form. Only /count can give a number, with the same protection for both.

import { bars, element, place, send, shown } from "./draw.js";

const EXAMPLES = ["men over 60 on lisinopril", "women with type 2 diabetes on metformin", "only 60 or older",
  "patients with HbA1c above 7", "patients without diabetes"];

// The question before, so that "only women" can add to it.
let questionBefore;

function choices(texts) {
  return texts.map(({ label, text }) => {
    const button = element("button", label);
    button.type = "button";
    button.addEventListener("click", () => say(text));
    return button;
  });
}

function showAnswer(answer) {
  if (answer.count != null) return [element("h2", `${shown(answer.count)} patients`), bars(answer.steps)];
  const problems = (answer.problems || []).map(problem => `${problem.field} ${problem.problem}`.trim());
  return [element("p", [answer.message, ...problems].join(". "), "stamp")];
}

// The reply gets its place right away, so that a slow answer still stands under its own question.
function addReply() {
  const reply = element("li", "Counting…", "reply");
  place("messages").append(reply);
  return (...parts) => {
    reply.replaceChildren(...parts);
    reply.scrollIntoView({ block: "center" });
  };
}

// First read the words, then count.
async function say(text) {
  if (!text.trim()) return;
  place("messages").append(element("li", text, "typed"));
  const reply = addReply();
  const read = await send({ text, previous: questionBefore }, "/understand");
  if (!read.question) {
    const options = element("div", undefined, "choices");
    options.append(...choices(read.options || []));
    reply(element("p", read.problem || "That sentence is too long."), options);
    return;
  }
  questionBefore = read.question;
  const parts = element("ul", undefined, "parts");
  parts.append(...read.understood.map(part => element("li", part)));
  reply(element("span", "I read this as", "soft"), parts, ...showAnswer(await send(read.question)));
}

async function askWithForm(event) {
  event.preventDefault();
  const question = {};
  for (const [name, value] of new FormData(event.target)) {
    if (value === "") continue;
    const field = event.target.elements[name];
    question[name] = field.type === "checkbox" ? true : field.type === "number" ? Number(value) : value;
  }
  const reply = addReply();
  reply(element("span", "From the form", "soft"), ...showAnswer(await send(question)));
}

export async function startChat() {
  questionBefore = undefined;
  place("messages").replaceChildren();
  addReply()(element("p", "Ask me how many patients fit something. I answer with counts only, and I refuse when a group is so small that it could point to one person."),
    element("p", "No AI reads this. I look for names and numbers I know, and I say so when I don't understand a word.", "soft"));
  const names = await (await fetch("/names")).json();
  for (const kind of ["diagnosis", "drug", "lab"]) place("form").elements[kind].length = 1;
  for (const { kind, code, name } of names) {
    const option = element("option", kind === "drug" ? name : `${name} (${code})`);
    option.value = code;
    place("form").elements[kind].append(option);
  }
}

export function prepareChat() {
  place("examples").append(...choices(EXAMPLES.map(text => ({ label: text, text }))));
  place("form").addEventListener("submit", askWithForm);
  place("say").addEventListener("submit", event => {
    event.preventDefault();
    say(event.target.elements.text.value);
    event.target.reset();
  });
}
