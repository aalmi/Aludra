pragma ComponentBehavior: Bound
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
    readonly property int nightStepMinutes: 30
    readonly property int minutesPerDay: 1440
    readonly property alias brightnessRow: brightnessRow

    // A time of day `minutes` later (or earlier), running over midnight.
    function shifted(time: string, minutes: int): string {
        const parts = time.split(":").map(Number);
        const total = ((parts[0] * 60 + parts[1] + minutes) % minutesPerDay + minutesPerDay) % minutesPerDay;
        return Texts.twoDigits(Math.floor(total / 60)) + ":" + Texts.twoDigits(total % 60);
    }

    component TimeRow: ListRow {
        id: timeRow

        required property string key
        required property string stored
        readonly property string time: root.edits.coreValue(key, stored)

        present: root.nightOn
        tappable: false
        value: Texts.timeOfDay(time)
        valueColor: Style.colorTextPrimary
        valueMinWidth: Style.stepperValueMinWidth

        Stepper {
            objectName: "stepper"
            onStepped: direction => root.edits.change({
                    [timeRow.key]: root.shifted(timeRow.time, direction * root.nightStepMinutes)
                })
        }
    }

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
            title: Texts.nightFrom
            key: "night_from"
            stored: root.night.from ?? "23:00"
        }

        TimeRow {
            objectName: "nightUntil"
            title: Texts.nightUntil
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
