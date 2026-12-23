import QtQuick
import Frame

// Which photo is showing: runs through the list by time, stops for a pause or a pinned photo,
// and skips photos that cannot be read. Photos that plugins suggest (`slideshow.suggestions` of
// the state) are woven in: every few automatic steps the next suggested photo shows, with its
// line, and afterwards the list goes on where it was. Draws nothing. PhotoStage and PhotoCard
// show `current`. Rests while it is not visible (night rest).
Item {
    id: root

    property ServiceState serviceState
    property PhotoList list
    property bool paused: false
    // Set by the view while the photo of `index` is still loading. The time starts afterwards.
    property bool busy: false
    // Position in the list. While a suggested photo shows, the position it was woven in after.
    property int index: 0
    // Photos in a row that could not be read.
    property int unreadable: 0
    // Id of the photo at `index`, so that a new list continues with it.
    property string keptId: ""
    // The suggested photo that is showing instead of the one at `index`: its entry of the list
    // with the `line` of the suggestion. Null while the list has its turn.
    property var woven: null
    // Automatic steps since a suggested photo last showed, and the suggestion whose turn is next.
    property int stepsSinceSuggestion: 0
    property int suggestionCursor: 0

    readonly property var settings: serviceState.slideshow
    readonly property var photos: list.photos
    readonly property int count: photos.length
    readonly property int pinnedIndex: photos.findIndex(photo => photo.id === settings.pinned)
    readonly property bool pinned: pinnedIndex >= 0
    readonly property var listed: photoAt(index)
    readonly property var current: woven ?? listed
    readonly property var upcoming: !canStep ? null : suggestionDue ? dueSuggestion.photo : photos[(index + 1) % count] ?? null
    // The photos a swipe back or forward would show (see `step`), null where there is none.
    readonly property var previous: !canStep ? null : woven !== null ? listed : photoAt(index + count - 1)
    readonly property var following: !canStep ? null : photoAt(index + 1)
    readonly property bool cover: settings.fit === "cover"
    readonly property bool captions: settings.caption ?? true
    readonly property bool crossfade: settings.transition ?? true
    // The photos use the whole screen right now (switch, schedule and button). The zoom and the time over them count only there.
    readonly property bool fullscreen: settings.fullscreen_now ?? false
    readonly property bool zooms: fullscreen && (settings.fullscreen_zoom ?? true)
    readonly property bool showsTime: fullscreen && (settings.fullscreen_clock ?? false)
    readonly property int interval: Math.max(Style.slideshowMinInterval, (settings.interval_s ?? 10) * 1000)
    readonly property bool canStep: count > 1 && !pinned
    // Suggestions whose photo is in the list, in their order: {photo (entry of the list), line}.
    readonly property var suggestions: suggested(settings.suggestions, photos)
    // The suggestion the next automatic step shows, or null: none is due, or the only ones left
    // are the photo that is showing or the one that follows in the list anyway.
    readonly property var dueSuggestion: woven === null && canStep && stepsSinceSuggestion + 1 >= Style.suggestionEvery ? nextSuggestion() : null
    readonly property bool suggestionDue: dueSuggestion !== null

    // The photo that is showing could not be read and there is no other: the view loads it anew.
    signal retryRequested

    function photoAt(position: int): var {
        return count > 0 ? photos[position % count] ?? null : null;
    }

    function suggested(wanted: var, shown: var): var {
        if (!Array.isArray(wanted) || wanted.length === 0)
            return [];
        const byId = new Map(shown.map(photo => [photo.id, photo]));
        return wanted.filter(entry => byId.has(entry?.photo) && typeof entry.line === "string").map(entry => ({
                    "photo": byId.get(entry.photo),
                    "line": entry.line
                }));
    }

    // The first suggestion from the cursor on that would not show a photo twice in a row.
    function nextSuggestion(): var {
        const following = photos[(index + 1) % count]?.id;
        for (let offset = 0; offset < suggestions.length; offset++) {
            const position = (suggestionCursor + offset) % suggestions.length;
            const id = suggestions[position].photo.id;
            if (id !== listed?.id && id !== following)
                return Object.assign({
                    "position": position
                }, suggestions[position]);
        }
        return null;
    }

    // A step by hand. From a suggested photo, back returns to the photo before it and forward
    // goes on in the list.
    function step(direction: int) {
        if (!canStep)
            return;
        const back = woven !== null && direction < 0;
        // Only if there is one: setting it again would tell of a new photo that is the same.
        if (woven !== null)
            woven = null;
        if (!back)
            index = ((index + direction) % count + count) % count;
        else if (turn.running)
            turn.restart();
    }

    // A step by time: the suggested photo whose turn it is, otherwise the next one of the list.
    function advance() {
        if (!canStep || weave(dueSuggestion))
            return;
        stepsSinceSuggestion += 1;
        step(1);
    }

    // Shows a suggested photo (as `nextSuggestion` returns it) in place of the one of the list.
    // False if there is none to show.
    function weave(suggestion: var): bool {
        if (suggestion === null || !canStep)
            return false;
        suggestionCursor = suggestion.position + 1;
        stepsSinceSuggestion = 0;
        woven = Object.assign({}, suggestion.photo, {
            "line": suggestion.line
        });
        return true;
    }

    function imageUrl(photo: var, size: string): string {
        return !photo ? "" : serviceState.service + "/api/v2/photos/" + encodeURIComponent(photo.id) + "/image?size=" + size;
    }

    function noteShown() {
        unreadable = 0;
        retry.stop();
    }

    // The photo that is to show cannot be shown: try the next one, slowly once all have failed.
    // Where there is no other (a single or a pinned photo) the same one is tried again
    // (`retryRequested`), after a pause that grows with every failure in a row.
    function noteUnreadable() {
        unreadable += 1;
        if (!canStep)
            retry.interval = Math.min(Style.delayPhotoRetryMost, Style.delayPhotoRetry * Math.pow(2, unreadable - 1));
        else
            retry.interval = unreadable >= count ? Style.delayAllPhotosUnreadable : Style.delayUnreadablePhoto;
        retry.restart();
    }

    // A new list goes on with the photo that showed. If that one is gone (deleted), the photo that
    // followed it has moved up to its place: the slideshow goes on there, not at the first photo.
    onPhotosChanged: {
        const kept = photos.findIndex(photo => photo.id === keptId);
        index = pinnedIndex >= 0 ? pinnedIndex : kept >= 0 ? kept : index < count ? index : 0;
        keptId = photoAt(index)?.id ?? "";
        const still = woven === null ? null : photos.find(photo => photo.id === woven.id) ?? null;
        woven = still === null || pinnedIndex >= 0 ? null : Object.assign({}, still, {
            "line": woven.line
        });
    }
    onPinnedIndexChanged: {
        // Asked of the index itself: `pinned` may not have followed yet.
        if (pinnedIndex < 0)
            return;
        woven = null;
        index = pinnedIndex;
    }
    onIndexChanged: {
        keptId = photoAt(index)?.id ?? "";
        if (turn.running)
            turn.restart();
    }
    onPausedChanged: {
        if (!paused && canStep)
            afterPause.restart();
        else
            afterPause.stop();
    }

    Timer {
        id: turn

        objectName: "turn"
        interval: root.interval
        repeat: true
        running: root.visible && !root.paused && root.canStep && !root.busy
        onTriggered: root.advance()
    }

    Timer {
        id: afterPause

        interval: Style.delayAfterPause
        onTriggered: root.advance()
    }

    Timer {
        id: retry

        objectName: "retry"
        onTriggered: {
            if (root.canStep)
                root.step(1);
            else
                root.retryRequested();
        }
    }
}
