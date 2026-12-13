import QtQuick
import Frame

// The weather as a sky behind card and large view, in the manner of a weather app: gradient for
// weather and time of day, sun or moon and stars, drifting clouds, rain and snow slanted by the
// wind, fog, soft lightning (WeatherScene.qml says what, shaders/sky_clouds.frag draws the clouds
// at half the resolution, shaders/sky.frag everything at full resolution on top of them).
// It moves only while `moving`: endlessly in the large view, once for a few seconds in the card
// each time it may move again or the weather changes, then it stands still. Where shaders do not
// draw, a still gradient stands in. Checks and reference pictures stop the clock of the device.
// The sky then stands still as well.
// The sky is a picture: it is not mirrored for a language written from right to left.
Item {
    id: root

    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    required property WeatherLook look
    required property WeatherScene scene
    property real radius: 0
    // Whether the sky may move now (in view and wanted by the settings).
    property bool moving: false
    // Keeps moving while it may, instead of playing once.
    property bool endless: false
    readonly property bool shaded: Device.shadersAvailable
    readonly property bool playing: moving && shaded && isNaN(Device.frozenNowMs)
    readonly property WeatherClock clock: clock
    readonly property real seconds: clock.seconds
    readonly property real shorter: Math.min(width, height)
    readonly property real fullTurn: 2 * Math.PI
    // Where sun and moon stand, in points.
    readonly property point lightAt: Qt.point(width * look.skyLightAt[0], shorter * look.skyLightAt[1])
    readonly property real tile: look.skyCloudTile
    // How far the wind has moved clouds and fog, in points. Only shares of it reach the shader.
    readonly property real drift: seconds * scene.drift
    readonly property var rainLayers: look.skyRain
    readonly property var snowLayers: look.skySnow
    readonly property real snowDrift: scene.tilt * look.skySnowDrift
    readonly property vector2d fallenFar: fallen(snowLayers[0], snowDrift)
    readonly property vector2d fallenMiddle: fallen(snowLayers[1], snowDrift)

    // The share of a period that has passed, from 0 to 1, for a value that keeps growing (or
    // falling). The shader only ever sees such shares, never the time itself.
    function cycle(value: real, period: real): real {
        const share = value / period;
        return share - Math.floor(share);
    }

    // An angle from 0 to 2 pi that turns at `rate` radians per second.
    function turned(rate: real): real {
        return cycle(seconds * rate, fullTurn) * fullTurn;
    }

    // How far a layer of flakes [cell, radius, opacity, speed] has drifted and fallen, in cells,
    // wrapped where the flakes repeat. `sideways` is the drift per point of fall.
    function fallen(layer: var, sideways: real): vector2d {
        const cells = look.skySnowCells;
        const fall = seconds * layer[3] / layer[0];
        return Qt.vector2d(cycle(fall * sideways, cells) * cells, cycle(fall, cells) * cells);
    }

    // How far a layer of rain [spacing, length, period, opacity, speed] has fallen, as a share of
    // its period.
    function fall(layer: var): real {
        return cycle(seconds * layer[4], layer[2]);
    }

    function four(values: var): vector4d {
        return Qt.vector4d(values[0], values[1], values[2], values[3]);
    }

    // Brightness of lightning at a time: now and then one soft flash with a weaker second one.
    // Whether a round of `skyFlashEveryMs` has a flash, and when in it, is a fixed pseudo-random
    // number of the round (the usual sine hash), so the same time always looks the same.
    function flashAt(time: real): real {
        const every = look.skyFlashEveryMs / 1000;
        const round = Math.floor(time / every);
        const chance = cycle(Math.sin(round * 12.9898) * 43758.5453, 1);
        if (chance > look.skyFlashChance)
            return 0;
        const since = (time - (round + cycle(chance * 7.31, 1) / 2) * every) * 1000;
        return pulse(since) + pulse(since - 2 * look.skyFlashRiseMs) / 2;
    }

    // One flash: rises in `skyFlashRiseMs`, then fades to 5 % (e to the -3) in `skyFlashFadeMs`.
    function pulse(ms: real): real {
        if (ms < 0)
            return 0;
        return ms < look.skyFlashRiseMs ? ms / look.skyFlashRiseMs : Math.exp(-3 * (ms - look.skyFlashRiseMs) / look.skyFlashFadeMs);
    }

    function play() {
        if (playing)
            clock.play();
    }

    onPlayingChanged: play()

    Connections {
        target: root.scene

        function onSignatureChanged() {
            root.play();
        }
    }

    WeatherClock {
        id: clock

        objectName: "skyClock"
        running: root.playing
        endless: root.endless
        stepMs: root.look.skyStepMs
        playMs: root.look.skyPlayMs
        easeInMs: root.look.skyEaseInMs
        easeOutMs: root.look.skyEaseOutMs
    }

    Rectangle {
        objectName: "standIn"
        anchors.fill: parent
        visible: !root.shaded || noise.status !== Image.Ready
        radius: root.radius
        gradient: Gradient {
            GradientStop {
                position: 0
                color: root.scene.skyTop
            }
            GradientStop {
                position: 1
                color: root.scene.skyBottom
            }
        }
    }

    // Soft noise that tiles without a seam, for clouds and fog (made by tests/sky_noise.py).
    Image {
        id: noise

        source: Qt.resolvedUrl("assets/sky-noise.png")
        asynchronous: true
        visible: false
    }

    // The clouds, drawn at a fraction of the resolution into a texture of their own: they are soft,
    // and they are the most work of the sky (six reads of the noise per pixel). Drawn only where
    // the sky has clouds.
    ShaderEffect {
        id: cloudPass

        readonly property Item cloudNoise: noise
        readonly property real farScale: root.look.skyCloudFarScale
        readonly property vector2d area: Qt.vector2d(width, height)
        readonly property vector4d clouds: sky.clouds
        readonly property vector4d cloudShift: Qt.vector4d(root.cycle(-root.drift * root.look.skyCloudFarPace, root.tile * farScale), 0, root.cycle(-root.drift, root.tile), 0)

        anchors.fill: parent
        visible: sky.visible && root.scene.clouds > 0
        blending: false
        fragmentShader: "shaders/sky_clouds.frag.qsb"
    }

    ShaderEffectSource {
        id: cloudField

        readonly property real share: root.look.skyCloudResolution * Device.pixelScale

        sourceItem: cloudPass
        hideSource: true
        visible: false
        smooth: true
        textureSize: Qt.size(Math.max(1, Math.ceil(root.width * share)), Math.max(1, Math.ceil(root.height * share)))
    }

    ShaderEffect {
        id: sky

        readonly property Item cloudNoise: noise
        readonly property Item cloudField: cloudField
        readonly property real pixelsPerPoint: Device.pixelScale
        readonly property real corner: root.radius
        readonly property real particles: root.look.skyRestParticles + (1 - root.look.skyRestParticles) * root.clock.motion
        readonly property real flash: root.scene.lightning * root.clock.motion * root.look.skyFlashStrength * root.flashAt(root.seconds)
        readonly property real cells: root.look.skySnowCells
        readonly property vector2d area: Qt.vector2d(width, height)
        readonly property color skyTop: root.scene.skyTop
        readonly property color skyBottom: root.scene.skyBottom
        readonly property vector4d sun: Qt.vector4d(root.lightAt.x, root.lightAt.y, root.shorter * root.look.skySunRadius, root.scene.sun)
        readonly property vector4d sunGlow: Qt.vector4d(root.scene.sunGlow.r, root.scene.sunGlow.g, root.scene.sunGlow.b, root.look.skySunRays)
        readonly property vector4d sunRays: Qt.vector4d(root.look.skySunRayCount, root.turned(root.look.skySunRayTurn), root.look.skySunRayReach, root.look.skySunGlowWidth)
        readonly property vector4d moon: Qt.vector4d(root.lightAt.x, root.lightAt.y, root.shorter * root.look.skyMoonRadius, root.scene.moon)
        readonly property vector4d moonLight: Qt.vector4d(root.scene.moonSide * Math.sin(root.scene.moonPhase), -Math.cos(root.scene.moonPhase), root.look.skyMoonEarthshine, root.look.skyMoonGlow)
        readonly property vector4d stars: Qt.vector4d(root.look.skyStarShare * root.scene.stars, root.turned(root.look.skyStarTwinkle), root.look.skyStarCell, root.look.skyStarRadius)
        readonly property vector4d clouds: Qt.vector4d(root.scene.clouds, root.look.skyCloudOpacity, root.tile, root.scene.kind.cloudsBottom)
        readonly property color cloudLight: root.scene.cloudLight
        readonly property color cloudShade: root.scene.cloudShade
        readonly property vector4d fog: Qt.vector4d(root.scene.fog, root.cycle(-root.drift * root.look.skyFogPace, 2 * root.tile), root.tile, root.look.skyFogTop)
        readonly property vector4d rain: Qt.vector4d(root.scene.rain, root.scene.tilt, 0, 0)
        readonly property vector4d rainShift: Qt.vector4d(root.fall(root.rainLayers[0]), root.fall(root.rainLayers[1]), root.fall(root.rainLayers[2]), root.fall(root.look.skyHail))
        readonly property vector4d rainFar: root.four(root.rainLayers[0])
        readonly property vector4d rainMiddle: root.four(root.rainLayers[1])
        readonly property vector4d rainNear: root.four(root.rainLayers[2])
        readonly property color rainColor: root.look.skyRainColor
        readonly property vector4d snow: Qt.vector4d(root.scene.snow, root.scene.hail, root.turned(root.look.skySnowSwayRate), root.look.skySnowSway)
        readonly property vector4d snowShiftFar: Qt.vector4d(root.fallenFar.x, root.fallenFar.y, root.fallenMiddle.x, root.fallenMiddle.y)
        readonly property vector2d snowShiftNear: root.fallen(root.snowLayers[2], root.snowDrift)
        readonly property vector4d snowFar: root.four(root.snowLayers[0])
        readonly property vector4d snowMiddle: root.four(root.snowLayers[1])
        readonly property vector4d snowNear: root.four(root.snowLayers[2])
        readonly property vector4d hailLayer: root.four(root.look.skyHail)
        readonly property vector4d scrim: root.four(root.look.skyScrim)

        anchors.fill: parent
        visible: root.shaded && noise.status === Image.Ready
        fragmentShader: "shaders/sky.frag.qsb"
    }
}
