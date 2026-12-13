import QtQuick
import Frame

// The picture on the screen, turned as the setting says and scaled to layout points. What is put
// into it (the stage, the night rest, the question about switching off) fills it. Qt Quick maps touch points through the same transform, so touch
// needs no turning of its own and must arrive unturned.
// A new turn while the display is running is never seen half done: the picture fades to black,
// is turned and arranged anew unseen, and fades in again once it has come to rest.
Item {
    id: root

    // As the setting of the service: 0, 90, 180 or 270, counted anticlockwise. Anything else is 0.
    property int turn: 0
    // Screen pixels per layout point.
    property real pixelScale: 1
    // False until there is something to see. A turn then applies at once.
    property bool live: false
    // Set by the owner: the turned picture has come to rest (its photo has arrived).
    property bool ready: true
    readonly property int wantedTurn: [90, 180, 270].includes(turn) ? turn : 0
    // The turn that is showing.
    property int shownTurn: 0
    // True from the moment the picture has been turned unseen until it is shown again.
    property bool turned: false
    // True while a change of the turn is under way. The picture takes no touch then.
    readonly property bool changing: cover.running || turned || uncover.running
    readonly property alias scene: scene
    default property alias content: scene.data

    function reveal() {
        if (!turned || settle.running || !(ready || !patience.running))
            return;
        patience.stop();
        turned = false;
        uncover.start();
    }

    onWantedTurnChanged: {
        if (!live) {
            shownTurn = wantedTurn;
            return;
        }
        uncover.stop();
        cover.restart();
    }
    onReadyChanged: reveal()
    Component.onCompleted: shownTurn = wantedTurn

    SequentialAnimation {
        id: cover

        NumberAnimation {
            target: picture
            property: "opacity"
            to: 0
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingStandard
        }

        ScriptAction {
            script: {
                root.shownTurn = root.wantedTurn;
                root.turned = true;
                settle.restart();
                patience.restart();
            }
        }
    }

    // The new arrangement is measured out in the next turns of the event loop.
    Timer {
        id: settle

        interval: Style.delayTurnSettle
        onTriggered: root.reveal()
    }

    // A photo that does not arrive does not keep the screen black.
    Timer {
        id: patience

        interval: Style.timeoutTurn
        onTriggered: root.reveal()
    }

    NumberAnimation {
        id: uncover

        target: picture
        property: "opacity"
        to: 1
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }

    // QML turns clockwise: hence the minus.
    Item {
        id: picture

        readonly property bool sideways: root.shownTurn === 90 || root.shownTurn === 270

        anchors.centerIn: parent
        width: sideways ? root.height : root.width
        height: sideways ? root.width : root.height
        rotation: -root.shownTurn
        enabled: !root.changing

        Item {
            id: scene

            width: picture.width / root.pixelScale
            height: picture.height / root.pixelScale
            scale: root.pixelScale
            transformOrigin: Item.TopLeft
            // A language written from right to left mirrors the whole picture: what is anchored
            // left stands right, rows run the other way. What must not turn (a clock face, a
            // chart, the photo) says so itself.
            LayoutMirroring.enabled: Texts.rightToLeft
            LayoutMirroring.childrenInherit: true
        }
    }
}
