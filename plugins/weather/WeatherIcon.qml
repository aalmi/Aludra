pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
import Frame

// Weather symbol drawn from fixed paths.
// Its paths are drawn as they are in every language: mirroring the layout moves the symbol,
// it does not turn it.
Item {
    id: root

    required property WeatherLook look
    // WMO weather code and whether it is day (sun or moon symbol).
    property int code: 0
    property bool day: true
    property real size: look.iconSmall
    readonly property string kind: kindFor(code, day)

    readonly property string cloud: "M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6 9.5 4.3 4.3 0 0 0 7 18z"
    readonly property string cloudHigh: "M7 15h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6 6.5 4.3 4.3 0 0 0 7 15z"
    readonly property var layers: ({
            "sun": [filled(look.colorSun, "M7.6 12a4.4 4.4 0 1 0 8.8 0a4.4 4.4 0 1 0-8.8 0z"), stroked(look.colorSun, "M12 2.5v2M12 19.5v2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M2.5 12h2M19.5 12h2M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4")],
            "moon": [filled(look.colorMoon, "M20.5 14.6A8.5 8.5 0 0 1 9.4 3.5a8.5 8.5 0 1 0 11.1 11.1z")],
            "cloud": [filled(look.colorCloud, cloud)],
            "partly": [filled(look.colorSun, "M5.1 8a3.4 3.4 0 1 0 6.8 0a3.4 3.4 0 1 0-6.8 0z"), stroked(look.colorSun, "M8.5 1.8v1.4M2.3 8h1.4M4.1 3.6l1 1M12.9 3.6l-1 1"), filled(look.colorCloud, "M9 20h8a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 8 13.5 3.3 3.3 0 0 0 9 20z")],
            "rain": [filled(look.colorCloud, cloudHigh), stroked(look.colorRain, "M8.5 18l-1 3M12.5 18l-1 3M16.5 18l-1 3")],
            "snow": [filled(look.colorCloud, cloudHigh), stroked(look.colorCloud, "M8 19h.01M12 19h.01M16 19h.01M10 22h.01M14 22h.01", look.iconSnowStroke)],
            "storm": [filled(look.colorCloud, cloudHigh), filled(look.colorSun, "M13.2 15.5l-3.4 4h2.6l-1.2 3.5 3.6-4.4h-2.6z")],
            "fog": [stroked(look.colorCloud, "M4 8h16M4 12h16M6 16h12M9 20h6", look.iconStroke, look.iconFogOpacity)]
        })

    function filled(color: color, path: string): var {
        return {
            "fill": color,
            "stroke": Style.colorTransparent,
            "strokeWidth": 0,
            "opacity": 1,
            "path": path
        };
    }

    function stroked(color: color, path: string, strokeWidth = look.iconStroke, opacity = 1): var {
        return {
            "fill": Style.colorTransparent,
            "stroke": color,
            "strokeWidth": strokeWidth,
            "opacity": opacity,
            "path": path
        };
    }

    function kindFor(code: int, day: bool): string {
        if (code >= 0 && code <= 1)
            return day ? "sun" : "moon";
        if (code === 2)
            return day ? "partly" : "cloud";
        if (code === 45 || code === 48)
            return "fog";
        if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82))
            return "rain";
        if ((code >= 71 && code <= 77) || code === 85 || code === 86)
            return "snow";
        if (code >= 95)
            return "storm";
        return "cloud";
    }

    width: size
    height: size

    Repeater {
        model: root.layers[root.kind]

        Shape {
            id: layer

            required property var modelData

            width: root.look.iconViewBox
            height: root.look.iconViewBox
            scale: root.size / root.look.iconViewBox
            transformOrigin: Item.TopLeft
            opacity: modelData.opacity
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
                fillColor: layer.modelData.fill
                strokeColor: layer.modelData.stroke
                strokeWidth: layer.modelData.strokeWidth
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin

                PathSvg {
                    path: layer.modelData.path
                }
            }
        }
    }
}
