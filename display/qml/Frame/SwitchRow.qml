import QtQuick

// A row of a settings group with a switch at its end. The whole row switches: `tapped` asks the
// owner to turn `on` around.
ListRow {
    id: root

    property bool on: false

    Toggle {
        checked: root.on
    }
}
