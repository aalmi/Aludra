pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Test plugin: a large view that keeps what the frame hands it, with three pages that follow the
// finger (`Pages`), and a square at the top left that takes the finger over itself (DragHandler).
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
    property bool controls: false
    property real pageOffset: 0
    readonly property int pages: 3
    property int page: 0
    // How often the frame turned a page, and how many pages have been made so far.
    property int turns: 0
    property int made: 0

    signal settingsChangeRequested(changes: var)

    function turnPage(direction: int): bool {
        if (page + direction < 0 || page + direction >= pages)
            return false;
        page += direction;
        turns += 1;
        return true;
    }

    objectName: "probeDetail"

    Pages {
        objectName: "probePages"
        anchors.fill: parent
        count: root.pages
        current: root.page
        offset: root.pageOffset

        // A white page: whatever of it leaves the view shows at once in a picture.
        delegate: Rectangle {
            id: probePage

            required property int index

            objectName: "probePage" + index
            color: Style.colorDotActive
            Component.onCompleted: root.made += 1

            Label {
                anchors.centerIn: parent
                text: "Blatt " + (probePage.index + 1)
                textStyle: Style.fontLargeTitle
                color: Style.colorBackground
            }
        }
    }

    Item {
        objectName: "probeOwn"
        width: 200
        height: 200
        x: 40
        y: 120

        DragHandler {
            target: null
            dragThreshold: 6
        }
    }
}
