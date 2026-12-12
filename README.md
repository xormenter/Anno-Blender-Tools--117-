# anno117-blender-tools

A Blender 5.3 extension for importing, editing and exporting Anno 117 assets: cfg/ifo/fc data, rdm models, materials and textures. Import an asset cfg to get the model, materials, textures and ifo/fc data as Blender objects; validate it; export it back into a mod folder. Data the add-on does not understand is written back unchanged. See [docs/getting-started.md](docs/getting-started.md) for the workflow.

## Requirements
- Blender 5.3 or newer
- Anno 117 game files, unpacked (a folder containing `data/` and `shared/`)

## Install
1. Download `anno117_tools-<version>.zip` from the GitHub Releases page.
2. In Blender: Edit > Preferences > Get Extensions > Install from Disk, and pick the zip.
3. In the add-on preferences set **Game Folder** to the unpacked Anno 117 data (it is only read) and **Mod Folder** to where exported files should go.

## Contributing
Developer setup, tests and conventions are in [docs/contributing.md](docs/contributing.md). AI agents: read `AGENTS.md`. Architecture rules are in [docs/architecture.md](docs/architecture.md).
