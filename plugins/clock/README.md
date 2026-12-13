# Plugin `clock`: time and date

Shows the time and the date, with small seconds. The plugin has no data part (`source.py`): the
display part reads the clock and the time zone of the device itself (`Tick` and `Device.now()` of
the frame, docs/plugins.md), once a second while it is in view.

- Settings: none. The seconds always show. The plain clock with small seconds is by
  design.
- Context: none.
- `data`: always `null`. `status` is `ok` as long as the plugin is enabled (there is nothing that
  could fail), `updated` is `null`.
