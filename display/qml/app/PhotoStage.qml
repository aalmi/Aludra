import QtQuick
import Frame

// The slideshow on the large area: two layers that cross-fade whenever the slideshow moves on,
// sideways swipes as in iOS Photos, and the text for "no photos". Rests completely while hidden.
// A photo that has arrived is first drawn invisibly faint for a few frames (`prepared`), so that
// the long frame in which it goes to the graphics card is not the first frame of the fade.
// Swiping: the photo follows the finger one to one with the photos before and after it beside it
// (`before`, `after`, one gap apart, decoded and on the graphics card ahead of time, so that a
// swipe only moves what is there) and comes to rest with the spring of PageTrack. A swipe that
// turns hands the photo over to the layer at the back at once, without a fade: the picture is the
// one beside, from the cache.
Item {
    id: root

    property Slideshow slideshow
    property PhotoList list
    property real radius: Style.radiusPhoto
    // Position (in the list) the layer at the back is loading. -1 = nothing is on its way.
    property int pending: -1
    property PhotoLayer front: first
    readonly property PhotoLayer back: front === first ? second : first
    readonly property bool empty: list.loaded && slideshow.count === 0
    // The following photo, loaded ahead of time. It is let go only once a layer holds it: Qt keeps
    // a picture that nobody uses only while it is smaller than 2 MB, and a photo is larger.
    property var ahead: null
    // Frames the prepared layer has stood so far.
    property int preparedFrames: 0
    // Distance from one photo to the next while they are swiped, in layout points.
    readonly property real pitch: width + Style.photoSwipeGap
    // While a swipe hands the photo over: the way it went (+1 forward). The track already counts
    // from the new photo. The layers stand where they stood until the layer at the back has it.
    property int handing: 0
    // True while a swipe moves the slideshow on.
    property bool stepping: false
    // How far the photo in front stands left of its place, in layout points.
    readonly property real shift: (track.offset + handing) * pitch
    // Nothing moves and nothing fades: a new photo beside may go to the graphics card now.
    readonly property bool still: !track.moving && pending < 0 && front.opacity === 1 && !back.visible
    // Whether a change of photo fades. Not while hidden (a large view, the settings, the night
    // rest): a fade nobody sees still draws every frame of it, so a photo that arrives then takes
    // its place at once. After a swipe the picture beside replaces it at once as well.
    readonly property bool fades: slideshow.crossfade && handing === 0 && visible
    readonly property alias track: track
    readonly property alias before: before
    readonly property alias after: after

    // A tap that was not a swipe.
    signal tapped

    // A photo is known by its id: a list that was fetched anew holds new entries for the same photos.
    function show() {
        const current = slideshow.current;
        if (current === null) {
            clear();
            return;
        }
        if (!visible) {
            handing = 0;
            return;
        }
        back.prepared = false;
        if (front.photo?.id === current.id && front.ready) {
            front.photo = current;
            pending = -1;
            handing = 0;
            prepareAhead();
            return;
        }
        // A layer that could not read its photo lets go of it first: given the same photo again it
        // would keep its failure and the photo would never be asked for again.
        if (back.failed)
            back.photo = null;
        // The layer takes the photo while the one ahead still holds it, so it comes from the cache.
        back.photo = current;
        pending = slideshow.index;
        // Each photo gets the whole time, also one that replaces another still on its way.
        loadLimit.restart();
        settle(back);
    }

    // No photo to show (the list has become empty): the layers let go of theirs, so that no photo
    // stands behind the words for "no photos".
    function clear() {
        pending = -1;
        handing = 0;
        ahead = null;
        for (const layer of [first, second]) {
            layer.prepared = false;
            layer.shown = false;
            layer.photo = null;
        }
        placeNeighbours();
    }

    // A layer whose photo has arrived is prepared. One whose photo cannot be read gives up. The
    // layer in front reads its photo anew when the fit or the size of the area changes: if that
    // fails, the photo counts as unreadable like any other, or the area would stay black until
    // the list changes (with a single or a pinned photo nothing else would ask for it again).
    function settle(layer: PhotoLayer) {
        if (layer === front && layer.failed && pending < 0) {
            slideshow.noteUnreadable();
            return;
        }
        if (layer !== back || pending < 0)
            return;
        if (layer.ready) {
            preparedFrames = 0;
            layer.prepared = true;
            // Hidden, nothing is drawn: there is no long frame to keep out of the fade. After a
            // swipe the picture is on the graphics card already (beside): no fade, no waiting.
            if (!visible || handing !== 0)
                reveal();
        } else if (layer.failed) {
            pending = -1;
            handing = 0;
            prepareAhead();
            slideshow.noteUnreadable();
        }
    }

    // The prepared layer fades in over the one in front (after a swipe it replaces it at once).
    function reveal() {
        const layer = back;
        if (!layer.prepared || pending < 0)
            return;
        front.shown = false;
        layer.shown = true;
        layer.prepared = false;
        front = layer;
        pending = -1;
        handing = 0;
        placeNeighbours();
        prepareAhead();
        slideshow.noteShown();
    }

    // Starts loading the following photo, unless a photo is on its way to a layer.
    function prepareAhead() {
        if (pending < 0)
            ahead = visible ? slideshow.upcoming : null;
    }

    // A swipe turns to the photo before (-1) or after (+1). False if there is none to turn to.
    function swipeTo(direction: int): bool {
        if (handing !== 0 || !visible || !slideshow.canStep)
            return false;
        // The slideshow passes through a photo on its way from a suggested one: shown once it is there.
        handing = direction;
        stepping = true;
        slideshow.step(direction);
        stepping = false;
        show();
        return true;
    }

    // The photos beside start loading at once. One whose picture is not on the graphics card yet
    // is drawn only once the stage stands still or a finger comes down (`drawable`), so that its
    // upload falls into neither a movement nor a fade.
    function placeNeighbours() {
        place(before, visible ? slideshow.previous : null);
        place(after, visible ? slideshow.following : null);
    }

    // A photo beside that could not be read is asked for again (see `show`).
    function place(layer: Neighbour, photo: var) {
        if (layer.photo?.id !== photo?.id)
            layer.drawable = still || [first.photo?.id, second.photo?.id].includes(photo?.id);
        if (layer.failed)
            layer.photo = null;
        layer.photo = photo;
    }

    // A list fetched anew while nothing moves (a change of photo places them in `reveal`).
    function placeLater() {
        if (still)
            placeNeighbours();
    }

    function letNeighboursDraw() {
        before.drawable = true;
        after.drawable = true;
    }

    clip: true
    onStillChanged: {
        if (!still)
            return;
        placeNeighbours();
        letNeighboursDraw();
    }
    onVisibleChanged: {
        if (!visible) {
            track.rest();
            reveal();
        }
        show();
        prepareAhead();
        placeNeighbours();
    }

    Connections {
        target: root.slideshow

        function onCurrentChanged() {
            if (!root.stepping)
                root.show();
        }

        // Later, once the slideshow has settled: the photo ahead may be the one that shows next.
        function onUpcomingChanged() {
            Qt.callLater(root.prepareAhead);
        }

        function onPreviousChanged() {
            Qt.callLater(root.placeLater);
        }

        function onFollowingChanged() {
            Qt.callLater(root.placeLater);
        }

        // The same photo once more: the layer lets go of it first, also one still on its way.
        function onRetryRequested() {
            root.back.photo = null;
            root.show();
        }
    }

    // The time of a photo starts once it has arrived and nobody moves it.
    Binding {
        target: root.slideshow
        property: "busy"
        value: root.visible && (root.pending >= 0 || track.offset !== 0 || root.handing !== 0)
    }

    // What the track turns: always a photo before and after, unless there is only one to show.
    QtObject {
        id: pager

        readonly property int pages: root.slideshow.canStep ? 3 : 1
        readonly property int page: root.slideshow.canStep ? 1 : 0

        function turnPage(direction: int): bool {
            return root.swipeTo(direction);
        }
    }

    PageTrack {
        id: track

        target: pager
        span: root.pitch
        onHeldChanged: {
            if (held)
                root.letNeighboursDraw();
        }
    }

    // A photo that does not arrive counts as unreadable.
    Timer {
        id: loadLimit

        interval: Style.timeoutPhotoLoad
        running: root.visible && root.pending >= 0
        onTriggered: {
            root.back.prepared = false;
            root.pending = -1;
            root.handing = 0;
            root.prepareAhead();
            root.slideshow.noteUnreadable();
        }
    }

    // Lets the prepared layer stand for a few frames before it fades in.
    FrameAnimation {
        running: root.back.prepared && root.visible
        onTriggered: {
            root.preparedFrames += 1;
            if (root.preparedFrames >= Style.photoPreparedFrames)
                root.reveal();
        }
    }

    PhotoLayer {
        id: first

        anchors.fill: parent
        source: root.slideshow.imageUrl(photo, "full")
        cover: root.slideshow.cover
        captions: root.slideshow.captions
        crossfade: root.fades
        radius: root.radius
        dragOffset: -root.shift
        onReadyChanged: root.settle(first)
        onFailedChanged: root.settle(first)
    }

    PhotoLayer {
        id: second

        anchors.fill: parent
        source: root.slideshow.imageUrl(photo, "full")
        cover: root.slideshow.cover
        captions: root.slideshow.captions
        crossfade: root.fades
        radius: root.radius
        dragOffset: -root.shift
        onReadyChanged: root.settle(second)
        onFailedChanged: root.settle(second)
    }

    // The photos a swipe brings, beside the one in front, outside the stage (which clips).
    Neighbour {
        id: before

        objectName: "before"
        source: root.slideshow.imageUrl(photo, "full")
        cover: root.slideshow.cover
        captions: root.slideshow.captions
        radius: root.radius
        dragOffset: -root.shift - root.pitch
    }

    Neighbour {
        id: after

        objectName: "after"
        source: root.slideshow.imageUrl(photo, "full")
        cover: root.slideshow.cover
        captions: root.slideshow.captions
        radius: root.radius
        dragOffset: -root.shift + root.pitch
    }

    // Loads the following photo ahead of time, at the size it will be shown.
    RoundedImage {
        readonly property var photo: root.ahead

        objectName: "ahead"
        anchors.fill: parent
        visible: false
        cover: root.slideshow.cover
        aspectHint: (photo?.height ?? 0) > 0 ? photo.width / photo.height : 0
        source: root.slideshow.imageUrl(photo, "full")
    }

    Column {
        visible: root.empty
        anchors.centerIn: parent
        width: parent.width - 2 * Style.emptyPadding
        spacing: Style.emptySpacing

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: Texts.noPhotosTitle
            textStyle: Style.fontEmptyTitle
        }

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: Texts.noPhotosText
            textStyle: Style.fontEmptyText
            color: Style.colorTextSecondary
        }
    }

    TouchArea {
        anchors.fill: parent
        swipeHorizontal: root.slideshow.current !== null
        pagingHorizontal: true
        onTapped: root.tapped()
        onPageHeld: track.hold()
        onPageDragged: distance => track.drag(distance)
        onPageLetGo: (distancePx, speedPx) => track.release(distancePx, speedPx)
        onPageDropped: track.drop()
    }

    // A photo beside: no fade of its own, drawn only while `drawable`.
    component Neighbour: PhotoLayer {
        property bool drawable: false

        anchors.fill: parent
        crossfade: false
        shown: photo !== null
        visible: drawable && opacity > 0
    }
}
