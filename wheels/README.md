# wheels

Vendored wheels for the Blender extension build (`blender_manifest.toml` `wheels = [...]`). Wheels are not committed yet.

T40 (`tools/build_extension.py`) downloads `etcpak` wheels for Python 3.13 (`cp313`) on `win_amd64`, `manylinux_x86_64`/`manylinux2014`, `macosx_x86_64` and `macosx_arm64` with
`pip download etcpak --only-binary=:all: --python-version 3.13 --platform <tag> -d wheels/`,
pins the version, and lists the files in the manifest. `core` imports etcpak lazily; without it only the NUMPY backend is available.
