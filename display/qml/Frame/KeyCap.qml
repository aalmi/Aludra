import QtQuick

// One key of the on-screen keyboard as it looks. Keyboard decides what a touch does.
Item {
    id: root

    // One entry of KeyboardLayout.keys().
    required property var key
    property bool down: false
    // The shift key while capitals are on.
    property bool lit: false
    property string actionLabel: ""
    readonly property string kind: key.kind
    readonly property bool action: kind === "action"
    readonly property string word: ({
            "character": key.text,
            "shift": Texts.keyShift,
            "backspace": Texts.keyBackspace,
            "space": Texts.keySpace,
            "action": actionLabel
        })[kind] ?? ""
    readonly property color face: {
        if (down)
            return action ? Style.colorKeyActionPressed : Style.colorKeyPressed;
        if (action)
            return Style.colorAccent;
        if (lit)
            return Style.colorKeyShiftActive;
        return ["character", "space"].includes(kind) ? Style.colorKey : Style.colorKeyWide;
    }

    x: key.x
    y: key.y
    width: key.width
    height: key.height

    // The hard edge below the key.
    Rectangle {
        y: Style.keyShadowOffset
        width: parent.width
        height: parent.height
        radius: Style.radiusKey
        color: Style.colorKeyShadow
    }

    Rectangle {
        anchors.fill: parent
        radius: Style.radiusKey
        color: root.face
    }

    Label {
        anchors.centerIn: parent
        visible: root.kind !== "hide" && root.kind !== "layer"
        text: root.word
        textStyle: root.action ? Style.fontKeyAction : root.kind === "character" ? Style.fontKey : Style.fontKeyWide
        tabularDigits: false
        color: root.lit && !root.down ? Style.colorOnKeyShiftActive : Style.colorTextPrimary
    }

    Label {
        anchors.centerIn: parent
        visible: root.kind === "layer" || root.kind === "script"
        text: {
            if (root.kind === "script")
                return root.key.id.startsWith("own") ? Texts.keyLatin : Texts.keyOwn;
            return root.key.id.startsWith("symbols") ? Texts.keyLetters : Texts.keySymbols;
        }
        textStyle: Style.fontKeyWide
        tabularDigits: false
    }

    Icon {
        anchors.centerIn: parent
        visible: root.kind === "hide"
        path: Symbols.hideKeyboard
        size: Style.keyIconSize
    }
}
