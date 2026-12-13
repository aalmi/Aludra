import QtQuick
import QtTest
import Frame

// The shader of the block `Sphere` really draws (run in a headless Wayland compositor with
// software GL): the map lies on the sphere the way `project` says, a tilted centre included, the
// lit and the unlit side differ, a map of the night shows on the unlit side, and without shaders
// the flat stand-in is there. The map sphere-day.png shows the four quarters of the world in
// plain colours: north-west red, north-east green, south-west blue, south-east yellow.
// sphere-night.png is magenta all over.
Rectangle {
    id: root

    width: 600
    height: 200
    color: Style.colorBackground

    Component.onCompleted: Device.pixelScale = 1
    GraphicsInfo.onApiChanged: Device.shadersAvailable = GraphicsInfo.api !== GraphicsInfo.Software

    // Lit from the right, the border of the shadow through the centre.
    Sphere {
        id: half

        width: 200
        height: 200
        source: Qt.resolvedUrl("sphere-day.png")
        lightDirection: Qt.vector3d(1, 0, 0)
        shadeFloor: 1
        unlitShare: Qt.vector3d(0, 0, 0)
    }

    // The same with a map of the night.
    Sphere {
        id: withNight

        x: 200
        width: 200
        height: 200
        source: Qt.resolvedUrl("sphere-day.png")
        nightSource: Qt.resolvedUrl("sphere-night.png")
        lightDirection: half.lightDirection
        shadeFloor: 1
    }

    // Seen from above a place in the north-east, lit from the front.
    Sphere {
        id: tilted

        x: 400
        width: 200
        height: 200
        source: Qt.resolvedUrl("sphere-day.png")
        centerLatitude: 35
        centerLongitude: 25
        shadeFloor: 1
    }

    TestCase {
        name: "Sphere"
        when: windowShown

        function colourAt(image: var, part: Item, x: real, y: real): var {
            const pixel = image.pixel(Math.round(part.x + x), Math.round(part.y + y));
            return [pixel.r, pixel.g, pixel.b].map(value => Math.round(value * 10) / 10);
        }

        // The colour the picture has where a point of the map lies on `part`.
        function colourOf(image: var, part: Sphere, latitude: real, longitude: real): var {
            const place = part.project(latitude, longitude);
            verify(place.visible);
            return colourAt(image, part, place.x, place.y);
        }

        function init() {
            verify(Device.shadersAvailable, "this test needs a renderer with shaders");
            tryVerify(() => half.ready && withNight.ready && tilted.ready);
            wait(200);
        }

        function test_lit_and_unlit_side_differ() {
            const image = grabImage(root);
            // The upper half shows the north: red in the west, green in the east.
            compare(colourAt(image, half, 150, 60), [0, 1, 0], "the lit side shows the map");
            compare(colourAt(image, half, 50, 60), [0, 0, 0], "the unlit side is dark");
            compare(colourAt(image, half, 150, 140), [1, 1, 0]);
            compare(colourAt(image, half, 3, 3), [0, 0, 0], "outside the disc nothing is drawn");
        }

        function test_map_of_the_night_shows_on_the_unlit_side() {
            const image = grabImage(root);
            compare(colourAt(image, withNight, 50, 60), [1, 0, 1]);
            compare(colourAt(image, withNight, 50, 140), [1, 0, 1]);
            compare(colourAt(image, withNight, 150, 60), [0, 1, 0], "the lit side keeps the map of the day");
        }

        function test_map_lies_where_the_projection_says() {
            const image = grabImage(root);
            // Around the point where the four quarters meet, and far from it.
            compare(colourOf(image, tilted, 6, -6), [1, 0, 0]);
            compare(colourOf(image, tilted, 6, 6), [0, 1, 0]);
            compare(colourOf(image, tilted, -6, -6), [0, 0, 1]);
            compare(colourOf(image, tilted, -6, 6), [1, 1, 0]);
            compare(colourOf(image, tilted, 80, 100), [0, 1, 0]);
            compare(colourOf(image, tilted, 35, 25), [0, 1, 0], "the centre");
            compare(colourAt(image, tilted, 100, 100), [0, 1, 0]);
            verify(!tilted.project(-80, 25).visible, "the south pole is turned away");
        }

        function test_turning_moves_the_map() {
            tilted.centerLongitude = -100;
            wait(200);
            const image = grabImage(root);
            compare(colourAt(image, tilted, 100, 100), [1, 0, 0], "the centre lies in the north-west now");
            tilted.centerLongitude = 25;
        }

        function test_maps_loaded_smaller_lie_where_they_lay() {
            // The map of 64 x 32 loaded at a quarter of its size, as a small sphere asks for it.
            // Looked at more than one of its coarser columns away from where the colours meet.
            tilted.mapSourceSize = Qt.size(16, 8);
            tryVerify(() => tilted.ready);
            wait(200);
            const image = grabImage(root);
            compare(colourOf(image, tilted, 30, -30), [1, 0, 0]);
            compare(colourOf(image, tilted, 30, 30), [0, 1, 0]);
            compare(colourOf(image, tilted, -10, -40), [0, 0, 1]);
            compare(colourOf(image, tilted, -20, 30), [1, 1, 0]);
            compare(colourAt(image, tilted, 100, 100), [0, 1, 0], "the centre");
            tilted.mapSourceSize = Qt.size(0, 0);
            tryVerify(() => tilted.ready);
        }

        function test_rows_are_blended_only_when_asked() {
            // The equator of the map lies between its rows: the north-west is red, the south-west
            // blue. The nearest row shows one of them, blended rows show both halves mixed.
            tilted.centerLatitude = 0;
            tilted.centerLongitude = -45;
            wait(200);
            compare(colourAt(grabImage(root), tilted, 100, 100), [0, 0, 1], "the nearest row");
            tilted.smoothRows = true;
            wait(200);
            compare(colourAt(grabImage(root), tilted, 100, 100), [0.5, 0, 0.5], "both rows");
            compare(colourOf(grabImage(root), tilted, 30, -60), [1, 0, 0], "inside a quarter the map is as it was");
            tilted.smoothRows = false;
            tilted.centerLatitude = 35;
            tilted.centerLongitude = 25;
        }

        function test_without_shaders_the_stand_in_shows() {
            Device.shadersAvailable = false;
            verify(!half.ready);
            wait(200);
            let image = grabImage(root);
            const lit = [Style.colorSphereLit.r, Style.colorSphereLit.g, Style.colorSphereLit.b].map(value => Math.round(value * 10) / 10);
            const dark = [Style.colorSphereDark.r, Style.colorSphereDark.g, Style.colorSphereDark.b].map(value => Math.round(value * 10) / 10);
            compare(colourAt(image, half, 150, 100), lit, "lit from the right");
            compare(colourAt(image, half, 50, 100), dark);
            compare(colourAt(image, tilted, 100, 100), lit, "lit from the front");
            half.lightDirection = Qt.vector3d(0, 1, -1);
            wait(200);
            image = grabImage(root);
            compare(colourAt(image, half, 100, 8), lit, "a crescent on top");
            compare(colourAt(image, half, 100, 100), dark);
            compare(colourAt(image, half, 100, 190), dark);
            half.lightDirection = Qt.vector3d(1, 0, 0);
            Device.shadersAvailable = true;
            tryVerify(() => half.ready);
        }
    }
}
