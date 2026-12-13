// Connecting to a Wi-Fi network: hands the credentials to the service and then watches the state
// until the frame is in that network. If that has not happened after half a minute, the attempt
// has failed (a wrong password shows in no other way), unless the
// frame stopped answering: then it is most likely in the new network, which this device is not.
import { post } from "./api.js";
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

// `target`: the network being connected to ("" = none). `message`: the attempt, or why it failed.
export const attempt = { target: "", message: "", failed: false };

const pause = duration => new Promise(resolve => setTimeout(resolve, duration));

function end(app, message, failed) {
  Object.assign(attempt, { target: "", message, failed });
  app.render();
}

// Forgets what the last attempt said (a page is entered anew).
export function resetAttempt() {
  if (attempt.target === "") Object.assign(attempt, { message: "", failed: false });
}

// Resolves to true once the frame is connected to `ssid`. One attempt at a time.
export async function connect(app, ssid, password) {
  if (attempt.target !== "") return false;
  Object.assign(attempt, { target: ssid, message: T.connecting({ network: ssid }), failed: false });
  app.render();
  try {
    await post("/api/v2/wifi", { ssid, password });
  } catch (error) {
    // Told where the attempt was started.
    end(app, error.message, true);
    return false;
  }
  const deadline = Date.now() + TIMING.wifiConnectTimeout;
  while (Date.now() < deadline) {
    await pause(TIMING.wifiConnectPoll);
    await app.connection.refresh();
    // No state: the frame forgot this browser meanwhile. The page asks for a code instead.
    if (!app.state) {
      end(app, "", false);
      return false;
    }
    const { wifi } = app.state.device;
    if (wifi.connected && wifi.ssid === ssid) {
      end(app, "", false);
      return true;
    }
  }
  end(app, app.connection.answering ? T.connectFailed : T.connectedElsewhere({ network: ssid }), true);
  return false;
}
