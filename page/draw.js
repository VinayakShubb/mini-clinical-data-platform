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
export function bars(steps) {
  const most = Math.max(...steps.map(step => Number(step.patients) || 0));
  const list = element("ol", undefined, "bars");
  list.append(...steps.map(step => {
    const line = element("li");
    const bar = element("span", undefined, "bar");
    bar.style.setProperty("--length", `${100 * (Number(step.patients) || 0) / most}%`);
    line.append(element("b", step.patients), bar, element("span", step.condition));
    return line;
  }));
  return list;
}
