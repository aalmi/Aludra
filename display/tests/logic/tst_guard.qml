import QtQuick
import QtTest
import "../../qml/app/Http.js" as Http
import "../RawText.js" as RawText

// What QML can reach: over the network only the service, of the local files only the program,
// Qt and the plugin directories. Everything else fails like something that is not there. Checked
// through the engine itself, so that each way of loading is seen to pass the guard. Where a test
// loads something itself, the warning of the guard is required (a load that failed for another
// reason does not count).
Item {
    id: root

    readonly property string service: "http://127.0.0.1:18042"
    property int outsideStatus: -1
    property int serviceStatus: -1
    property string fileAnswer: "none"
    readonly property int maxChars: 100000

    width: 200
    height: 200

    Image {
        id: fromService

        source: root.service + "/api/v2/photos/000000000000000000000001/image?size=thumb"
    }

    Image {
        id: fromPlugin

        source: Qt.resolvedUrl("../../../plugins/sky/assets/moon-map.jpg")
    }

    Image {
        id: fromOutside

        source: Qt.resolvedUrl("../../../branding/logo-tile-180.png")
    }

    Image {
        id: aroundTheCorner

        source: Qt.resolvedUrl("../../../plugins/sky/../../branding/logo-tile-180.png")
    }

    TestCase {
        name: "Guard"
        when: windowShown

        // Another port of the same host is already another address. Nothing listens there, so an
        // error alone proves nothing: the warning of the guard is required (tests/units,
        // tst_network_guard.cpp, checks the same with a server that does listen there).
        function test_pictures_come_from_the_service_only() {
            tryCompare(fromService, "status", Image.Ready);
            ignoreWarning(/refused: only the service is reachable, not QUrl\("http:\/\/127\.0\.0\.1:18043\//);
            const image = createTemporaryQmlObject("import QtQuick; Image {}", root);
            image.source = "http://127.0.0.1:18043/api/v2/photos/000000000000000000000001/image?size=thumb";
            tryCompare(image, "status", Image.Error);
        }

        function test_local_files_only_from_allowed_directories() {
            tryCompare(fromPlugin, "status", Image.Ready);
            tryCompare(fromOutside, "status", Image.Error);
            tryCompare(aroundTheCorner, "status", Image.Error);
        }

        // A link in a plugin directory that points outside.
        function test_no_way_around_through_a_link() {
            ignoreWarning(/refused: outside the program and plugin directories: .*moduled\/outside\.png/);
            const image = createTemporaryQmlObject("import QtQuick; Image {}", root);
            image.source = Qt.resolvedUrl("../plugins/moduled/outside.png");
            tryCompare(image, "status", Image.Error);
        }

        function test_fonts_only_from_allowed_directories() {
            ignoreWarning(/refused: outside the program and plugin directories: .*Inter\.ttf/);
            const font = createTemporaryQmlObject("import QtQuick; FontLoader {}", root);
            font.source = Qt.resolvedUrl("../../../rootfs/usr/local/share/aludra/fonts/Inter.ttf");
            tryCompare(font, "status", FontLoader.Error);
        }

        // A plugin directory with a qmldir: its `plugin` line would load native code.
        function test_plugin_directory_is_no_qml_module() {
            ignoreWarning(/refused: a plugin directory is no QML module: .*moduled\/qmldir/);
            const card = Qt.createComponent(Qt.resolvedUrl("../plugins/moduled/Card.qml"));
            tryVerify(() => card.status !== Component.Loading);
            compare(card.status, Component.Error, "Secret exists only through the qmldir");
        }

        function test_requests_reach_the_service_only() {
            ignoreWarning(/refused: only the service is reachable, not QUrl\("http:\/\/127\.0\.0\.1:18043\/mock\/calls"\)/);
            Http.request("GET", "http://127.0.0.1:18043/mock/calls", null, root.maxChars, (error, object, status) => {
                root.outsideStatus = status;
            });
            tryVerify(() => root.outsideStatus >= 0);
            compare(root.outsideStatus, 0);
        }

        // With a plain request: Http.request() parses JSON, so a Python file read through it would
        // fail as "not JSON" and look refused either way. Qt itself refuses at once and without
        // an answer (QML_XHR_ALLOW_FILE_READ is not set. Were it set, the network guard answers
        // empty). Its warning is required. A request to the service sent after it is answered,
        // so the event loop had every chance to deliver an answer for the file.
        function test_requests_cannot_read_local_files() {
            ignoreWarning(/Using GET on a local file is disabled/);
            RawText.get(Qt.resolvedUrl("../mock_service.py"), text => root.fileAnswer = text.length > 0 ? "read" : "refused");
            Http.request("GET", root.service + "/mock/calls", null, root.maxChars, (error, object, status) => {
                root.serviceStatus = status;
            });
            tryVerify(() => root.serviceStatus >= 0);
            compare(root.serviceStatus, 200);
            verify(root.fileAnswer !== "read", "a local file must not be readable");
        }
    }
}
