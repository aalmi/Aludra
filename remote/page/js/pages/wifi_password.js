// The page of a secured Wi-Fi network (its name is the title): the password, hidden unless the
// user asks to see it, and "Verbinden" (display/qml/app/settings/WifiPasswordPage.qml).
import { fieldRow, group, note, primaryButton, switchRow } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { attempt, connect, resetAttempt } from "../wifi_connection.js";

const PASSWORD_MAX = "63";
const local = { password: "", revealed: false, ssid: "" };

function enter(app, { ssid }) {
  Object.assign(local, { password: "", revealed: false, ssid });
  resetAttempt();
}

async function join(app, ssid) {
  const joined = await connect(app, ssid, local.password);
  // Back to the networks, unless the user has gone elsewhere meanwhile.
  if (joined && local.ssid === ssid) app.back();
}

function view(app, { ssid }) {
  const submit = event => {
    event.preventDefault();
    join(app, ssid);
  };
  const input = {
    type: local.revealed ? "text" : "password",
    value: local.password,
    maxlength: PASSWORD_MAX,
    enterkeyhint: "go",
    "data-autofocus": "true",
    oninput: event => {
      local.password = event.target.value;
    },
  };
  const reveal = next => {
    local.revealed = next;
    app.render();
  };
  return [
    h(
      "form",
      { onsubmit: submit },
      group({ key: "password" }, fieldRow({ label: T.password, input }), switchRow({ title: T.showPassword, on: local.revealed, onchange: reveal })),
      note(attempt.message, { failed: attempt.failed, live: true }),
      primaryButton({ text: T.connect, type: "submit", off: attempt.target !== "" }),
    ),
  ];
}

export default {
  title: (app, { ssid }) => ssid,
  enter,
  leave: () => {
    local.ssid = "";
  },
  view,
};
