import QtQuick
import Frame

// Section "Anzeige & Helligkeit": brightness (where the device can set it), the night rest and
// the turning of the screen.
SettingsPage {
    id: root

    readonly property var device: host.device
    readonly property Edits edits: host.edits
    readonly property var night: device.night_rest ?? ({})
    readonly property bool nightOn: edits.coreValue("night_enabled", night.enabled ?? false) === true
    readonly property int brightness: edits.coreValue("brightness", device.brightness ?? 100)
    readonly property int rotation: edits.coreValue("rotation", device.rotation ?? 0)
    readonly property int brightnessStep: 5
    readonly property alias brightnessRow: brightnessRow

    title: Texts.sectionDisplay

    ListNote {
        width: parent.width
        heading: true
        text: root.device.brightness_adjustable === true ? Texts.brightness : ""
    }

    ListGroup {
        width: parent.width
        gap: 0

        SliderRow {
            id: brightnessRow

            present: root.device.brightness_adjustable === true
            suns: true
            steps: 100 / root.brightnessStep
            position: Math.round(root.brightness / root.brightnessStep) - 1
            onMoved: position => root.edits.change({
                    "brightness": (position + 1) * root.brightnessStep
                })
        }
    }

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "night"
            title: Texts.nightRest
            on: root.nightOn
            onTapped: root.edits.change({
                "night_enabled": !on
            })
        }

        TimeRow {
            objectName: "nightFrom"
            present: root.nightOn
            title: Texts.nightFrom
            edits: root.edits
            key: "night_from"
            stored: root.night.from ?? "23:00"
        }

        TimeRow {
            objectName: "nightUntil"
            present: root.nightOn
            title: Texts.nightUntil
            edits: root.edits
            key: "night_until"
            stored: root.night.until ?? "07:00"
        }
    }

    ListNote {
        width: parent.width
        text: Texts.nightHint
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "rotation"
            title: Texts.rotateScreen
            value: Texts.degrees(root.rotation)
            // Turning is sent at once: the display fades out, turns and fades in again, and the
            // settings stay open.
            onTapped: root.edits.change({
                "rotation": (root.rotation + 90) % 360
            }, true)
        }
    }

    ListNote {
        width: parent.width
        text: Texts.rotateHint
    }
}
