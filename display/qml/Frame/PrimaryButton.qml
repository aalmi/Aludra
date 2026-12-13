import QtQuick

// The main button of a page: full width, accent colour ("Verbinden", "Sichern", "Übernehmen").
// Other colours for a button that takes away ("Entfernen"). Not `tappable`, it is a resting
// surface that only says something ("In Frankreich nicht verfügbar").
Rectangle {
    id: root

    property string text: ""
    property color fill: Style.colorAccent
    property color textColor: Style.colorOnAccent
    property bool tappable: true
    readonly property bool held: touch.held

    signal tapped

    implicitHeight: Style.primaryButtonHeight
    height: implicitHeight
    radius: Style.radiusPrimaryButton
    color: root.fill
    opacity: !enabled ? Style.opacityDisabled : touch.held ? Style.opacityPrimaryButtonPressed : 1

    Label {
        anchors.centerIn: parent
        text: root.text
        textStyle: Style.fontPrimaryButton
        tabularDigits: false
        color: root.textColor
    }

    TouchArea {
        id: touch

        anchors.fill: parent
        enabled: root.enabled && root.tappable
        onTapped: root.tapped()
    }
}
