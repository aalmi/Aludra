import QtQuick
import Frame

// The words of the guests plugin in the language of the frame (texts/<language>.json, German the
// source).
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string cardHint: words.cardHint
    readonly property string instruction: words.instruction
    readonly property string password: words.password
    readonly property string tricky: words.tricky
    readonly property string noCode: words.noCode

    // "Gaeste-Beispiel" or, for an open network, "Gaeste-Beispiel · ohne Passwort"
    function network(name: string, secured: bool): string {
        return secured ? name : text("openNetwork", {
            "name": name
        });
    }
}
