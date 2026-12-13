import QtQuick
import QtTest
import "../../qml/app"

// The catalog of display parts on its own: what it hands out stays usable until the next list
// is out, also while a plugin that came with the same change is still being compiled. A part that
// is of no use (did not compile, or its plugin went away meanwhile) does not stay.
TestCase {
    id: root

    name: "Catalog"
    when: windowShown

    function pluginAt(id: string): var {
        const directory = Qt.resolvedUrl("../plugins/" + id).toString().replace("file://", "");
        return {
            "id": id,
            "enabled": true,
            "path": directory,
            "has_detail": false,
            "slot": "stack",
            "name": id
        };
    }

    // A destroyed session has lost its members.
    function alive(entry: var): bool {
        return typeof entry.session?.set === "function";
    }

    function test_parts_of_a_removed_plugin_live_until_the_next_list_is_out() {
        const catalog = createTemporaryObject(catalogComponent, root);
        catalog.serviceState.plugins = [pluginAt("bystander")];
        tryVerify(() => catalog.settled);
        const before = catalog.entries;
        compare(before.map(entry => entry.id), ["bystander"]);

        // In one change: bystander is switched off, probe comes in and has to be compiled.
        catalog.serviceState.plugins = [pluginAt("probe")];
        verify(!catalog.settled, "probe is still being compiled");
        let looked = 0;
        while (!catalog.settled) {
            wait(0);
            verify(catalog.entries.every(alive), "the entries handed out point to living parts");
            looked += 1;
        }
        verify(looked > 0);
        compare(catalog.entries.map(entry => entry.id), ["probe"]);
        verify(alive(catalog.entries[0]));
        verify(alive(before[0]), "a large view of bystander may still be fading out");
        tryVerify(() => !alive(before[0]), 1000, "the parts of bystander are destroyed afterwards");
    }

    // Components are named "<id>/<file>" among the objects of the catalog (PluginCatalog.load).
    function partOf(catalog: var, name: string): var {
        return findChild(catalog, name);
    }

    function test_a_part_that_does_not_compile_is_destroyed() {
        const catalog = createTemporaryObject(catalogComponent, root);
        ignoreWarning(/^plugin broken: left out/);
        catalog.serviceState.plugins = [pluginAt("broken")];
        tryVerify(() => catalog.settled);
        compare(catalog.entries.length, 0);
        tryVerify(() => partOf(catalog, "broken/Card.qml") === null, 2000, "the failed component is gone");
    }

    function test_parts_of_a_plugin_gone_while_compiling_are_destroyed() {
        const catalog = createTemporaryObject(catalogComponent, root);
        const declared = pluginAt("declared");
        declared.has_detail = true;
        catalog.serviceState.plugins = [declared];
        verify(partOf(catalog, "declared/Card.qml") !== null, "being compiled");
        catalog.serviceState.plugins = [pluginAt("bystander")];
        tryVerify(() => catalog.settled);
        tryVerify(() => partOf(catalog, "declared/Card.qml") === null, 2000, "the card of the plugin gone is destroyed");
        tryVerify(() => partOf(catalog, "declared/Detail.qml") === null, 2000, "and its large view");
        verify(partOf(catalog, "bystander/Card.qml") !== null, "the card in use stays");
    }

    function test_paths_become_addresses_of_exactly_that_file() {
        const catalog = createTemporaryObject(catalogComponent, root);
        compare(catalog.fileUrl("/srv/plugins/clock/Card.qml"), "file:///srv/plugins/clock/Card.qml");
        compare(catalog.fileUrl("/home/a b/#1?/Card.qml"), "file:///home/a%20b/%231%3F/Card.qml");
    }

    Component {
        id: catalogComponent

        PluginCatalog {
            serviceState: ServiceState {}
        }
    }
}
