// The rows that set a moment part by part, against the table of cases the tablet and the service
// work through as well (tests/moment_cases.json): the same steps and the same limits.
import { readFileSync } from "node:fs";
import { check, finish } from "../../tests/lib/checks.mjs";
import * as module from "../page/js/moment_rows.js";

const cases = JSON.parse(readFileSync(new URL("../../tests/moment_cases.json", import.meta.url), "utf8"));
const same = expected => value => JSON.stringify(Object.entries(value).sort()) === JSON.stringify(Object.entries(expected).sort());
const today = { year: 2026, month: 6, day: 24 };

for (const one of cases.steps) {
  await check(`step: ${one.name}`, module.stepped(one.moment, one.part, one.direction), same(one.expect));
}
for (const one of cases.days) {
  await check(`day: ${one.name}`, module.dayFrom(one.value, one.withYear, today), same(one.expect));
}
await finish();
