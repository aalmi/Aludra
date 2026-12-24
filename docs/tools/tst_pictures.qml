import QtQuick
import "../../display/tools/shots"
import "../../display/tools/shots/Views.js" as Views
import "../../display/tools/shots/SettingsViews.js" as SettingsViews

// Not a test: takes the pictures of the display that the READMEs show (docs/tools/pictures.sh), in
// landscape and in the languages of the READMEs, Arabic besides. ShotCase takes them as it takes
// the views of the reference pictures and saves shots/landscape-<view>-<language>.png.
Item {
    id: root

    // The views of Views.js and SettingsViews.js that the READMEs show (docs/tools/pictures.py).
    readonly property var wanted: ["home", "home-controls", "large-weather", "large-news", "large-sky", "settings-pairing-link", "dialog-update"]
    readonly property var languages: ["de", "en", "ar"]

    width: 1280
    height: 800

    ShotCase {
        name: "Pictures"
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
