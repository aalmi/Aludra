pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The page "Bekannte Netze" below "WLAN": the networks the frame remembers, the one it was in
// last first, each with "Dieses Netz vergessen" after a question.
SettingsPage {
    id: root

    // {ssid, secured, hidden, last_connected, current} as the state lists them.
    readonly property var known: host.wifi.known ?? []
    // A sentence above the networks: which one was forgotten last.
    property string notice: ""

    function ask(network: var) {
        // Forgetting the network in use is the same question as on the page "WLAN".
        host.ask({
            "title": Texts.forgetNetworkTitle,
            "text": network.current ? Texts.forgetWifiText(network.ssid) : Texts.forgetNetworkText(network.ssid),
            "confirm": Texts.forget
        }, () => root.forget(network.ssid));
    }

    function forget(ssid: string) {
        host.client.post("/api/v2/wifi/forget", {
            "ssid": ssid
        }, (problem, answer) => {
            root.notice = problem ?? Texts.networkForgotten(ssid);
        }, root);
    }

    title: Texts.knownNetworks

    ListNote {
        objectName: "notice"
        width: parent.width
        text: root.notice
    }

    Repeater {
        model: root.known

        ListGroup {
            id: group

            required property var modelData

            objectName: "known:" + modelData.ssid
            width: parent.width

            ListRow {
                objectName: "name"
                title: group.modelData.ssid
                value: group.modelData.current ? Texts.connected : ""
                tappable: false
            }

            ListRow {
                objectName: "forget"
                title: Texts.forgetNetwork
                titleColor: Style.colorDestructive
                onTapped: root.ask(group.modelData)
            }
        }
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        text: root.known.length > 0 ? "" : Texts.noKnownNetworks
    }
}
