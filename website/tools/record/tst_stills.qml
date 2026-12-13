import QtQuick
import "../../../display/tools/shots"
import "../../../display/tools/shots/Views.js" as Views
import "../../../display/tools/shots/SettingsViews.js" as SettingsViews

// Not a test: still pictures of the display for the website (website/tools/videos.sh), in landscape
// and in every language of the website: the QR code that pairs a phone, the
// question about a new version and the dock after a tap. ShotCase takes them as it takes the
// views of the reference pictures and saves shots/landscape-<view>-<language>.png.
Item {
    id: root

    // The views of Views.js and SettingsViews.js that the website shows.
    readonly property var wanted: ["settings-pairing-link", "dialog-update", "home-controls"]
    // The languages of the website (website/src/site.json).
    readonly property var languages: ["de", "en", "es", "it", "fr", "ar"]

    width: 1280
    height: 800

    ShotCase {
        name: "Stills"
        area: root

        function test_views_data(): var {
            const views = Array.from(root.wanted).map(name => {
                const view = Views.VIEWS.find(made => made.name === name);
                return view === undefined ? SettingsViews.VIEWS.find(made => made.name === name) : view;
            });
            return [].concat(...Array.from(root.languages).map(language => views.map(view => {
                    const made = view.steps === undefined ? Views.inLanguage(view, language) : SettingsViews.inLanguage(view, language);
                    return Object.assign({
                        "tag": made.name
                    }, made);
                })));
        }
    }
}
