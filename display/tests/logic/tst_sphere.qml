import QtQuick
import QtTest
import Frame

// The sphere (Sphere) where no shader draws: where a point of the map lies on it (centre, limb,
// far side, with a tilted centre), the light that stands above a point of the map, and the flat
// stand-in with the phase the light gives. That the shader draws: tests/gpu/tst_sphere.qml.
Item {
    id: root

    width: 400
    height: 200

    Sphere {
        id: sphere

        width: 200
        height: 200
    }

    TestCase {
        name: "SphereMarks"
        when: windowShown

        function init() {
            failOnWarning(/.?/);
            Device.shadersAvailable = false;
            sphere.width = 200;
            sphere.centerLatitude = 0;
            sphere.centerLongitude = 0;
            sphere.lightDirection = Qt.vector3d(0, 0, 1);
        }

        function cleanup() {
            Device.shadersAvailable = true;
        }

        function near(actual: var, x: real, y: real, visible: bool) {
            fuzzyCompare(actual.x, x, 0.01);
            fuzzyCompare(actual.y, y, 0.01);
            compare(actual.visible, visible);
        }

        function test_centre_of_the_sphere_is_the_point_that_faces_the_viewer() {
            near(sphere.project(0, 0), 100, 100, true);
            sphere.centerLatitude = 52.5;
            sphere.centerLongitude = -122.4;
            near(sphere.project(52.5, -122.4), 100, 100, true);
        }

        function test_points_up_to_the_limb_are_visible_and_those_behind_it_are_not() {
            // East is right, north is up.
            near(sphere.project(0, 30), 150, 100, true);
            near(sphere.project(30, 0), 100, 50, true);
            near(sphere.project(0, 89), 100 + 100 * Math.sin(89 * Math.PI / 180), 100, true);
            near(sphere.project(0, 91), 100 + 100 * Math.sin(89 * Math.PI / 180), 100, false);
            near(sphere.project(-89, 0), 100, 100 + 100 * Math.sin(89 * Math.PI / 180), true);
            near(sphere.project(0, 180), 100, 100, false);
            near(sphere.project(0, -150), 50, 100, false);
        }

        function test_tilted_centre_shows_one_pole_and_hides_the_other() {
            sphere.centerLatitude = 50;
            sphere.centerLongitude = 10;
            const cosine = Math.cos(50 * Math.PI / 180);
            const sine = Math.sin(50 * Math.PI / 180);
            near(sphere.project(90, 0), 100, 100 - 100 * cosine, true);
            near(sphere.project(-90, 0), 100, 100 + 100 * cosine, false);
            // The equator below the centre, and the point opposite the centre.
            near(sphere.project(0, 10), 100, 100 + 100 * sine, true);
            near(sphere.project(-50, -170), 100, 100, false);
            // A quarter of a turn to the east at the equator lies on the right limb.
            near(sphere.project(0, 100), 200, 100, sphere.project(0, 100).visible);
            verify(sphere.project(0, 99).visible);
            verify(!sphere.project(0, 101).visible);
        }

        function test_disc_is_as_large_as_fits_and_stands_in_the_middle() {
            sphere.width = 300;
            compare(sphere.diameter, 200);
            near(sphere.project(0, 0), 150, 100, true);
            near(sphere.project(0, 30), 200, 100, true);
            const standIn = findChild(sphere, "standIn");
            compare([standIn.x, standIn.y, standIn.width, standIn.height], [50, 0, 200, 200]);
        }

        function test_light_from_a_point_of_the_map_follows_the_centre() {
            const direction = (latitude, longitude) => {
                const found = sphere.lightFrom(latitude, longitude);
                return [found.x, found.y, found.z].map(value => Math.round(value * 1000) / 1000 + 0);
            };
            compare(direction(0, 0), [0, 0, 1]);
            compare(direction(0, 90), [1, 0, 0]);
            compare(direction(90, 0), [0, 1, 0]);
            sphere.centerLongitude = 90;
            compare(direction(0, 0), [-1, 0, 0]);
            compare(direction(0, 90), [0, 0, 1]);
            sphere.centerLatitude = 90;
            // Seen from above the north pole, the light over the equator comes from below.
            compare(direction(0, 90), [0, -1, 0]);
            compare(direction(90, 0), [0, 0, 1]);
        }

        // The numbers of the path of the lit part: the first horn, both arcs, back to the horn.
        function litPath(standIn: Item): var {
            const shape = standIn.data[1].pathElements[0].path;
            return shape.match(/-?[0-9.]+(e-?[0-9]+)?/g).map(Number);
        }

        function test_without_shaders_a_flat_disc_stands_in() {
            const standIn = findChild(sphere, "standIn");
            verify(!sphere.ready);
            verify(standIn.visible);
            compare(standIn.colorLit, Style.colorSphereLit);
            compare(standIn.colorDark, Style.colorSphereDark);
            sphere.colorLit = "#ff0000";
            compare(standIn.colorLit, "#ff0000");
            sphere.colorLit = Style.colorSphereLit;
        }

        function test_stand_in_shows_the_phase_the_light_gives_data(): var {
            // Light from the right and a little from behind: a crescent on the right. From the
            // left and the front: more than half lit from the left. From above: lit on top.
            return [
                {
                    "tag": "crescent on the right",
                    "light": Qt.vector3d(0.6, 0, -0.8),
                    "path": [100, 0, 100, 100, 0, 0, 1, 100, 200, 80, 100, 0, 0, 0, 100, 0]
                },
                {
                    "tag": "gibbous from the left",
                    "light": Qt.vector3d(-0.8, 0, 0.6),
                    "path": [100, 0, 100, 100, 0, 0, 0, 100, 200, 60, 100, 0, 0, 0, 100, 0]
                },
                {
                    "tag": "half from above",
                    "light": Qt.vector3d(0, 2, 0),
                    "path": [0, 100, 100, 100, 0, 0, 1, 200, 100, 0.01, 100, -90, 0, 0, 0, 100]
                },
                {
                    "tag": "full",
                    "light": Qt.vector3d(0, 0, 1),
                    "path": [100, 0, 100, 100, 0, 0, 0, 100, 200, 100, 100, 0, 0, 0, 100, 0]
                },
                {
                    "tag": "dark",
                    "light": Qt.vector3d(0, 0, -1),
                    "path": [100, 0, 100, 100, 0, 0, 0, 100, 200, 100, 100, 0, 0, 1, 100, 0]
                }
            ];
        }

        function test_stand_in_shows_the_phase_the_light_gives(sample: var) {
            sphere.lightDirection = sample.light;
            const path = litPath(findChild(sphere, "standIn"));
            compare(path.length, sample.path.length);
            for (let i = 0; i < path.length; i++)
                fuzzyCompare(path[i], sample.path[i], 0.0001);
        }
    }
}
