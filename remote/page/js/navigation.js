// Where the user is: a path of page names kept in the address (`#/widgets/p:weather`), so that
// the back button of the browser, a reload and a bookmark all do what one expects.

const encoded = path => `#/${path.map(encodeURIComponent).join("/")}`;

function decoded(hash) {
  try {
    return hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  } catch {
    // An address somebody mistyped: start at the top.
    return [];
  }
}

const same = (one, other) => one.length === other.length && one.every((name, index) => name === other[index]);
// Is `path` a page above `below` (its beginning)?
const above = (path, below) => path.length < below.length && path.every((name, index) => name === below[index]);

// Notes the path `now` in `trail` (the paths visited through this page, oldest first): in place of
// the last one when it replaced it, as a step back when it is the one before, else as a new one.
function note(trail, now, replacing) {
  if (replacing) trail[trail.length - 1] = now;
  else if (trail.length > 1 && same(trail[trail.length - 2], now)) trail.pop();
  else trail.push(now);
}

// After the address changed: notes the new path. `pending.replacing`: `replace` changed it.
// `pending.followed`: the path the page shown followed its subject to (see replace).
function moved(navigation, trail, pending, changed) {
  const before = navigation.path;
  const now = decoded(location.hash);
  navigation.path = now;
  note(trail, now, pending.replacing);
  pending.replacing = false;
  if (pending.followed && !same(pending.followed, now)) pending.followed = null;
  changed(above(now, before) ? "back" : "forward");
}

// `changed(direction)` is called after every move, with "back" or "forward" as direction.
export function createNavigation(changed) {
  // The paths visited through this page, oldest first: tells whether "back" in the history of
  // the browser leads to the page above.
  const trail = [decoded(location.hash)];
  const navigation = { path: trail[0], href: encoded, back, backFrom, replace };
  const pending = { replacing: false, followed: null };

  // Puts another path in place of the present one, without lengthening the history. `follow`:
  // the page shown stays and only follows what it shows to another address (an entry of a list
  // moved on the frame): no page leaves or enters, the field being typed in keeps the keyboard.
  function replace(path, { follow = false } = {}) {
    if (same(path, navigation.path)) return;
    pending.replacing = true;
    pending.followed = follow ? path : null;
    location.replace(encoded(path));
  }

  // Whether the page shown followed its subject to the present path (see replace).
  navigation.followed = () => pending.followed !== null && same(pending.followed, navigation.path);

  // Goes to the page above. Through the history of the browser if that is where it leads.
  function back() {
    if (navigation.path.length === 0) return;
    const parent = navigation.path.slice(0, -1);
    if (trail.length > 1 && same(trail[trail.length - 2], parent)) history.back();
    else replace(parent);
  }

  // Goes to the page above `path`, but only if the user is still there: a page that saved
  // something leads back after the answer, by which time the user may have gone elsewhere.
  function backFrom(path) {
    if (same(path, navigation.path)) back();
  }

  window.addEventListener("hashchange", () => moved(navigation, trail, pending, changed));
  return navigation;
}
