import QtQuick

// Maps `data` of the guests plugin (README.md) and its settings to what card and large view
// show. Whatever arrives is foreign: every field is checked, and a missing one gives an empty
// value instead of an error.
QtObject {
    id: root

    property var content: null
    property var settings: ({})

    // The name of the network, "" without one: then there is nothing to show.
    readonly property string name: typeof content?.wifi?.ssid === "string" ? content.wifi.ssid : ""
    readonly property bool secured: content?.wifi?.security !== "nopass"
    // The password as text, only while the user wants it shown, and only if `data` brings it.
    // A switch that was just turned off hides it at once, before new `data` arrives.
    readonly property string password: settings?.show_password === true && typeof content?.wifi?.password === "string" ? content.wifi.password : ""
    // The modules of the code, one text of 0 and 1 per row. `QrCode` checks them.
    readonly property var rows: Array.isArray(content?.qr?.rows) ? content.qr.rows : []
    // Name or password are written in a way that not every phone reads alike.
    readonly property bool tricky: content?.tricky === true
    readonly property string greeting: typeof settings?.greeting === "string" ? settings.greeting.trim() : ""
}
