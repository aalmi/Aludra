import QtQuick
import Frame

// One page of the settings: its parts (groups, notes, buttons) below each other in a column of
// limited width that scrolls. Everything is built once. Scrolling loads nothing. The field the
// keyboard writes to is kept in sight.
Flickable {
    id: root

    required property SettingsHost host
    // Shown in the header.
    property string title: ""
    default property alias parts: column.data
    readonly property real sidePadding: host.narrow ? Style.settingsSidebarPadding : Style.settingsPagePadding

    // Scrolls as little as needed to bring the field into sight.
    function reveal(field: Item) {
        const top = field.mapToItem(column, 0, 0).y;
        const lowest = Math.max(0, contentHeight - height);
        const wanted = Math.max(top + field.height + Style.settingsRowSpacing - height, Math.min(contentY, top - Style.settingsRowSpacing));
        contentY = Math.max(0, Math.min(lowest, wanted));
    }

    function owns(item: Item): bool {
        for (let ancestor = item; ancestor !== null; ancestor = ancestor.parent) {
            if (ancestor === column)
                return true;
        }
        return false;
    }

    function revealActiveField() {
        const field = InputFocus.field;
        if (field !== null && visible && owns(field))
            reveal(field);
    }

    anchors.fill: parent
    contentWidth: width
    contentHeight: column.height + Style.settingsPageBottom
    flickableDirection: Flickable.VerticalFlick
    boundsBehavior: contentHeight > height ? Flickable.DragAndOvershootBounds : Flickable.StopAtBounds
    clip: true
    Component.onDestruction: host.client.forget(root)
    // The keyboard came or went: the field must stay in sight.
    onHeightChanged: Qt.callLater(revealActiveField)

    Connections {
        target: InputFocus

        function onFieldChanged() {
            Qt.callLater(root.revealActiveField);
        }
    }

    Column {
        id: column

        x: (root.width - width) / 2
        width: Math.min(Style.settingsContentMaxWidth, root.width - 2 * root.sidePadding)
    }
}
