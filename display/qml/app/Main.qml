import QtQuick
import QtQuick.Window
import Frame

// The window of the display. Its first frame is the start view alone, the same picture the
// framebuffer showed before: everything else (App.qml, the stage, the plugins)
// is compiled and built in the background meanwhile and stays covered until its first photo is
// ready. Scales the layout points to the screen.
Window {
    id: window

    // Set by the start program: address of the service, and a window size for checks without a
    // display (0 = full screen).
    property string service: ""
    property int windowedWidth: 0
    property int windowedHeight: 0
    // Set by the start program (ALUDRA_TURN, ALUDRA_START_EXPECTED_MS): the turn of the logo
    // that stood on the screen before the display, and how long a start takes.
    property int startTurn: 0
    property int startExpectedMs: 20000
    // Set by the start program (ALUDRA_ABORTS_FILE): where the watchdog writes down its aborts.
    property string abortsFile: ""
    readonly property bool windowed: windowedWidth > 0 && windowedHeight > 0
    // The rest of the display once it is built. Null until then. Not typed: naming its type here
    // would compile it before the first frame.
    readonly property var app: loader.status === Loader.Ready ? loader.item : null
    readonly property int turn: app?.turn ?? startTurn
    readonly property bool sideways: turn === 90 || turn === 270
    // Long side / 900, two decimals, never below 1.
    readonly property real pixelScale: Math.max(1, Math.round(Math.max(width, height) / Style.referenceLongSide * 100) / 100)

    width: windowed ? windowedWidth : Screen.width
    height: windowed ? windowedHeight : Screen.height
    visibility: windowed ? Window.Windowed : Window.FullScreen
    visible: true
    color: Style.colorBackground
    title: "Aludra"

    onPixelScaleChanged: Device.pixelScale = pixelScale
    Component.onCompleted: {
        Device.pixelScale = pixelScale;
        loader.setSource("App.qml", {
            "service": window.service,
            "startTurn": window.startTurn,
            "abortsFile": window.abortsFile,
            "pixelScale": Qt.binding(() => window.pixelScale)
        });
    }

    Loader {
        id: loader

        objectName: "app"
        anchors.fill: parent
        asynchronous: true
    }

    // Over everything, turned like the picture.
    Surface {
        anchors.fill: parent
        turn: window.turn
        pixelScale: window.pixelScale
        visible: start.visible

        StartView {
            id: start

            objectName: "startView"
            anchors.fill: parent
            pixelScale: window.pixelScale
            expectedMs: window.startExpectedMs
            ready: window.app?.ready ?? false
            leaving: window.app?.leaving ?? false
            onStayed: window.app?.stay()
        }
    }
}
