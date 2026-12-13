import QtQuick
import Frame

// Deliberately blocking: its JavaScript never ends when its content says so. `block`: whenever
// it is handed content, `blockWhenActive`: when it comes into view, `blockOnTurn`: when the frame
// turns its page. The watchdog of the display has to abort it and name this plugin each time.
// The `Pace` only stands here as a building block of the frame with a timer inside.
Card {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    property int pages: 2
    property int page: 0
    property int turns: 0

    function turnPage(direction: int): bool {
        while (root.content?.blockOnTurn === true)
            root.turns += 1;
        return false;
    }

    objectName: "blockingCard"
    implicitHeight: Style.minimumHitSize
    onContentChanged: {
        while (root.content?.block === true)
            root.turns += 1;
    }
    onActiveChanged: {
        while (root.active && root.content?.blockWhenActive === true)
            root.turns += 1;
    }

    Pace {
        objectName: "blockingPace"
    }
}
