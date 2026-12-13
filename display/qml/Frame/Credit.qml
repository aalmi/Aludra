import QtQuick

// The quiet line that names the source of what a view shows, where the terms of the source ask
// for it: one line, small and pale, cut off with dots rather
// than wrapped. Without text it is not there.
Label {
    textStyle: Style.fontCredit
    color: Style.colorCredit
    tabularDigits: false
    elide: Text.ElideRight
    maximumLineCount: 1
    visible: text !== ""
}
