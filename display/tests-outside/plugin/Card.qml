import QtQuick

// Test plugin that lies outside every directory the display may load from (the tests allow
// display/tests, not this directory). The frame must refuse it and carry on.
Item {
    property var content: null
}
