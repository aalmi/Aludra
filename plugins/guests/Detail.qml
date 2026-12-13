import QtQuick
import Frame

// Large view of the guests plugin: the QR code that lets a phone join the guest Wi-Fi, large
// enough to scan from an arm's length, with the name of the network, the greeting, a sentence
// on what to do and, only if the user switched it on, the password as text. In a wide view
// the words stand next to the code, in a high one below it. Nothing moves.
Item {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    // Set by the frame: whether the control buttons are showing.
    property bool controls: false

    readonly property GuestsLook look: GuestsLook {}
    readonly property GuestsWords words: GuestsWords {}
    readonly property GuestsModel model: GuestsModel {
        content: root.content
        settings: root.settings
    }

    Item {
        id: inner

        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft
        visible: root.model.name !== ""

        Column {
            id: header

            width: parent.width

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                tabularDigits: false
                text: root.words.network(root.model.name, root.model.secured)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        Item {
            id: body

            // Wider than high: the words stand next to the code instead of below it.
            readonly property bool sideBySide: width > height
            // The words take what they need. The code gets the rest, but never too little.
            readonly property real sideBelow: Math.max(root.look.codeMinSide, height - notes.height - root.look.codeGap)
            readonly property real side: Math.floor(sideBySide ? Math.min(height, width * root.look.codeShare) : Math.min(width, sideBelow))
            // Side by side the code stands where a line begins: right in a language written from
            // right to left (placed by hand, so the mirroring of anchors does not reach it).
            readonly property bool mirrored: LayoutMirroring.enabled

            anchors.top: header.bottom
            anchors.topMargin: root.look.bodyTop
            anchors.bottom: parent.bottom
            width: parent.width

            QrCode {
                id: code

                objectName: "code"
                // Side by side, the light surface begins where the title does: the code stands
                // in the middle of this item, which may be a little wider than a whole number
                // of pixels per module needs.
                x: onPixel(!body.sideBySide ? (body.width - width) / 2 : body.mirrored ? body.width - width - (side - width) / 2 : (side - width) / 2)
                y: onPixel(body.sideBySide ? (body.height - height) / 2 : 0)
                width: body.side
                height: body.side
                visible: readable
                rows: root.model.rows
            }

            // Without a readable code (a matrix that is none, a view far too small) the view
            // says what to do instead.
            Label {
                objectName: "fallback"
                visible: !code.readable
                width: parent.width
                wrapMode: Text.Wrap
                tabularDigits: false
                text: root.words.noCode
                textStyle: root.look.fontInstruction
                color: Style.colorTextSecondary
            }

            Column {
                id: notes

                readonly property int alignment: body.sideBySide ? Text.AlignLeft : Text.AlignHCenter

                visible: code.readable
                x: body.sideBySide && !body.mirrored ? code.side + root.look.codeGap : 0
                y: body.sideBySide ? (body.height - height) / 2 : code.height + root.look.codeGap
                width: body.width - (body.sideBySide ? code.side + root.look.codeGap : 0)
                spacing: root.look.noteGap

                Label {
                    visible: text !== ""
                    width: parent.width
                    horizontalAlignment: notes.alignment
                    wrapMode: Text.Wrap
                    maximumLineCount: root.look.greetingMaxLines
                    elide: Text.ElideRight
                    tabularDigits: false
                    text: root.model.greeting
                    textStyle: root.look.fontGreeting
                }

                Label {
                    width: parent.width
                    horizontalAlignment: notes.alignment
                    wrapMode: Text.Wrap
                    tabularDigits: false
                    text: root.words.instruction
                    textStyle: root.look.fontInstruction
                    color: Style.colorTextSecondary
                }

                Column {
                    objectName: "password"
                    visible: root.model.password !== ""
                    width: parent.width
                    spacing: root.look.passwordGap

                    Label {
                        width: parent.width
                        horizontalAlignment: notes.alignment
                        elide: Text.ElideRight
                        text: root.words.password
                        textStyle: Style.fontCardLabel
                        color: Style.colorTextSecondary
                    }

                    Label {
                        width: parent.width
                        horizontalAlignment: notes.alignment
                        // A password has no places to break: it breaks where the line ends.
                        wrapMode: Text.WrapAnywhere
                        maximumLineCount: root.look.passwordMaxLines
                        elide: Text.ElideRight
                        text: root.model.password
                        textStyle: root.look.fontPassword
                    }
                }

                Label {
                    visible: root.model.tricky
                    width: parent.width
                    horizontalAlignment: notes.alignment
                    wrapMode: Text.Wrap
                    tabularDigits: false
                    text: root.words.tricky
                    textStyle: root.look.fontNote
                    color: Style.colorTextSecondary
                }
            }
        }
    }
}
