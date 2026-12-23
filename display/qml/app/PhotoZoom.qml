import QtQuick
import Frame

// The slow zoom of one photo on the whole screen: every photo either comes closer or draws back,
// towards one of a few points near its middle. Which one follows from its id, so that the photo
// beside a swipe already stands as it will when its turn comes. Draws nothing. The picture is cut
// out of its texture by `zoom` and `towards` (RoundedImage), its place on the screen stays.
Item {
    id: root

    property string photoId: ""
    // False: the photo stands as it is, neither moved nor enlarged.
    property bool on: false
    property alias running: pace.running
    property alias duration: pace.duration
    readonly property int seed: seedOf(photoId)
    readonly property bool drawsBack: seed % 2 === 1
    readonly property point towards: Style.photoZoomFocuses[Math.floor(seed / 2) % Style.photoZoomFocuses.length]
    readonly property real zoom: !on ? 1 : 1 + (Style.photoZoomMost - 1) * (drawsBack ? 1 - pace.value : pace.value)
    // How far the movement is, from 0 to 1, and where it was when it last set off.
    readonly property alias progress: pace.value
    property real setOffAt: 0
    // Moves, and has done so long enough for what lies on the photo to have seen it.
    readonly property bool underWay: pace.moving && (pace.value - setOffAt) * pace.duration > Style.photoZoomSeenMs
    readonly property alias pace: pace

    function seedOf(id: string): int {
        let sum = 0;
        for (let i = 0; i < id.length; i++)
            sum = (sum * 31 + id.charCodeAt(i)) % 65521;
        return sum;
    }

    // Puts the movement at `progress`: 0 for a photo that begins to show.
    function begin(progress: real) {
        pace.restart();
        pace.value = progress;
        setOffAt = progress;
    }

    onPhotoIdChanged: begin(0)

    Pace {
        id: pace

        stepMs: Style.photoZoomStepMs
        onMovingChanged: root.setOffAt = value
    }
}
