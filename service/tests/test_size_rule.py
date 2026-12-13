"""The size rule of `./check size` (tests/static/size_rule.py) measures what it says."""

from __future__ import annotations

import unittest
from unittest import mock

from tests.lib.temp import temp_dir
from tests.static import size_rule


class SizeRuleTest(unittest.TestCase):
    """Files over 400 lines, functions over 40 (Python, shell, QML, C++). Other code by its file."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        patch = mock.patch.object(size_rule, "REPO", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name: str, text: str) -> str:
        (self.root / name).write_text(text, encoding="utf-8")
        return name

    def test_long_python_function_and_long_file(self) -> None:
        body = "".join(f"    x = {n}\n" for n in range(40))
        name = self.write("long.py", f"def long():\n{body}\n\ndef short():\n    pass\n")
        self.assertEqual(
            size_rule.check_size([name]),
            ["long.py: function long has 41 lines, allowed are 40"],
        )
        name = self.write("many.qml", "Item {}\n" * 401)
        self.assertEqual(size_rule.check_size([name]), ["many.qml: 401 lines, allowed are 400"])

    def test_shell_function_is_measured_to_its_closing_brace(self) -> None:
        body = "".join(f"    echo {n}\n" for n in range(38))
        name = self.write("script.sh", f"#!/bin/sh\nok() {{\n{body}}}\n")
        self.assertEqual(size_rule.check_size([name]), [])
        name = self.write("script.sh", f"#!/bin/sh\nlong() {{\n{body}    echo 38\n}}\n")
        self.assertEqual(
            size_rule.check_size([name]), ["script.sh: function long has 41 lines, allowed are 40"]
        )

    def test_cpp_counts_by_its_file_and_other_files_not_at_all(self) -> None:
        names = [self.write("view.cpp", "int x;\n" * 401), self.write("notes.md", "x\n" * 401)]
        self.assertEqual(size_rule.check_size(names), ["view.cpp: 401 lines, allowed are 400"])

    def test_qml_functions_and_handlers_are_measured_outside_the_tests(self) -> None:
        body = "".join(f"        x += {n}\n" for n in range(38))
        short = f"Item {{\n    function fits() {{\n{body}    }}\n}}\n"
        self.assertEqual(size_rule.check_size([self.write("Fits.qml", short)]), [])
        long = f"Item {{\n    onCompleted: {{\n{body}        x += 38\n    }}\n}}\n"
        self.assertEqual(
            size_rule.check_size([self.write("Long.qml", long)]),
            ["Long.qml: function onCompleted (line 2) has 41 lines, allowed are 40"],
        )
        (self.root / "tests").mkdir()
        self.assertEqual(size_rule.check_size([self.write("tests/tst_long.qml", long)]), [])

    def test_cpp_functions_are_measured_with_their_signature(self) -> None:
        body = "".join(f"    x += {n};\n" for n in range(36))
        fits = f"int sum(int x,\n        int y)\n{{\n{body}}}\n"
        self.assertEqual(size_rule.check_size([self.write("fits.cpp", fits)]), [])
        long = fits.replace("}\n", "    x += 37;\n}\n")
        self.assertEqual(
            size_rule.check_size([self.write("long.cpp", long)]),
            ["long.cpp: function sum (line 1) has 41 lines, allowed are 40"],
        )
        members = "".join(f"    int m{n};\n" for n in range(50))
        type_only = f"class Many\n{{\n{members}}};\n"
        self.assertEqual(size_rule.check_size([self.write("many.h", type_only)]), [])
