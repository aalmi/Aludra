pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Frame
import "../../../display/tests"
import "../../../display/tools/shots/Views.js" as Views

// Not a test: records scenes of the real display for the website (website/tools/videos.sh). A
// scene is a view of display/tools/shots/Views.js (or one a plugin brings) against the mock
// service with its example data, once in every language of the website (tag <scene>-<language>). The clock of the harness is frozen. Here it is moved on with
// real time, so the seconds run. Frames are grabbed as fast as the software renderer allows and
// saved as frames/<scene>/<number>_<milliseconds since start>.png. videos.sh turns them into a
// video at a steady rate using these times, so movements keep their real speed.
TestCase {
    id: root

    required property Item area
    readonly property bool portrait: area.height > area.width
    readonly property int settleMs: 2500
    readonly property PluginViews pluginViews: PluginViews {}
    // The languages of the website (website/src/site.json), each recorded on its own.
    readonly property var languages: ["de", "en", "es", "it", "fr", "ar"]

    // name: the view, seconds: length, state: changes to the example state of the mock.
    readonly property var scenes: [
        {
            "tag": "home",
            "view": "home",
            "seconds": 11,
            "state": {
                "slideshow": {
                    "interval_s": 8
                }
            }
        },
        {
            "tag": "weather",
            "view": "large-weather",
            "seconds": 9
        },
        {
            "tag": "news",
            "view": "large-news",
            "seconds": 13
        },
        {
            "tag": "sky",
            "view": "large-sky",
            "seconds": 9
        },
        {
            "tag": "earth",
            "view": "plugin-earth-large",
            "seconds": 9
        }
    ]

    name: "Record"
    when: windowShown

    Component {
        id: fresh

        Harness {
            width: root.area.width
            height: root.area.height
        }
    }

    function initTestCase() {
        pluginViews.load();
        tryVerify(() => pluginViews.views !== null, 10000);
    }

    function test_scene_data(): var {
        return [].concat(...Array.from(languages).map(language => scenes.map(scene => Object.assign({}, scene, {
                        "tag": scene.tag + "-" + language,
                        "language": language,
                        "state": Object.assign({}, scene.state ?? {}, {
                            "context": {
                                "language": language
                            }
                        })
                    }))));
    }

    function findView(name: string): var {
        const own = pluginViews.views.map(view => Views.ofPlugin(view));
        return Views.VIEWS.concat(own).find(view => view.name === name);
    }

    function withState(scenario: var, state: var): var {
        const merged = Object.assign({}, scenario);
        merged.state = Object.assign({}, scenario.state ?? {}, state ?? {});
        return merged;
    }

    function test_scene(scene: var) {
        const view = findView(scene.view);
        verify(view !== undefined, "view " + scene.view);
        const harness = createTemporaryObject(fresh, area);
        const scenario = withState(JSON.parse(JSON.stringify(view.scenario)), scene.state);
        harness.apply(Views.withExamplesIn(scenario, scene.language));
        tryVerify(() => harness.settled, 10000);
        wait(600);
        Views.arrange(harness.stage, view);
        wait(600);
        Views.finish(harness.stage, view);
        wait(settleMs);
        const start = Date.now();
        let count = 0;
        while (Date.now() - start < scene.seconds * 1000) {
            Device.frozenNowMs = harness.frozenNow + (Date.now() - start);
            wait(1);
            const at = Date.now() - start;
            const picture = grabImage(area);
            const number = String(count).padStart(5, "0");
            picture.save("frames/" + scene.tag + "/" + number + "_" + at + ".png");
            count += 1;
        }
        console.log("scene " + scene.tag + ": " + count + " frames in " + scene.seconds + " s");
    }
}
