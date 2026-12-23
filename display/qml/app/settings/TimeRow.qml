import QtQuick
import Frame

// A time of the day in a group of the settings ("Von 23:00 Uhr"), half an hour earlier or later
// with each tap on its stepper. Runs over midnight.
ListRow {
    id: root

    required property Edits edits
    // The core setting, and the value the state has for it.
    required property string key
    required property string stored
    readonly property string time: edits.coreValue(key, stored)
    readonly property int stepMinutes: 30
    readonly property int minutesPerDay: 1440

    // A time of day `minutes` later (or earlier), running over midnight.
    function shifted(time: string, minutes: int): string {
        const parts = time.split(":").map(Number);
        const total = ((parts[0] * 60 + parts[1] + minutes) % minutesPerDay + minutesPerDay) % minutesPerDay;
        return Texts.twoDigits(Math.floor(total / 60)) + ":" + Texts.twoDigits(total % 60);
    }

    tappable: false
    value: Texts.timeOfDay(time)
    valueColor: Style.colorTextPrimary
    valueMinWidth: Style.stepperValueMinWidth

    Stepper {
        objectName: "stepper"
        onStepped: direction => root.edits.change({
                [root.key]: root.shifted(root.time, direction * root.stepMinutes)
            })
    }
}
