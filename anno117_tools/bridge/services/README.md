# bridge/services

Orchestration only: services call core and the mappers, they hold no format logic.

- `project_service.py` `ProjectService(context)`: `file_system()` (`[mod, game]`), `registry()`, `mappers()`, `catalog()`, `asset_index()`, `known_guids()`, `ensure_ready()` (B5), `store_issues()` (scene issue list). Registry and mappers are loaded once per instance.
- `import_service.py` `ImportService`: `import_job(cfg, collection=None) -> Job` (result: ASSET root), `import_now`, `needs_confirmation` (B8, > 20 MB). Phases: resolve, parse, gather, prefetch, build, resolve-refs, finalize; a timing table is logged at INFO. Cancel or failure removes everything created.
- `export_service.py` `ExportService`: `export_job(root, target_root=None, force_warnings=False, block_on_warnings=False) -> Job` (result: `ExportReport`), `export_now`. Phases: extract, compute, validate, plan, write. Files are staged in `<target>/.anno_tmp_<uid>` and moved with `os.replace`; files whose bytes equal the target are skipped. Errors always block; warnings only with `block_on_warnings` and not `force_warnings`. Targets inside the game folder are refused (B4).
- `export_steps/`: `PlannedFile`; `bounds_step.compute_bounds` (T33) and `texture_step.plan_textures` (T31) are stubs.
- `logging_bridge.py`: starts/stops the package logging (`REGISTER_PRIORITY = 1`).
- `settings_provider.py`: preferences or environment settings.

Prefetched rdm content is stored in `BuildContext.prefetched` keyed by the resolved file path (and each LOD path); a failing rdm leaves no entry and adds the issue `import.model_unreadable`, so the mapper builds a placeholder.
