pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The page "Gekoppelte Geräte" below "Allgemein": the
// phones and computers that may use the frame, in the order they were paired, each with
// "Gerät entfernen" after a question. A removed device must pair again with a new code. On top
// the way to the QR code that pairs a phone without a code to type.
SettingsPage {
    id: root

    // {id, kind, paired_at} as the state lists them.
    readonly property var devices: host.serviceState.pairing.devices ?? []
    // A sentence above the devices: which one was paired or removed last, or why removing failed.
    property string notice: ""
    // The ids of the devices listed so far (null before the first look): one that is new was
    // paired while the page stood.
    property var listed: null

    function noteNewDevices() {
        const added = listed === null ? [] : devices.filter(device => !listed.includes(device.id));
        listed = devices.map(device => device.id);
        if (added.length > 0)
            notice = Texts.devicePaired(added[added.length - 1].kind);
    }

    function ask(device: var) {
        host.ask({
            "title": Texts.removeDeviceTitle,
            "text": Texts.removeDeviceText(device.kind),
            "confirm": Texts.remove
        }, () => root.remove(device));
    }

    function remove(device: var) {
        host.client.post("/api/v2/pairing/forget", {
            "id": device.id
        }, (problem, answer) => {
            root.notice = problem ?? Texts.deviceRemoved(device.kind);
        }, root);
    }

    title: Texts.pairedDevices
    onDevicesChanged: noteNewDevices()
    Component.onCompleted: noteNewDevices()

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "pairWithCode"
            title: Texts.pairWithCode
            titleColor: Style.colorAccent
            chevron: true
            onTapped: root.host.push("PairingLinkPage")
        }
    }

    ListNote {
        objectName: "notice"
        width: parent.width
        text: root.notice
    }

    Repeater {
        model: root.devices

        ListGroup {
            id: group

            required property var modelData

            objectName: "device:" + modelData.id
            width: parent.width

            ListRow {
                objectName: "name"
                title: Texts.deviceKind(group.modelData.kind)
                subtitle: Texts.pairedOn(Texts.fullDate(group.modelData.paired_at * 1000))
                tappable: false
            }

            ListRow {
                objectName: "remove"
                title: Texts.removeDevice
                titleColor: Style.colorDestructive
                onTapped: root.ask(group.modelData)
            }
        }
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        text: root.devices.length > 0 ? "" : Texts.noPairedDevices
    }

    ListNote {
        width: parent.width
        text: Texts.pairedDevicesHint
    }
}
