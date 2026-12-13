import QtQuick

// Example `data` and settings for the tests of the display part of the guests plugin.
QtObject {
    id: root

    // Screen pixels per layout point on the device: 1280 pixels for 901 points.
    readonly property real deviceScale: 1280 / 901
    readonly property string secret: "sonne-mond-sterne"
    readonly property string longSecret: "Z9\\k;\"q:3,Z9\\k;\"q:3,Z9\\k;\"q:3,Z9\\k;\"q:3,Z9\\k;\"q:3,Z9\\k;\"q:3,end"

    // A matrix of the size of a version: any pattern will do, the display does not read codes.
    function matrix(size: int): var {
        return Array.from({
            "length": size
        }, (unused, row) => Array.from({
                "length": size
            }, (alsoUnused, column) => (row * column + row) % 3 === 0 ? "1" : "0").join(""));
    }

    function network(changes: var, size = 33): var {
        return {
            "wifi": Object.assign({
                "ssid": "Gaeste-Beispiel",
                "security": "wpa",
                "hidden": false,
                "password": null
            }, changes),
            "qr": {
                "version": (size - 17) / 4,
                "level": "M",
                "size": size,
                "rows": root.matrix(size)
            },
            "tricky": false
        };
    }

    function chosen(changes: var): var {
        return Object.assign({
            "ssid": "Gaeste-Beispiel",
            "security": "wpa",
            "password": true,
            "hidden": false,
            "greeting": "",
            "show_password": false
        }, changes);
    }

    // The most a large view has to hold: the largest code, a long greeting, a long password
    // shown, and the note on special characters.
    readonly property var fullest: Object.assign(root.network({
        "ssid": "Ferienwohnung;Zum:Alten,Hafen 12",
        "password": root.longSecret
    }, 61), {
        "tricky": true
    })
    readonly property var fullestSettings: root.chosen({
        "show_password": true,
        "greeting": "Herzlich willkommen in der Ferienwohnung am Alten Hafen!"
    })
}
