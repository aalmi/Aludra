import QtQuick
import Frame

// The page of a secured Wi-Fi network (its name is the title): the password, hidden unless the
// user asks to see it, and "Verbinden". Without a password nothing is sent: the service would
// take the network for an open one and try for half a minute.
SettingsPage {
    id: root

    readonly property alias field: row.field
    readonly property alias connectButton: connectButton
    readonly property alias connection: connection

    function connect() {
        if (field.text === "") {
            connection.fail(Texts.passwordMissing);
            return;
        }
        InputFocus.field = null;
        connection.start(title, field.text);
    }

    Component.onCompleted: field.activate()

    WifiConnection {
        id: connection

        host: root.host
        onConnected: root.host.pop()
    }

    ListGroup {
        width: parent.width

        FieldRow {
            id: row

            label: Texts.password
            field.secret: true
            field.maximumLength: 63
            field.actionLabel: Texts.connect
            field.onSubmitted: root.connect()
        }
    }

    ListNote {
        objectName: "message"
        width: parent.width
        text: connection.message
        failed: connection.failed
    }

    PageGap {}

    PrimaryButton {
        id: connectButton

        width: parent.width
        text: Texts.connect
        enabled: !connection.busy
        onTapped: root.connect()
    }
}
