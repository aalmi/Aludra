import QtQuick
import Frame

// Deliberately broken (a syntax error): the frame must leave this plugin out and carry on.
Card {
    Label {
        text: "never shown"
    }
    this line is a syntax error {{{
}
