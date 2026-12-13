pragma ComponentBehavior: Bound
import QtQuick

// A line of text that is typed with the on-screen keyboard (Keyboard). A tap makes it the field
// the keyboard writes to and puts the cursor where the finger was. With `secret` the characters
// are hidden and a symbol at the end shows them.
Item {
    id: root

    property alias text: input.text
    property string placeholder: ""
    property bool secret: false
    property bool revealed: false
    // What the blue key of the keyboard says while this field is active.
    property string actionLabel: Texts.done
    property int maximumLength: 200
    // A web address: the keyboard brings the signs of one beside the space key (KeyboardLayout).
    property bool address: false
    readonly property bool active: InputFocus.field === root
    readonly property alias cursorPosition: input.cursorPosition
    readonly property alias reveal: reveal

    // The blue key was pressed.
    signal submitted
    // The text was changed by typing.
    signal edited

    function activate() {
        InputFocus.field = root;
    }

    function insert(characters: string) {
        if (input.length + characters.length > maximumLength)
            return;
        input.insert(input.cursorPosition, characters);
        edited();
    }

    // Takes away the character before the cursor. One outside the basic plane (an emoji) is two
    // code units of the text and goes as a whole, so that no half of it stays behind.
    function backspace() {
        const end = input.cursorPosition;
        if (end === 0)
            return;
        const pair = end >= 2 && isLowSurrogate(input.text.charCodeAt(end - 1)) && isHighSurrogate(input.text.charCodeAt(end - 2));
        input.remove(end - (pair ? 2 : 1), end);
        edited();
    }

    function isHighSurrogate(code: int): bool {
        return code >= 0xD800 && code <= 0xDBFF;
    }

    function isLowSurrogate(code: int): bool {
        return code >= 0xDC00 && code <= 0xDFFF;
    }

    function clear() {
        input.clear();
    }

    implicitHeight: Style.inputHeight
    onActiveChanged: {
        blink.on = true;
        input.focus = active;
    }
    onVisibleChanged: {
        if (!visible)
            InputFocus.release(root);
    }
    Component.onDestruction: InputFocus.release(root)

    // The cursor blinks only while the field is active: otherwise nothing is drawn.
    Timer {
        id: blink

        property bool on: true

        interval: Style.cursorBlink
        repeat: true
        running: root.active && root.visible
        onTriggered: on = !on
    }

    Label {
        anchors.left: input.left
        anchors.verticalCenter: parent.verticalCenter
        width: input.width
        visible: input.length === 0
        text: root.placeholder
        textStyle: Style.fontSettingsBody
        tabularDigits: false
        color: Style.colorTextTertiary
        elide: Text.ElideRight
    }

    TextInput {
        id: input

        objectName: "input"
        anchors.left: parent.left
        anchors.right: reveal.visible ? reveal.left : parent.right
        height: parent.height
        verticalAlignment: TextInput.AlignVCenter
        // As a Label: from the right edge in a layout from right to left.
        horizontalAlignment: LayoutMirroring.enabled ? TextInput.AlignLeft : undefined
        clip: true
        color: Style.colorTextPrimary
        font.family: Style.fontFamily
        font.pixelSize: Style.fontSettingsBody.size
        font.weight: Style.fontSettingsBody.weight
        font.letterSpacing: Style.fontSettingsBody.spacing
        font.features: Style.fontFeaturesProse
        echoMode: root.secret && !root.revealed ? TextInput.Password : TextInput.Normal
        passwordCharacter: Texts.passwordDot
        passwordMaskDelay: Style.passwordMaskDelay
        maximumLength: root.maximumLength
        selectByMouse: false
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhSensitiveData
        // A keyboard plugged into the device types here as well.
        onTextEdited: root.edited()
        onAccepted: root.submitted()
        cursorDelegate: Rectangle {
            width: Style.inputCursorWidth
            visible: root.active && blink.on
            color: Style.colorAccent
        }

        // A tap, not a touch that scrolls the page, brings the keyboard and sets the cursor.
        MouseArea {
            anchors.fill: parent
            onClicked: mouse => {
                Device.touched();
                root.activate();
                input.cursorPosition = input.positionAt(mouse.x, mouse.y);
            }
        }
    }

    Item {
        id: reveal

        anchors.right: parent.right
        width: Style.minimumHitSize
        height: parent.height
        visible: root.secret
        opacity: touch.held ? Style.opacityTextButtonPressed : 1

        Icon {
            anchors.centerIn: parent
            path: root.revealed ? Symbols.eyeCrossed : Symbols.eye
            size: Style.settingsEyeSize
            strokeWidth: Style.settingsSymbolStroke
            color: Style.colorTextSecondary
        }

        TouchArea {
            id: touch

            anchors.fill: parent
            anchors.topMargin: (parent.height - Style.minimumHitSize) / 2
            anchors.bottomMargin: anchors.topMargin
            onTapped: root.revealed = !root.revealed
        }
    }
}
