// Drawing: a view describes what should stand on the page (`h`), and `patch` changes the
// document until it does. Elements that stay are kept, so focus, a text being typed and a
// slider under the finger survive every new state.

const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "path", "circle", "rect"]);
// Set as properties: the attribute would only give the first value.
const LIVE_PROPERTIES = new Set(["value", "checked"]);
// The hooks of the patch under way: [hook, element].
let hooks = [];

// Describes an element. `props`: attributes, `on…` handlers, `key` (keeps the element when the
// order changes), `style` (custom properties, name -> value), `hook` (called with the element
// after every patch), `island: true` (the children are looked after by the hook).
export function h(tag, props, ...children) {
  return { tag, props: props || {}, children: described(children) };
}

// Children as given to `h` (nested lists, texts, nothing) as a flat list of descriptions.
function described(children) {
  const list = [];
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false || child === "") continue;
    list.push(typeof child === "object" ? child : { text: String(child) });
  }
  return list;
}

function create(description) {
  if (description.text !== undefined) return document.createTextNode(description.text);
  const svg = SVG_TAGS.has(description.tag);
  const node = svg ? document.createElementNS(SVG_NAMESPACE, description.tag) : document.createElement(description.tag);
  node.shown = {};
  node.patchKey = description.props.key;
  return node;
}

function fits(node, description) {
  if (description.text !== undefined) return node.nodeType === Node.TEXT_NODE;
  return node.nodeType === Node.ELEMENT_NODE && node.localName === description.tag && node.shown !== undefined;
}

function setStyle(node, wanted, shown) {
  for (const name of Object.keys(shown || {})) {
    if (!wanted || !(name in wanted)) node.style.removeProperty(name);
  }
  for (const [name, value] of Object.entries(wanted || {})) {
    if (!shown || shown[name] !== value) node.style.setProperty(name, String(value));
  }
}

function setProperty(node, name, value, shown) {
  if (name === "key" || name === "hook" || name === "island") return;
  if (name === "style") {
    setStyle(node, value, shown);
  } else if (name.startsWith("on")) {
    node[name] = value || null;
  } else if (LIVE_PROPERTIES.has(name)) {
    // What the user is typing is not overwritten by a state that is a moment older.
    if (node[name] !== value && (name !== "value" || document.activeElement !== node || node.type === "range")) node[name] = value;
  } else if (value === shown) {
    return;
  } else if (value === null || value === undefined || value === false) {
    node.removeAttribute(name);
  } else {
    node.setAttribute(name, value === true ? "" : String(value));
  }
}

function update(node, description) {
  if (description.text !== undefined) {
    if (node.nodeValue !== description.text) node.nodeValue = description.text;
    return;
  }
  const { props } = description;
  const shown = node.shown;
  for (const name of Object.keys(shown)) {
    if (!(name in props)) setProperty(node, name, null, shown[name]);
  }
  // `value` last: a range needs its limits first.
  const names = Object.keys(props).sort((a, b) => (a === "value") - (b === "value"));
  for (const name of names) setProperty(node, name, props[name], shown[name]);
  node.shown = props;
  if (!props.island) patchList(node, description.children);
  if (props.hook) hooks.push([props.hook, node]);
}

function found(description, cursor, keyed) {
  const key = description.props && description.props.key;
  if (key !== undefined) {
    const node = keyed.get(key);
    return node && fits(node, description) ? node : null;
  }
  return cursor && cursor.patchKey === undefined && fits(cursor, description) ? cursor : null;
}

// Makes the children of `parent` what `children` say (descriptions as given to `h`).
// The hooks run when everything stands: they may measure.
export function patch(parent, children) {
  const outer = hooks;
  hooks = [];
  patchList(parent, described(children));
  const waiting = hooks;
  hooks = outer;
  for (const [hook, node] of waiting) hook(node);
}

// A keyed element further on is wanted at `cursor`: the elements before it that are without a
// key or no longer wanted go, instead of it being moved. A moved element leaves the document for
// a moment, and Safari draws its pictures anew (the grid of the photos flashes). One that holds
// the focus stays. `wanted`: the keys of the new children.
function dropStale(parent, cursor, node, wanted) {
  const stale = [];
  let at = cursor;
  for (; at && at !== node; at = at.nextSibling) {
    if (wanted.has(at.patchKey) || at.contains(document.activeElement)) return cursor;
    stale.push(at);
  }
  if (at !== node) return cursor;
  for (const gone of stale) parent.removeChild(gone);
  return node;
}

function patchList(parent, descriptions) {
  const keyed = new Map();
  for (const node of parent.childNodes) {
    if (node.patchKey !== undefined) keyed.set(node.patchKey, node);
  }
  const wanted = new Set(descriptions.map(description => description.props && description.props.key).filter(key => key !== undefined));
  let cursor = parent.firstChild;
  for (const description of descriptions) {
    // A keyed element that is no longer wanted goes at once: left standing at the cursor, it would
    // keep every element without a key behind it from being found, and those would be made anew
    // (a field being typed in would lose the focus and the keyboard).
    while (cursor && cursor.patchKey !== undefined && !wanted.has(cursor.patchKey)) {
      const next = cursor.nextSibling;
      parent.removeChild(cursor);
      cursor = next;
    }
    let node = found(description, cursor, keyed);
    if (node !== null && node !== cursor && cursor) cursor = dropStale(parent, cursor, node, wanted);
    if (node === null) node = create(description);
    if (node === cursor) cursor = cursor.nextSibling;
    else parent.insertBefore(node, cursor);
    update(node, description);
  }
  while (cursor) {
    const next = cursor.nextSibling;
    parent.removeChild(cursor);
    cursor = next;
  }
}
