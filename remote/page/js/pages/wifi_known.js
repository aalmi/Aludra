// "Bekannte Netze", below "WLAN": the networks the frame remembers,
// the one it was in last first, each with "Dieses Netz vergessen" after a question
// (display/qml/app/settings/WifiKnownPage.qml).
import { post } from "../api.js";
import { group, note, row, status } from "../parts.js";
import { T } from "../texts.js";

// `notice`: which network was forgotten last.
const local = { notice: "" };

function forget(app, network) {
  return app.run("forget-network", async () => {
    // Forgetting the network in use may take this page off the network as well.
    const text = network.current ? T.forgetWifiText({ network: network.ssid }) : T.forgetNetworkText({ network: network.ssid });
    if (!(await app.overlay.ask({ title: T.forgetNetworkTitle, text, confirm: T.forget }))) return;
    await post("/api/v2/wifi/forget", { ssid: network.ssid });
    local.notice = T.networkForgotten({ network: network.ssid });
    await app.connection.refresh();
  });
}

function networkGroup(app, network) {
  return group(
    { key: `known:${network.ssid}` },
    row({ title: network.ssid, value: network.current ? T.connected : null }),
    row({ title: T.forgetNetwork, kind: "destructive", label: T.forgetNetworkLabel({ network: network.ssid }), onclick: () => forget(app, network) }),
  );
}

function view(app) {
  const { known } = app.state.device.wifi;
  return [note(local.notice, { live: true }), known.map(network => networkGroup(app, network)), status({ text: known.length > 0 ? "" : T.noKnownNetworks })];
}

export default {
  title: () => T.knownNetworks,
  enter: () => {
    local.notice = "";
  },
  view,
};
