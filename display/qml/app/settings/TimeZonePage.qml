pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Zeitzone": the regions of the world, then the places of one region with a check mark, like the
// choices of a plugin (ChoicePage). The place tapped becomes the time zone of the frame
// (`time_zone`) at once.
SettingsPage {
    id: root

    // "" lists the regions. Otherwise the region whose places are listed.
    property string region: ""
    // The names the service offers (`GET /api/v2/time-zones`), handed on to the page of a region.
    property var zones: []
    property string problem: ""
    readonly property string current: host.edits.coreValue("time_zone", host.device.time_zone ?? "")
    readonly property var rows: {
        if (region !== "")
            return zones.filter(zone => zone.startsWith(region + "/"));
        return Array.from(new Set(zones.map(zone => zone.split("/")[0])));
    }

    title: region === "" ? Texts.timeZone : Texts.timeZoneRegions[region] ?? region
    Component.onCompleted: {
        if (zones.length > 0)
            return;
        host.client.get("/api/v2/time-zones", (problem, answer) => {
            root.problem = problem ?? "";
            root.zones = problem === null && Array.isArray(answer?.zones) ? answer.zones : [];
        }, root);
    }

    ListGroup {
        width: parent.width

        Repeater {
            model: root.rows

            ListRow {
                required property string modelData
                readonly property bool isRegion: root.region === ""

                // Dots for slashes: the checks find a part by a path of names.
                objectName: "zone:" + modelData.replace(/\//g, ".")
                title: isRegion ? Texts.timeZoneRegions[modelData] ?? modelData : Texts.timeZonePlace(modelData)
                value: isRegion && root.current.startsWith(modelData + "/") ? Texts.timeZonePlace(root.current) : ""
                checked: !isRegion && modelData === root.current
                chevron: isRegion
                onTapped: {
                    if (isRegion)
                        root.host.push("TimeZonePage", {
                            "region": modelData,
                            "zones": root.zones
                        });
                    else
                        root.host.edits.change({
                            "time_zone": modelData
                        }, true);
                }
            }
        }
    }

    ListNote {
        objectName: "problem"
        width: parent.width
        text: root.problem
        failed: true
    }
}
