pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Section "WLAN": the network of the frame, the networks in reach (searched when the page is
// entered and on request), connecting (a known network without its password), the known
// networks and forgetting.
SettingsPage {
    id: root

    readonly property var wifi: host.wifi
    readonly property bool present: wifi.present === true
    readonly property bool online: wifi.connected === true
    readonly property string ssid: wifi.ssid ?? ""
    property bool scanning: false
    // Whether a search has answered since the page was entered.
    property bool scanned: false
    property string scanProblem: ""
    // All networks the last search found: {ssid, signal, secured, known}.
    property var found: []
    // The network the frame is connected to stands at the top only.
    readonly property var others: found.filter(network => !(online && network.ssid === ssid))
    property int scanNumber: 0
    // The page has been seen. From then on, showing it again means coming back to it.
    property bool shown: false
    readonly property int knownCount: (wifi.known ?? []).length
    // A sentence below the network of the frame ("WLAN entfernt.").
    property string notice: ""
    readonly property string status: {
        if (!present)
            return Texts.noWifiAdapter;
        if (scanProblem !== "")
            return scanProblem;
        if (!scanned || others.length > 0)
            return "";
        return found.length > 0 ? Texts.noOtherNetworks : Texts.noNetworks;
    }
    readonly property alias connection: connection

    function scan() {
        if (!present)
            return;
        const number = ++scanNumber;
        scanning = true;
        scanProblem = "";
        host.client.get("/api/v2/wifi/networks", (problem, answer) => {
            if (number !== root.scanNumber)
                return;
            root.scanning = false;
            root.scanned = true;
            root.scanProblem = problem ?? "";
            root.found = problem === null && Array.isArray(answer?.networks) ? answer.networks : [];
        }, root);
    }

    // A known network connects with what the frame stored (no password: null), an open one
    // at once. Only a new secured network asks for the password.
    function pick(network: var) {
        notice = "";
        if (network.known)
            connection.start(network.ssid, null);
        else if (network.secured)
            host.push("WifiPasswordPage", {
                "title": network.ssid
            });
        else
            connection.start(network.ssid, "");
    }

    function forget() {
        host.client.post("/api/v2/wifi/forget", {
            "ssid": root.ssid
        }, (problem, answer) => {
            root.notice = problem ?? Texts.wifiRemoved;
            root.scan();
        }, root);
    }

    title: Texts.sectionWifi
    Component.onCompleted: {
        shown = visible;
        scan();
    }
    // Back from the page of the password: the list may be another one now. Not when the page
    // shows for the first time (the sheet may still be appearing after the first search has
    // answered): a second search then would replace the list right under the finger.
    onVisibleChanged: {
        if (visible && shown && scanned && !scanning)
            scan();
        shown = shown || visible;
    }

    WifiConnection {
        id: connection

        host: root.host
        onConnected: root.scan()
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "current"
            present: root.ssid !== ""
            title: root.ssid
            value: root.online ? "" : Texts.notConnected
            checked: root.online
            checkInFront: true
            tappable: false

            SignalBars {
                visible: root.online
                strength: root.wifi.signal ?? 0
            }
        }
    }

    ListNote {
        objectName: "notice"
        width: parent.width
        text: root.connection.message !== "" ? root.connection.message : root.notice
        failed: root.connection.failed
    }

    ListNote {
        objectName: "heading"
        width: parent.width
        heading: true
        text: root.present ? Texts.networks : ""
        waiting: root.scanning
    }

    ListGroup {
        objectName: "networks"
        width: parent.width
        gap: 0

        Repeater {
            model: root.others

            ListRow {
                id: row

                required property var modelData

                objectName: "network:" + modelData.ssid
                title: modelData.ssid
                value: modelData.known ? Texts.knownNetwork : modelData.secured ? "" : Texts.openNetwork
                enabled: !root.connection.busy
                onTapped: root.pick(modelData)

                Icon {
                    objectName: "lock"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: row.modelData.secured === true && row.modelData.known !== true
                    path: Symbols.lock
                    size: Style.settingsLockSize
                    strokeWidth: Style.settingsLockStroke
                    color: Style.colorTextSecondary
                }

                SignalBars {
                    objectName: "bars"
                    anchors.verticalCenter: parent.verticalCenter
                    strength: row.modelData.signal ?? 0
                }
            }
        }
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        text: root.status
        failed: root.scanProblem !== ""
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "scan"
            present: root.present
            enabled: !root.scanning
            title: Texts.scanAgain
            titleColor: Style.colorAccent
            onTapped: root.scan()
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "known"
            present: root.knownCount > 0
            title: Texts.knownNetworks
            value: Texts.plainNumber(root.knownCount)
            chevron: true
            onTapped: root.host.push("WifiKnownPage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "forget"
            present: root.ssid !== ""
            title: Texts.forgetWifi
            titleColor: Style.colorDestructive
            onTapped: root.host.ask({
                "title": Texts.forgetWifiTitle,
                "text": Texts.forgetWifiText(root.ssid),
                "confirm": Texts.forget
            }, () => root.forget())
        }
    }
}
