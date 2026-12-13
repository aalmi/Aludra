import QtQuick
import Frame

// Connecting to a Wi-Fi network: hands the credentials to the service and then watches the state
// until the frame is in that network. If that has not happened after half a minute, the attempt
// has failed (a wrong password shows in no other way).
Item {
    id: root

    required property SettingsHost host
    // The network that is being connected to. "" = none.
    property string target: ""
    readonly property bool busy: target !== ""
    // What to tell the user: the attempt, or why it failed.
    property string message: ""
    property bool failed: false
    readonly property int askEvery: 2000
    // How long to wait for the connection.
    property int timeout: Style.timeoutWifiConnect

    signal connected(ssid: string)

    // `password` null: a known network, with what the frame stored about it.
    function start(ssid: string, password: var) {
        if (busy)
            return;
        target = ssid;
        failed = false;
        message = Texts.connecting(ssid);
        host.client.post("/api/v2/wifi", {
            "ssid": ssid,
            "password": password
        }, (problem, answer) => {
            // The state may have told of the connection before this answer came: then nothing
            // is under way any more, and no deadline may start that would call it failed.
            if (problem !== null)
                root.fail(problem);
            else if (root.busy) {
                limit.restart();
                root.check();
            }
        }, root);
    }

    function fail(reason: string) {
        limit.stop();
        target = "";
        failed = true;
        message = reason;
    }

    // Called with every new state: is the frame in the wanted network now?
    function check() {
        if (!busy || host.wifi.connected !== true || host.wifi.ssid !== target)
            return;
        const ssid = target;
        limit.stop();
        target = "";
        message = "";
        connected(ssid);
    }

    Component.onDestruction: host.client.forget(root)

    Connections {
        target: root.host

        function onWifiChanged() {
            root.check();
        }
    }

    Timer {
        id: limit

        interval: root.timeout
        onTriggered: root.fail(Texts.connectFailed)
    }

    // The connection comes up within seconds. The usual pace of the state would show it late.
    Timer {
        interval: root.askEvery
        repeat: true
        running: limit.running
        onTriggered: root.host.serviceState.poll()
    }
}
