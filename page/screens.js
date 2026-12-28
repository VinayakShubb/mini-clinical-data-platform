// One screen at a time. The address after "#" says which, so the browser's back button works.

import { place } from "./draw.js";

const SCREENS = ["data", "pipeline", "answer", "chat", "proof"];
const link = name => document.querySelector(`nav a[href="#${name}"]`);

export function showScreen() {
  const wanted = location.hash.slice(1);
  const isOpen = SCREENS.includes(wanted) && !link(wanted).hasAttribute("aria-disabled");
  const current = isOpen ? wanted : "data";
  for (const name of SCREENS) {
    place(name).hidden = name !== current;
    link(name).setAttribute("aria-current", name === current ? "step" : "false");
  }
  scrollTo(0, 0);
}

export function unlock(...names) {
  for (const name of names) link(name).removeAttribute("aria-disabled");
}

export function goTo(name) {
  unlock(name);
  location.hash = name;
}
