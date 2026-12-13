// Check points of the browser tests: counted, printed one per line, summed up at the end.
import { externalRequests, PageError, sleep } from "./cdp.mjs";

let passed = 0, failed = 0;

// Whether `value` is what a check expects: `expected` is a value (compared with ===) or a
// predicate. A look at the page that failed there is never what anything expects.
export const takes = (value, expected) => !(value instanceof PageError) && (typeof expected === "function" ? !!expected(value) : value === expected);

// Records one check point. `expected` is a value (compared with ===) or a predicate.
// If `actual` is a function it is polled until it matches or `timeout` ms have passed.
// Use that for anything that settles after a round trip to the service.
export async function check(name, actual, expected = true, { detail = "", timeout = 5000 } = {}) {
  const matches = value => takes(value, expected);
  let value = actual;
  if (typeof actual === "function") {
    const deadline = Date.now() + timeout;
    for (;;) {
      value = await actual();
      if (matches(value) || Date.now() >= deadline) break;
      await sleep(100);
    }
  }
  if (matches(value)) { passed++; console.log("ok   " + name); return true; }
  failed++;
  console.log("FAIL " + name + " -> " + JSON.stringify(value) + (detail ? "  [" + detail + "]" : ""));
  return false;
}

// Waits until `read()` gives the same value for `quiet` ms (or `timeout` ms have passed) and
// returns it: for "everything that was going to happen has happened" without guessing how long
// that takes on this machine. Values are compared as JSON.
export async function steady(read, { quiet = 500, timeout = 15000 } = {}) {
  const deadline = Date.now() + timeout;
  let value = await read(), since = Date.now();
  while (Date.now() - since < quiet && Date.now() < deadline) {
    await sleep(100);
    const now = await read();
    if (JSON.stringify(now) !== JSON.stringify(value)) [value, since] = [now, Date.now()];
  }
  return value;
}

// The same with a yes/no condition (any truthy value passes) and a note shown on failure.
export const ok = (name, condition, detail = "") => check(name, condition, value => !!value, { detail: String(detail) });

// Ends the test file: closes the pages, checks that no page asked for anything outside the
// test machine and prints the totals for the runner.
export async function finish(...pages) {
  for (const page of pages) await page.close();
  await check("keine Anfrage verlaesst den Testrechner", externalRequests, list => list.length === 0);
  console.log(`CHECKS passed=${passed} failed=${failed}`);
  process.exit(failed ? 1 : 0);
}
