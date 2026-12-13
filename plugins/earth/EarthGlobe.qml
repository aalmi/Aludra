import QtQuick
import Frame

// The earth as it is lit right now: the block `Sphere` with the map of the day and the map of
// the lights of the night, turned to the place of the frame, the sun where the model says, and
// a mark at the place. It stands still: its picture changes only when the model moves the sun
// (once a minute) or when whoever uses it changes `turned` or `tilted`.
Item {
    id: root

    required property EarthLook look
    required property EarthModel earth
    // How far the globe is turned away from its place, in degrees to the east.
    property real turned: 0
    // How far it is tilted away from its place, in degrees to the north.
    property real tilted: 0
    property real markSize: look.markSize
    // Blend the rows of the maps too (Sphere): for a globe that is zoomed or tilted.
    property bool smoothRows: false
    // The size the maps are loaded at. 0 x 0 loads them as they are.
    property size mapSourceSize: Qt.size(0, 0)

    readonly property real diameter: sphere.diameter
    readonly property real centerLatitude: sphere.centerLatitude
    readonly property real centerLongitude: sphere.centerLongitude
    readonly property vector3d lightDirection: sphere.lightDirection
    // Where the place of the frame lies on the item: {x, y, visible}.
    readonly property var mark: sphere.project(earth.placeLatitude, earth.placeLongitude)
    readonly property bool markShown: earth.placeKnown && mark.visible
    readonly property real homeLatitude: earth.placeKnown ? Math.max(-look.tiltLimit, Math.min(look.tiltLimit, earth.placeLatitude)) : look.homeLatitude
    readonly property real degreesPerRadian: 180 / Math.PI

    // The point of the map below a point of the item: {latitude, longitude, visible}. `visible` is
    // false beside the disc.
    function unproject(x: real, y: real): var {
        const right = (x - width / 2) / (diameter / 2);
        const up = (height / 2 - y) / (diameter / 2);
        const rest = 1 - right * right - up * up;
        if (diameter <= 0 || rest < 0)
            return {
                "latitude": 0,
                "longitude": 0,
                "visible": false
            };
        const near = Math.sqrt(rest);
        const tilt = sphere.centerLatitude / degreesPerRadian;
        const north = up * Math.cos(tilt) + near * Math.sin(tilt);
        const front = near * Math.cos(tilt) - up * Math.sin(tilt);
        return {
            "latitude": Math.asin(Math.max(-1, Math.min(1, north))) * degreesPerRadian,
            "longitude": earth.wrapped(sphere.centerLongitude + Math.atan2(right, front) * degreesPerRadian),
            "visible": true
        };
    }

    Sphere {
        id: sphere

        // A picture of the earth: the same in every language, never mirrored. Set here, not on
        // the globe, whose own anchors follow the side its place takes in the layout.
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        anchors.fill: parent
        source: Qt.resolvedUrl("assets/earth-day.jpg")
        nightSource: Qt.resolvedUrl("assets/earth-night.jpg")
        mapSourceSize: root.mapSourceSize
        smoothRows: root.smoothRows
        centerLatitude: Math.max(-root.look.latitudeLimit, Math.min(root.look.latitudeLimit, root.homeLatitude + root.tilted))
        centerLongitude: (root.earth.placeKnown ? root.earth.placeLongitude : root.look.homeLongitude) + root.turned
        // Without a known sun the whole face is lit.
        lightDirection: root.earth.sunKnown ? lightFrom(root.earth.sunLatitude, root.earth.sunLongitude) : Qt.vector3d(0, 0, 1)
        terminatorOffset: root.look.terminatorOffset
        terminatorSoftness: root.look.terminatorSoftness
        litGamma: root.look.litGamma
        litGain: root.look.litGain
        shadeFloor: root.look.shadeFloor
        shadeCurve: root.look.shadeCurve
        unlitTint: root.look.nightTint
        unlitShare: root.look.nightShare
        colorLit: root.look.colorDay
        colorDark: root.look.colorNight
    }

    Rectangle {
        objectName: "mark"
        visible: root.markShown
        x: root.mark.x - width / 2
        y: root.mark.y - height / 2
        width: root.markSize
        height: root.markSize
        radius: width / 2
        color: root.look.colorMark
        border.width: root.look.markRim
        border.color: root.look.colorMarkRim
    }
}
