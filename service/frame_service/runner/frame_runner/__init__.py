"""What the starter of data parts (`plugin_runner.py`) needs besides the standard library.

`confinement` locks the process in before the plugin is loaded. `guard` hands every
connection of the plugin to the broker in the service. `wire` is the format both sides of
that exchange speak. The starter makes this package importable. The service imports `wire`
under the same name (`frame_service/__init__.py`).
"""
