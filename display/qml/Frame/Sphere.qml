import QtQuick

// A map on a sphere: turned so that a chosen point faces the viewer and lit from one direction,
// with a soft border between the lit and the unlit side (a moon with its phase, an earth with day
// and night). Drawn by a fragment shader as a disc in the middle of the item, as large as fits.
// Where shaders do not draw or a map has not loaded, a flat disc in two colours stands in by
// itself (`LitDisc`). `ready` says which of the two shows.
// Marks and tracks are plain items laid over it by whoever uses it, placed with `project`.
// The block does not move: whoever turns it changes `centerLongitude`, only while in view, and
// owes the measurement on the device that every lasting movement needs.
Item {
    id: root

    // The map of the surface in equirectangular projection (longitude -180 to 180 from left to
    // right, north on top), at most 2048 wide. A file beside the QML file that uses the block is
    // named with `Qt.resolvedUrl("assets/map.jpg")`.
    property url source
    // Optionally a second map of the same projection that shows on the unlit side (the lights of
    // the cities). Without it the unlit side shows the dimmed map of the surface.
    property url nightSource
    // The size the maps are loaded at (they keep their shape and are never enlarged). A sphere
    // that is drawn small names it, so that its maps cost no more memory than it shows and are
    // not sampled far too coarsely. 0 x 0 loads them as they are.
    property size mapSourceSize: Qt.size(0, 0)
    // Blend the rows of the maps as well as their columns: a sphere that is zoomed in or tilted
    // shows no steps along its parallels then, at the price of twice the reads of a map per pixel.
    // Off, the nearest row is taken (the moon, which only turns round its axis).
    property bool smoothRows: false
    // The point of the map that faces the viewer, in degrees (north and east positive).
    property real centerLongitude: 0
    property real centerLatitude: 0
    // Towards the light, as the viewer sees it: x right, y up, z towards the viewer (any length).
    // `lightFrom` gives it for a light that stands above a point of the map.
    property vector3d lightDirection: Qt.vector3d(0, 0, 1)
    // How the sphere is lit. What the values mean stands at their defaults in `Style`.
    property real terminatorOffset: Style.sphereTerminatorOffset
    property real terminatorSoftness: Style.sphereTerminatorSoftness
    property real litGamma: Style.sphereLitGamma
    property real litGain: Style.sphereLitGain
    property real shadeFloor: Style.sphereShadeFloor
    property real shadeCurve: Style.sphereShadeCurve
    // Red, green and blue from 0 to 1 each. Factors of the shader, not colours of the palette.
    property vector3d unlitTint: Style.sphereUnlitTint
    property vector3d unlitShare: nightGiven ? Style.sphereNightShare : Style.sphereUnlitShare
    // The two colours of the stand-in.
    property color colorLit: Style.colorSphereLit
    property color colorDark: Style.colorSphereDark

    readonly property bool nightGiven: nightSource.toString() !== ""
    // The shader shows. Otherwise the stand-in does.
    readonly property bool ready: Device.shadersAvailable && surface.status === Image.Ready && (!nightGiven || night.status === Image.Ready)
    readonly property real diameter: Math.max(0, Math.min(width, height))

    // A point of the map as the viewer sees it on a sphere of radius 1: x right, y up, z towards
    // the viewer (above 0 on the side that faces the viewer).
    function toView(latitude: real, longitude: real): vector3d {
        const north = latitude * Math.PI / 180;
        const east = (longitude - centerLongitude) * Math.PI / 180;
        const tilt = centerLatitude * Math.PI / 180;
        const up = Math.sin(north);
        const near = Math.cos(north) * Math.cos(east);
        return Qt.vector3d(Math.cos(north) * Math.sin(east), up * Math.cos(tilt) - near * Math.sin(tilt), up * Math.sin(tilt) + near * Math.cos(tilt));
    }

    // The `lightDirection` of a light that stands straight above a point of the map (for the sun:
    // the point where it is in the zenith), as the sphere is turned now.
    function lightFrom(latitude: real, longitude: real): vector3d {
        return toView(latitude, longitude);
    }

    // Where a point of the map lies in this item: {x, y, visible}. `visible` is false on the far
    // side, where a mark must not be drawn.
    function project(latitude: real, longitude: real): var {
        const seen = toView(latitude, longitude);
        return {
            "x": width / 2 + seen.x * diameter / 2,
            "y": height / 2 - seen.y * diameter / 2,
            "visible": seen.z > 0
        };
    }

    Image {
        id: surface

        source: root.source
        sourceSize: root.mapSourceSize
        asynchronous: true
        visible: false
    }

    Image {
        id: night

        source: root.nightSource
        sourceSize: root.mapSourceSize
        asynchronous: true
        visible: false
    }

    ShaderEffect {
        readonly property Item surface: surface
        // A sampler needs a texture also while it is not looked at.
        readonly property Item night: root.nightGiven ? night : surface
        readonly property real nightShown: root.nightGiven ? 1 : 0
        readonly property real smoothRows: root.smoothRows ? 1 : 0
        readonly property real turn: root.centerLongitude / 360
        readonly property vector2d tilt: Qt.vector2d(Math.sin(root.centerLatitude * Math.PI / 180), Math.cos(root.centerLatitude * Math.PI / 180))
        readonly property real diameterPixels: width * Device.pixelScale
        readonly property vector2d mapSize: Qt.vector2d(surface.implicitWidth, surface.implicitHeight)
        readonly property vector2d nightSize: Qt.vector2d(night.implicitWidth, night.implicitHeight)
        readonly property vector2d terminator: Qt.vector2d(root.terminatorOffset, root.terminatorSoftness)
        readonly property vector2d lit: Qt.vector2d(root.litGamma, root.litGain)
        readonly property vector2d shade: Qt.vector2d(root.shadeFloor, root.shadeCurve)
        readonly property vector3d light: root.lightDirection.normalized()
        readonly property vector3d unlitTint: root.unlitTint
        readonly property vector3d unlitShare: root.unlitShare

        x: (root.width - root.diameter) / 2
        y: (root.height - root.diameter) / 2
        width: root.diameter
        height: root.diameter
        visible: root.ready
        fragmentShader: "shaders/sphere.frag.qsb"
    }

    LitDisc {
        objectName: "standIn"
        x: (root.width - root.diameter) / 2
        y: (root.height - root.diameter) / 2
        width: root.diameter
        height: root.diameter
        visible: !root.ready
        lightDirection: root.lightDirection
        colorLit: root.colorLit
        colorDark: root.colorDark
    }
}
