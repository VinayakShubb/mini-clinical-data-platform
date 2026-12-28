// Small pieces that every screen uses.

export const place = id => document.getElementById(id);
export const shown = value => typeof value === "number" ? value.toLocaleString("en-US") : value;

// textContent is used throughout, so no text from the data can run as code.
export function element(tag, text, className) {
  const made = document.createElement(tag);
  if (text !== undefined) made.textContent = shown(text);
  if (className) made.className = className;
  return made;
}

export async function send(question, address = "/count") {
  const response = await fetch(address, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(question),
  });
  return response.json();
}

export function table(headings, rows) {
  const made = element("table");
  for (const [cells, tag] of [[headings, "th"], ...rows.map(row => [row, "td"])]) {
    const line = made.appendChild(element("tr"));
    cells.forEach((cell, column) => {
      const isAmount = rows.length && typeof rows[0][column] === "number";
      line.appendChild(element(tag, cell, isAmount ? "amount" : ""));
    });
  }
  return made;
}

// One bar per condition. Each is as long as the number of patients still left.
// A hidden step gets words and no bar, because a short bar looks like a small number. It never is one: the answer
// is part of every step, and an answer is only shown from 10 patients.
export function bars(steps) {
  const most = Math.max(...steps.map(step => step.patients).filter(patients => typeof patients === "number"));
  const list = element("ol", undefined, "bars");
  list.append(...steps.map(step => {
    const isShown = typeof step.patients === "number";
    const line = element("li", undefined, isShown ? "" : "withheld");
    const bar = isShown ? element("span", undefined, "bar")
      : element("span", "10 or more. The exact number would give away a small group when compared with the others.");
    if (isShown) bar.style.setProperty("--length", `${100 * step.patients / most}%`);
    line.append(element("b", step.patients), bar, element("span", step.condition));
    return line;
  }));
  return list;
}
