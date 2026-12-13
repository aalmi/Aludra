// The descriptions of the plugins (`GET /api/v2/plugins/<id>/describe`), from which the pages
// of the widgets are made. Asked for once per plugin, version and status. A plugin whose
// description cannot be had is known with the reason and asked for again when the widgets are
// opened the next time. Same rules as on the tablet
// (display/qml/app/settings/PluginDescriptions.qml).
import { errorOf, get } from "./api.js";
import { TIMING } from "./timing.js";

// The description of one plugin, or {problem: sentence} if it cannot be had. An answer
// without a body ("unchanged") counts as a problem, so that the plugin does not wait for good,
// and so does one whose time ran out while its body came in (`get` then ends as unreachable).
async function describe(id) {
  try {
    const answer = await get(`/api/v2/plugins/${encodeURIComponent(id)}/describe`, TIMING.describeTimeout);
    return answer || { problem: errorOf(0, null).message };
  } catch (error) {
    return { problem: error.message };
  }
}

// Asks for one description. An answer counts only while it is still the one wanted.
function ask(app, { known, asked, answered }, id, wanted) {
  asked.set(id, wanted);
  describe(id).then(answer => {
    if (asked.get(id) !== wanted) return;
    known.set(id, answer);
    answered.set(id, wanted);
    app.render();
  });
}

export function createDescriptions(app) {
  // id -> description as the service sends it, or {problem: sentence}.
  const known = new Map();
  // id -> what was asked for, so that nothing is asked twice.
  const asked = new Map();
  // id -> what the last answer that counted was for.
  const answered = new Map();
  // Whether the description is being asked for and its answer is not there yet.
  const pending = id => asked.has(id) && answered.get(id) !== asked.get(id);

  return {
    // Asks for the descriptions that are not known yet. Called by the pages that show them.
    sync() {
      for (const plugin of app.state.plugins) {
        const wanted = `${plugin.version}|${plugin.status}`;
        if (asked.get(plugin.id) === wanted) continue;
        ask(app, { known, asked, answered }, plugin.id, wanted);
      }
    },
    // Lets `sync` ask once more for the descriptions that failed. `problem` keeps the reason
    // until the new answer is there, as on the tablet. A failed one still being asked for is left alone: its running answer counts.
    retry() {
      for (const [id, found] of known) {
        if (found.problem === undefined || pending(id)) continue;
        asked.delete(id);
        answered.delete(id);
      }
    },
    described(id) {
      const found = known.get(id);
      return found && found.problem === undefined ? found : null;
    },
    problem(id) {
      const found = known.get(id);
      return (found && found.problem) || "";
    },
  };
}
