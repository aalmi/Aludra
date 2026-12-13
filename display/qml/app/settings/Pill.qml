import QtQuick
import Frame

// The small button at the end of a widget row. It says how the widget stands and what a tap
// does: "Hinzufügen" switches it on, "Aktiv", "Einrichten" and "Gestört" open its page (a screen
// reader hears the name with it: "Uhr: Aktiv"). "Nicht
// hier" is text without a button of its own (a tap there is a tap on the row). Each kind has a
// word of its own, the colour only adds to it.
PillButton {
    id: root

    // "add", "active", "setup", "faulty" or "elsewhere".
    property string kind: ""
    // The name of the widget, for the label of the button.
    property string name: ""
    readonly property var looks: ({
            "add": [Style.colorPillAdd, Style.colorPillAddPressed, Style.colorAccent],
            "active": [Style.colorButtonFill, Style.colorButtonFillPressed, Style.colorTextSecondary],
            "setup": [Style.colorPillSetup, Style.colorPillSetupPressed, Style.colorAttention],
            "faulty": [Style.colorPillFaulty, Style.colorPillFaultyPressed, Style.colorDestructive],
            "elsewhere": [Style.colorTransparent, Style.colorTransparent, Style.colorTextTertiary]
        })
    readonly property var look: looks[kind] ?? looks.elsewhere

    visible: kind !== ""
    enabled: kind !== "elsewhere"
    height: Style.widgetPillHeight
    padding: Style.widgetPillPadding
    text: Texts.widgetPills[kind] ?? ""
    textStyle: Style.fontWidgetPill
    fill: look[0]
    fillPressed: look[1]
    textColor: look[2]
    Accessible.role: enabled ? Accessible.Button : Accessible.StaticText
    Accessible.name: kind === "add" ? Texts.widgetAdd(name) : enabled ? Texts.widgetOpen(name, text) : text
}
