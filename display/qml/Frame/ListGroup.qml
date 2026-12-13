import QtQuick

// A group of the settings: rows (ListRow or anything with an `implicitHeight`) on one rounded
// surface with hairlines between them. The distance to what stands above is part of it
// (`gap`, none directly below a heading). A group without rows is not there.
Item {
    id: root

    default property alias rows: list.rows
    property alias lineInset: list.lineInset
    property real gap: Style.settingsGroupSpacing
    readonly property alias shownCount: list.shownCount

    implicitHeight: list.shownCount > 0 ? gap + list.implicitHeight : 0
    height: implicitHeight
    visible: list.shownCount > 0

    Rectangle {
        y: root.gap
        width: parent.width
        height: list.implicitHeight
        radius: Style.radiusGroup
        color: Style.colorSurface

        RowList {
            id: list

            width: parent.width
            height: implicitHeight
            natural: true
            lineColor: Style.colorSeparator
            lineThickness: Style.hairline
            lineInset: Style.settingsSeparatorInset
        }
    }
}
