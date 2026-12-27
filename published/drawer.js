/** On a phone, the drawer over the map with the form or the answer. On a computer it is always open. */

import { $ } from "./dom.js";

const DRAG_PX = 6; // less than this is a tap on the handle
const CLOSE_PX = 160; // a drawer left lower than this closes

function setLow(isLow) {
  $("drawer").style.height = "";
  document.body.classList.toggle("low", isLow);
  $("handle").setAttribute("aria-expanded", !isLow);
}

/** Open the drawer, with the height its content asks for. */
export const raise = () => setLow(false);

/** Leave only its first line in sight, to show the map. */
export const lower = () => setLow(true);

export function startDrawer() {
  let start = null; // where the finger was, and the height of the drawer then
  let moved = false;
  const drawer = $("drawer");
  const handle = $("handle");

  handle.addEventListener("pointerdown", (event) => {
    handle.setPointerCapture(event.pointerId);
    start = { y: event.clientY, height: drawer.offsetHeight };
    moved = false;
  });
  handle.addEventListener("pointermove", ({ clientY }) => {
    if (!start || (!moved && Math.abs(clientY - start.y) < DRAG_PX)) return;
    if (!moved) raise(); // what it holds comes with the finger
    moved = true;
    drawer.style.height = `${start.height + start.y - clientY}px`; // the page limits it
  });
  const drop = () => {
    if (moved && drawer.offsetHeight < CLOSE_PX) lower();
    start = null;
  };
  handle.addEventListener("pointerup", drop);
  handle.addEventListener("pointercancel", drop);
  handle.addEventListener("click", ({ detail }) => {
    // Letting go of a mouse also clicks. A key clicks with no pointer (detail 0).
    if (!moved || !detail) setLow(!document.body.classList.contains("low"));
  });
  $("raise").addEventListener("click", () => {
    raise();
    $("origin").focus({ preventScroll: true });
  });
  // The credits of the map stay above the drawer.
  new ResizeObserver(() => {
    document.body.style.setProperty("--drawer", `${drawer.offsetHeight}px`);
  }).observe(drawer);
}
