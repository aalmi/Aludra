pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The bar of the start view, in screen pixels, put together from the three strips of
// start-bar.png (branding/start_logo.py) as frame_service/system/start_picture.bar() does it:
// empty: the track (rows 0-5), full: the full bar (rows 12-17), else the filled part with its
// round end from the middle strip (rows 6-11) and the rest of the track. Each piece is a window
// onto the picture on whole pixels, unscaled, so the bar is the one in the framebuffer.
Item {
    id: root

    // How many pixels are filled: 0, or from the height (the round end) to the width.
    property int filledPx: 0
    readonly property int strip: Style.startBarHeightPx
    readonly property int cap: strip / 2
    readonly property bool partly: filledPx > 0 && filledPx < width

    width: Style.startBarWidthPx
    height: strip

    component Piece: Item {
        id: piece

        // Where the piece starts in the picture.
        property int fromX: 0
        property int fromY: 0

        height: root.strip
        clip: true

        Image {
            x: -piece.fromX
            y: -piece.fromY
            source: "start-bar.png"
            smooth: false
        }
    }

    // Empty or full: one strip.
    Piece {
        width: root.width
        fromY: root.filledPx === 0 ? 0 : 2 * root.strip
        visible: !root.partly
    }

    Piece {
        objectName: "filled"
        width: root.filledPx - root.cap
        fromY: root.strip
        visible: root.partly
    }

    Piece {
        objectName: "end"
        x: root.filledPx - root.cap
        width: root.cap
        fromX: root.width - root.cap
        fromY: root.strip
        visible: root.partly
    }

    Piece {
        objectName: "rest"
        x: root.filledPx
        width: root.width - root.filledPx
        fromX: root.filledPx
        visible: root.partly
    }
}
