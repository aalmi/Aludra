// Rules for the JavaScript of the project, checked by `./check lint` (eslint, pinned in
// package.json, installed with `npm ci`). The QML scripts of the display (`.pragma library`) are
// no plain JavaScript. qmllint checks them.
import js from "@eslint/js";
import globals from "globals";

export default [
    {
        ignores: ["display/**", "node_modules/**", "out/**"],
    },
    js.configs.recommended,
    {
        linterOptions: { reportUnusedDisableDirectives: "error" },
        rules: {
            "no-unused-vars": ["error", { caughtErrors: "all" }],
            "no-var": "error",
            "prefer-const": "error",
            eqeqeq: "error",
            "no-implicit-globals": "error",
            "no-shadow": "error",
            "no-use-before-define": ["error", { functions: false, variables: false }],
            // The size rule (CONTRIBUTING.md) for JavaScript (tests/static/size_rule.py
            // measures the other languages): 40 lines with the functions inside, three levels of
            // blocks. A script wrapped as a whole in one function that runs at once (an IIFE) is
            // measured by the functions in it, like the top level of a module.
            "max-lines-per-function": ["error", { max: 40 }],
            "max-depth": ["error", 3],
        },
    },
    {
        // The page for phone and computer: modules in the browser, no libraries.
        files: ["remote/page/js/**/*.js"],
        languageOptions: { sourceType: "module", globals: globals.browser },
    },
    {
        // Runs before the modules and in browsers too old for them: a classic script with var.
        files: ["remote/page/js/guard.js"],
        languageOptions: { sourceType: "script" },
        rules: { "no-var": "off" },
    },
    {
        // The project page: one classic script, loaded with defer.
        files: ["website/assets/site.js"],
        languageOptions: { sourceType: "script", globals: globals.browser },
    },
    {
        // Tests and tools run in Node.js. Some send functions into the page they drive.
        files: ["**/*.mjs"],
        languageOptions: { sourceType: "module", globals: { ...globals.node, ...globals.browser } },
    },
];
