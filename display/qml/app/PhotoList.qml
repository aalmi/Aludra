import QtQuick
import Frame
import "Http.js" as Http

// The list of photos (`GET /api/v2/photos`), read again whenever the service reports a new
// revision of it, and put into the order of the slideshow. A list that could not be fetched is
// asked for again, with growing pauses, until it arrives. The pages are counted by what the
// service says (`total`), not by how full a page is: it leaves out a photo that has just
// vanished, and a page that is short for that reason is not the last.
Item {
    id: root

    property ServiceState serviceState
    // Counted on from a number of seconds, as the revision of the state (ServiceState.qml).
    readonly property double revision: serviceState.slideshow.photos?.revision ?? -1
    readonly property bool shuffle: serviceState.slideshow.shuffle ?? false
    // Photos in the order they are shown: {id, taken, place, width, height}.
    property var photos: []
    // True once a list has arrived (it may be empty).
    property bool loaded: false

    property var listed: []
    property int request: 0
    // Fetches of the list that failed in a row.
    property int failures: 0
    // Photos asked for at a time (a test asks for fewer).
    property int pageSize: 500
    readonly property int maxPhotos: 20000
    readonly property int maxResponseChars: 2000000

    function reload() {
        retry.stop();
        request += 1;
        if (revision >= 0)
            loadPage(request, 0, []);
    }

    // The pause before the next try after `count` failures in a row.
    function retryDelay(count: int): int {
        return Math.min(Style.delayPhotoListRetryMost, Style.delayPhotoListRetry * Math.pow(2, Math.max(0, count - 1)));
    }

    function failed() {
        failures += 1;
        retry.interval = retryDelay(failures);
        retry.restart();
    }

    function loadPage(mine: int, offset: int, collected: var) {
        const url = serviceState.service + "/api/v2/photos?offset=" + offset + "&limit=" + pageSize;
        Http.request("GET", url, null, maxResponseChars, (error, answer) => {
            if (mine !== root.request)
                return;
            if (error !== null) {
                console.warn("photos: list not available (" + error + "), keeping the last list and asking again");
                root.failed();
                return;
            }
            const page = (Array.isArray(answer) ? answer : answer?.photos ?? []).filter(photo => typeof photo?.id === "string");
            const all = collected.concat(page);
            const next = offset + root.pageSize;
            if (root.moreAfter(answer, page.length, next))
                root.loadPage(mine, next, all);
            else
                root.accept(all.slice(0, root.maxPhotos));
        });
    }

    // Whether the list goes on at `next` after a page with `count` usable photos. An answer
    // without a number of all photos is judged by its page: a full one is not the last.
    function moreAfter(answer: var, count: int, next: int): bool {
        if (next >= maxPhotos)
            return false;
        const total = answer?.total;
        return typeof total === "number" ? next < total : count === pageSize;
    }

    function accept(all: var) {
        failures = 0;
        listed = all;
        arrange(true);
        loaded = true;
    }

    // Puts `listed` into the order of the slideshow. Shuffled, a new list of the same photos
    // (`keep`: a photo was added, deleted or got a caption) keeps the order the slideshow is going
    // through, so that photos already seen in this round do not come again. Only the new ones are
    // mixed in at random places.
    function arrange(keep: bool) {
        if (!shuffle)
            photos = listed.slice();
        else if (keep && photos.length > 0)
            photos = mixedIn(listed, photos);
        else
            photos = shuffled(listed);
    }

    function shuffled(entries: var): var {
        const next = entries.slice();
        for (let i = next.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [next[i], next[j]] = [next[j], next[i]];
        }
        return next;
    }

    // The entries of `entries` that `order` holds as well, in its order, and the others at random
    // places in between (each place equally likely, in one pass also for a long list).
    function mixedIn(entries: var, order: var): var {
        const byId = new Map(entries.map(photo => [photo.id, photo]));
        const kept = order.map(photo => byId.get(photo.id)).filter(photo => photo !== undefined);
        const keptIds = new Set(kept.map(photo => photo.id));
        const fresh = shuffled(entries.filter(photo => !keptIds.has(photo.id)));
        const merged = [];
        let k = 0;
        let f = 0;
        while (k < kept.length || f < fresh.length) {
            const freshLeft = fresh.length - f;
            const takeFresh = Math.random() * (kept.length - k + freshLeft) < freshLeft;
            merged.push(takeFresh ? fresh[f++] : kept[k++]);
        }
        return merged;
    }

    onRevisionChanged: reload()
    onShuffleChanged: arrange(false)

    Timer {
        id: retry

        onTriggered: root.reload()
    }
}
