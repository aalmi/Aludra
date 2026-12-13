// A small client of the W3C WebDriver protocol (Node 22+: fetch built in), for a browser that
// speaks no DevTools protocol: Safari through safaridriver (remote/tools/safari_check.py).
// Only what the tests of the page need: one session, scripts, elements, keys, cookies, history,
// the window and pictures of it.

// The key under which WebDriver hands over an element of the page.
export const ELEMENT = "element-6066-11e4-a52e-4f735466cecf";
// Keys by their name in the page (KeyboardEvent.key) and their code point in WebDriver.
const KEYS = { Enter: "", Escape: "", Tab: "", Shift: "", Backspace: "", " ": " " };

// An error the browser answered with: `code` is the error of the protocol ("no such element",
// "element click intercepted", ...).
export class WebDriverError extends Error {
  constructor(code, message) {
    super(`${code}: ${message}`);
    this.code = code;
  }
}

async function call(base, method, path, body) {
  const options = { method, headers: { "Content-Type": "application/json" } };
  if (method === "POST") options.body = JSON.stringify(body || {});
  const answer = await (await fetch(base + path, options)).json();
  const value = answer.value;
  if (value && value.error) throw new WebDriverError(value.error, value.message);
  return value;
}

// Script, elements and keys of a session.
function scripting(session) {
  // Runs the body of a function in the page and returns what it returns (elements as references).
  session.execute = (script, args = []) => session.command("POST", "/execute/sync", { script, args });
  // Runs `expression` in the page and waits for it if it is a promise. An exception comes back as {error}.
  session.evaluate = expression => session.command("POST", "/execute/async", {
    script: `const done = arguments[arguments.length - 1];
      try { Promise.resolve(${expression}).then(value => done({value}), error => done({error: String(error && error.message || error)})); }
      catch (error) { done({error: String(error && error.message || error)}); }`,
    args: [],
  });
  session.click = element => session.command("POST", `/element/${element[ELEMENT]}/click`);
  session.sendKeys = (element, text) => session.command("POST", `/element/${element[ELEMENT]}/value`, { text });
  // Presses and lets go of a key (by its name in the page), with Shift held if asked.
  session.key = (name, { shift = false } = {}) => {
    const key = KEYS[name] || name;
    const down = [...(shift ? [{ type: "keyDown", value: KEYS.Shift }] : []), { type: "keyDown", value: key }];
    const up = [{ type: "keyUp", value: key }, ...(shift ? [{ type: "keyUp", value: KEYS.Shift }] : [])];
    return session.command("POST", "/actions", { actions: [{ type: "key", id: "keyboard", actions: [...down, ...up] }] });
  };
}

// Address, history, cookies, window and pictures of a session.
function browsing(session) {
  session.navigate = url => session.command("POST", "/url", { url });
  session.back = () => session.command("POST", "/back");
  session.forward = () => session.command("POST", "/forward");
  session.addCookie = cookie => session.command("POST", "/cookie", { cookie });
  session.deleteCookie = name => session.command("DELETE", `/cookie/${encodeURIComponent(name)}`);
  session.windowRect = rect => session.command("POST", "/window/rect", rect);
  // A PNG of what the window shows, as a Buffer.
  session.screenshot = async () => Buffer.from(await session.command("GET", "/screenshot"), "base64");
  session.close = () => call(session.base, "DELETE", "");
}

// Opens a session of the driver at `address` (http://127.0.0.1:port). Safari allows one at a time.
export async function startSession(address, capabilities = { browserName: "safari" }) {
  const answer = await call(address, "POST", "/session", { capabilities: { alwaysMatch: capabilities } });
  const session = { id: answer.sessionId, base: `${address}/session/${answer.sessionId}`, capabilities: answer.capabilities };
  session.command = (method, path, body) => call(session.base, method, path, body);
  scripting(session);
  browsing(session);
  return session;
}
