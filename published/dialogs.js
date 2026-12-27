/** Texts that open over the page. The browser closes them with Esc and keeps the focus inside. */

import { $ } from "./dom.js";

export function startDialogs() {
  document.addEventListener("click", (event) => {
    const { target } = event;
    const button = target.closest("[data-dialog]");
    if (button) {
      button.closest("dialog")?.close(); // the menu gives way to the text, and the focus goes back to its button
      $(button.dataset.dialog).showModal();
    } else if (target.matches("dialog .close") || isBehind(target, event)) {
      target.closest("dialog").close();
    }
  });
}

/** Tell whether a click was on the page behind an open dialog. */
function isBehind(target, { clientX: x, clientY: y, detail }) {
  if (!detail || !target.matches("dialog")) return false; // the keyboard clicks at no place
  const { left, right, top, bottom } = target.getBoundingClientRect();
  return x < left || x > right || y < top || y > bottom;
}
