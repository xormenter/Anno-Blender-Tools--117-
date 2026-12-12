# Getting started

## Install
Download `anno117_tools-<version>.zip` from the GitHub Releases page (or build it with `python tools/build_extension.py`; result: `dist/anno117_tools-<version>.zip`), then in Blender use Preferences > Get Extensions > Install from Disk.

## Set the folders
In the add-on preferences set:

- **Game folder**: the unpacked Anno 117 data (contains `data/` and `shared/`). It is only read, never written.
- **Mod folder**: where exported files are written (the mod's `data/...` tree).

## Import
Open an asset cfg via File > Import or drag the file into Blender. The model, materials, textures and the ifo/fc data appear as Blender objects. Problems with single files are shown as placeholders and listed in the validation panel; the import continues.

## Export
Select the asset and use File > Export. Validation runs first; errors block the export of that asset, warnings do not. Files are written into the mod folder. Data the add-on does not understand is written back unchanged.
