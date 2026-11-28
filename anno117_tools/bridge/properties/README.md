# bridge/properties

Blender-side storage of the addon (contract: `tasks/01-architecture-contract.md` §7).

- `PropertyGroup` classes, one per file, each exporting `BPY_CLASSES` and `REGISTER_PRIORITY`
  (leaf groups 0, sub_element 2, element_data 5, model/asset 7, ID groups and preferences 10).
- Class bodies declare properties via a `__annotations__` dict, not annotation syntax, because
  `from __future__ import annotations` would otherwise turn them into strings that bpy rejects.
- `property_installer.install()` / `uninstall()` attach the pointer properties to Object (`anno`),
  Material, Mesh, Image, Collection (`anno`) and Scene (`anno_project`).
- `field_access.py` holds pure helpers over `AnnoFieldItem` collections (find/get/set by key).
  Setters clear `text_override`. Strings and BINARY values are stored as given; the caller escapes.
- `addon_preferences.py` holds `AnnoAddonPreferences`. `services/settings_provider.get_settings()`
  reads it when the addon is enabled, else the `ANNO117_*` environment variables.
- Conversion between `Element` and these groups happens only in `bridge/mapping/element_store.py`.
