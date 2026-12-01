"""Relinker: cache blends keep working after the cache root moved to another place (e.g. another machine)."""

from __future__ import annotations

import shutil
from pathlib import Path

import bpy
from library_fixtures import LEAF, LibEnv
from test_library_linker import file_object

from anno117_tools.bridge.library import library_relinker
from anno117_tools.bridge.library.cache_blend_writer import write_cache_blend
from anno117_tools.bridge.library.library_linker import LibraryLinker, cache_blend_path
from anno117_tools.bridge.library.library_relinker import cache_relative, data_path_of, relink_libraries

FINGERPRINT = "0123456789ab"


def test_cache_relative_patterns() -> None:
    assert cache_relative(f"//../cache/{FINGERPRINT}/cfg/data/a/x.cfg.blend") == "data/a/x.cfg.blend"
    windows_cache = f"C:\\Users\\me\\{FINGERPRINT}"  # fake path
    assert cache_relative(windows_cache + "\\cfg\\data\\a\\x.cfg.blend") == "data/a/x.cfg.blend"
    assert cache_relative("//anno-cache/cfg/data/a/x.cfg.blend") == "data/a/x.cfg.blend"
    assert cache_relative("//libs/other.blend") is None
    assert data_path_of("data/a/x.cfg.blend").text == "data/a/x.cfg"


def _saved_scene_with_instance(lib_env: LibEnv, root: Path, blend: Path) -> str:
    write_cache_blend(LEAF, lib_env.fs, cache_blend_path(root, LEAF), lib_env.settings, previews=False)
    collection = LibraryLinker(lib_env.settings, None, None, cache_root=root).instance_collection(LEAF)
    assert collection is not None
    obj = file_object(LEAF)
    obj.instance_type = "COLLECTION"
    obj.instance_collection = collection
    assert bpy.context.scene is not None
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=False)
    return obj.name


def test_moved_cache_root_is_relinked_after_reload(lib_env: LibEnv, tmp_path: Path) -> None:
    old, new, blend = tmp_path / "a" / FINGERPRINT, tmp_path / "b" / FINGERPRINT, tmp_path / "scene.blend"
    name = _saved_scene_with_instance(lib_env, old, blend)
    new.parent.mkdir()
    shutil.move(str(old), str(new))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    report = relink_libraries(new)
    assert report.relinked == [LEAF.text] and report.missing == []
    (library,) = [lib for lib in bpy.data.libraries if cache_relative(lib.filepath)]
    assert Path(bpy.path.abspath(library.filepath)).resolve() == cache_blend_path(new, LEAF).resolve()
    obj = bpy.data.objects[name]
    assert obj.instance_type == "COLLECTION" and len(obj.instance_collection.all_objects) > 0
    bpy.ops.wm.read_factory_settings(use_empty=True)


def test_missing_blend_gives_a_placeholder_without_raising(lib_env: LibEnv, tmp_path: Path) -> None:
    old, blend = tmp_path / "a" / FINGERPRINT, tmp_path / "scene.blend"
    name = _saved_scene_with_instance(lib_env, old, blend)
    shutil.rmtree(old)
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    report = relink_libraries(tmp_path / "nowhere" / FINGERPRINT)
    assert report.missing == [LEAF] and report.relinked == []
    assert bpy.data.objects[name].instance_type == "NONE"
    bpy.ops.wm.read_factory_settings(use_empty=True)


def test_handler_registration_and_idle_handler() -> None:
    library_relinker.register_extra()
    library_relinker.register_extra()
    marked = [h for h in bpy.app.handlers.load_post if getattr(h, "_anno_library_relinker", False)]
    assert len(marked) == 1
    marked[0]()  # no cache libraries: returns quietly
    library_relinker.unregister_extra()
    assert not [h for h in bpy.app.handlers.load_post if getattr(h, "_anno_library_relinker", False)]
