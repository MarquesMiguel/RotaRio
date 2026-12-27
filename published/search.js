/** Asks the API for the lines of a trip. */

const SEARCH_TIMEOUT_MS = 60_000;
const RETRY_MS = 3_000;

/** Tell whether the host answered in place of the API, as it may do while the API wakes up. */
function isWaking({ ok, status, headers }) {
  const isJson = headers.get("Content-Type")?.includes("application/json");
  return [502, 503, 504].includes(status) || (ok && !isJson);
}

/**
 * Return the answer of the API, trying again while it wakes up. Return null if the person
 * has asked for something else in the meantime.
 */
export async function askLines(query, isCurrent) {
  const request = {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(query),
    signal: AbortSignal.timeout(SEARCH_TIMEOUT_MS), // for all the attempts together
  };
  let response = await fetch("search", request);
  while (isWaking(response)) {
    await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
    if (!isCurrent()) return null;
    response = await fetch("search", request);
  }
  // 422 brings a message for the person, such as a place outside the city.
  if (!response.ok && response.status !== 422) throw new Error(`search: ${response.status}`);
  return response.json();
}
