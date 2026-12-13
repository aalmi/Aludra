import QtQuick

// A rough answer to "what lies below the sun right now": the belt between the tropics, the only
// part of the earth the sun ever stands above, cut into boxes of whole degrees. The first box
// that holds the point names it. What no box holds is one of the three oceans, by its longitude.
// Good enough for a sentence, not for a border.
QtObject {
    // [south, west, north, east, region]. A region is a key of `EarthWords.regions`.
    readonly property var boxes: [[8, -106, 24, -83, "central_america"], [10, -83, 24, -60, "caribbean"], [-24, -81, 12, -50, "south_america"], [-24, -50, 0, -40, "south_america"], [-18, -40, -3, -35, "south_america"], [5, -17, 24, 37, "africa"], [0, 37, 12, 51, "africa"], [-24, 12, 5, 40, "africa"], [12, 43, 24, 59, "arabia"], [-24, 43, -12, 50, "madagascar"], [8, 72, 24, 80, "india"], [18, 80, 24, 92, "india"], [8, 92, 24, 127, "southeast_asia"], [-10, 95, 8, 141, "indonesia"], [-11, 141, -1, 151, "new_guinea"], [-24, 113, -11, 153, "australia"]]
    // Where no box applies: the Atlantic from this longitude to the next, then the Indian Ocean,
    // and the Pacific on the rest of the way round.
    readonly property real atlanticWest: -70
    readonly property real indianWest: 20
    readonly property real pacificWest: 120

    function regionAt(latitude: real, longitude: real): string {
        const box = boxes.find(entry => latitude >= entry[0] && latitude < entry[2] && longitude >= entry[1] && longitude < entry[3]);
        if (box !== undefined)
            return box[4];
        if (longitude >= atlanticWest && longitude < indianWest)
            return "atlantic";
        return longitude >= indianWest && longitude < pacificWest ? "indian_ocean" : "pacific";
    }
}
