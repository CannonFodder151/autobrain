"""Alembic migration-graph regression guard (AUT-702) + model-metadata smoke (AUT-2277).

Asserts the migration chain has exactly ONE head so ``alembic upgrade head``
works at bootstrap instead of silently falling back to ``create_all``. Catches
head-fork reintroductions (AUT-675's merge, the Issues Blog migration's fork,
this merge re-unifying them).

Also asserts revision IDs are unique (AUT-918/AUT-1009: add_devices reused
revision ``a1b2c3d4e5f6`` already claimed by add_user_max_vehicles, so alembic
refused to load the script tree and every deploy fell back to create_all).

Runs offline — no DB, no app settings — it only walks the versions directory.

The ``test_no_duplicate_table_names`` smoke catches duplicate ORM table
declarations (e.g. two ``FuelPrice`` classes claiming ``fuel_prices`` in
AUT-2277) before pytest collection fails or startup blows up.
"""

from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _script_dir() -> ScriptDirectory:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return ScriptDirectory.from_config(cfg)


def test_alembic_single_head() -> None:
    heads = sorted(_script_dir().get_heads())
    assert len(heads) == 1, f"expected a single alembic head, got {len(heads)}: {heads}"


def test_alembic_revision_ids_unique() -> None:
    seen: dict[str, list[str]] = {}
    for rev in _script_dir().walk_revisions():
        seen.setdefault(rev.revision, []).append(Path(rev.path).name)
    dups = {rev: files for rev, files in seen.items() if len(files) > 1}
    assert not dups, f"duplicate alembic revision ids: {dups}"


def test_alembic_revision_ids_fit_version_column() -> None:
    """AUT-5122: every revision id must fit ``alembic_version.version_num``.

    That column is ``varchar(32)``. A longer id does not fail at load time — it
    fails on the ``UPDATE alembic_version`` during ``upgrade``, with
    ``StringDataRightTruncationError``, after the DDL has already run.
    ``bootstrap.py`` catches that and falls back to ``create_all``, which never
    adds a column to an existing table, so the migration silently never applies
    (this is exactly how ``devices.vehicle_type`` stayed missing on hosted).
    """
    too_long = {
        rev.revision: len(rev.revision)
        for rev in _script_dir().walk_revisions()
        if len(rev.revision) > 32
    }
    assert not too_long, (
        "alembic revision ids must be <= 32 chars (alembic_version.version_num "
        f"is varchar(32)): {too_long}"
    )


def test_aut5092_downgrade_only_drops_a_column_it_created(monkeypatch) -> None:
    """AUT-5612: ``downgrade()`` must not drop a column it never added.

    On the hosted ``create_all`` fallback DB this revision repairs,
    ``vehicle_type`` is *already there*, so ``upgrade()`` is a no-op. A rollback
    that dropped it anyway destroyed real data. The column comment is the
    provenance stamp: drop only when the marker is there.
    """
    import importlib.util
    from types import SimpleNamespace

    import sqlalchemy as sa

    path = BACKEND_DIR / "alembic" / "versions" / "aut5092_dev_veh_type.py"
    spec = importlib.util.spec_from_file_location("_aut5092_migration", path)
    assert spec and spec.loader, f"failed to load spec for {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # noqa: S602 — trusted local file

    class _FakeInspector:
        def __init__(self, columns: list[dict[str, Any]]) -> None:
            self._columns = columns

        def get_table_names(self) -> list[str]:
            return ["devices"]

        def get_columns(self, table: str) -> list[dict[str, Any]]:
            assert table == "devices"
            return self._columns

    class _FakeOp:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, Any]] = []

        def get_bind(self) -> None:
            return None

        def add_column(self, table: str, column: Any) -> None:
            self.calls.append(("add", table, column))

        def drop_column(self, table: str, column: str) -> None:
            self.calls.append(("drop", table, column))

    def _run(columns: list[dict[str, Any]], direction: str) -> list[tuple[str, str, Any]]:
        """Stub only the migration module's own globals (monkeypatch undoes them)."""
        op = _FakeOp()
        monkeypatch.setattr(mod, "op", op)
        monkeypatch.setattr(
            mod, "context", SimpleNamespace(is_offline_mode=lambda: False)
        )
        monkeypatch.setattr(
            mod,
            "sa",
            SimpleNamespace(
                Column=sa.Column,
                String=sa.String,
                inspect=lambda _bind: _FakeInspector(columns),
            ),
        )
        getattr(mod, direction)()
        return op.calls

    drifted = [{"name": "id"}, {"name": "vehicle_type"}]  # pre-existing, unmarked

    # upgrade() on the drifted DB is a no-op — it did not create the column.
    assert _run(drifted, "upgrade") == []

    # downgrade() must therefore leave it (and its data) alone.
    assert (
        _run(drifted, "downgrade") == []
    ), "AUT-5612: rollback dropped a column it never added"

    # On a DB without the column, upgrade() adds it and stamps the marker...
    added = _run([{"name": "id"}], "upgrade")
    assert [c[:2] for c in added] == [("add", "devices")]
    assert added[0][2].comment == mod._MARKER

    # ...and downgrade() of that same column is allowed to drop it.
    marked = [{"name": "id"}, {"name": "vehicle_type", "comment": mod._MARKER}]
    assert [c[:2] for c in _run(marked, "downgrade")] == [("drop", "devices")]


def test_aut2243_downgrade_only_drops_selected_vehicle_id_it_created(monkeypatch) -> None:
    """AUT-2257: rollback must not drop a pre-existing users.selected_vehicle_id.

    The hosted create_all fallback already added ``users.selected_vehicle_id``,
    so ``upgrade()`` is a no-op on that DB. A downgrade that drops the column
    anyway destroys real data — the column comment is the provenance stamp:
    drop only when this revision created it.
    """
    import importlib.util
    from types import SimpleNamespace

    import sqlalchemy as sa

    path = BACKEND_DIR / "alembic" / "versions" / "aut2243_sel_vehicle.py"
    spec = importlib.util.spec_from_file_location("_aut2243_migration", path)
    assert spec and spec.loader, f"failed to load spec for {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # noqa: S602 — trusted local file

    class _FakeInspector:
        def __init__(self, columns: list[dict[str, Any]]) -> None:
            self._columns = columns

        def get_table_names(self) -> list[str]:
            return ["users"]

        def get_columns(self, table: str) -> list[dict[str, Any]]:
            assert table == "users"
            return self._columns

    class _FakeOp:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, Any]] = []

        def get_bind(self) -> None:
            return None

        def add_column(self, table: str, column: Any) -> None:
            self.calls.append(("add", table, column))

        def drop_column(self, table: str, column: str) -> None:
            self.calls.append(("drop", table, column))

    def _run(columns: list[dict[str, Any]], direction: str) -> list[tuple[str, str, Any]]:
        op = _FakeOp()
        monkeypatch.setattr(mod, "op", op)
        monkeypatch.setattr(
            mod, "context", SimpleNamespace(is_offline_mode=lambda: False)
        )
        monkeypatch.setattr(
            mod,
            "sa",
            SimpleNamespace(
                Column=sa.Column,
                String=sa.String,
                ForeignKey=sa.ForeignKey,
                inspect=lambda _bind: _FakeInspector(columns),
            ),
        )
        getattr(mod, direction)()
        return op.calls

    drifted = [{"name": "id"}, {"name": "selected_vehicle_id"}]  # pre-existing, unmarked

    # upgrade() on the drifted DB is a no-op — it did not create the column.
    assert _run(drifted, "upgrade") == []

    # downgrade() must therefore leave it (and its data) alone.
    assert (
        _run(drifted, "downgrade") == []
    ), "AUT-2257: rollback dropped users.selected_vehicle_id it never added"

    # On a DB without the column, upgrade() adds it and stamps the marker...
    added = _run([{"name": "id"}], "upgrade")
    assert [c[:2] for c in added] == [("add", "users")]
    assert added[0][2].comment == mod._MARKER

    # ...and downgrade() of that same column is allowed to drop it.
    marked = [{"name": "id"}, {"name": "selected_vehicle_id", "comment": mod._MARKER}]
    assert [c[:2] for c in _run(marked, "downgrade")] == [("drop", "users")]


def test_no_duplicate_table_names() -> None:
    """AUT-2277: no two ORM model classes may claim the same ``__tablename__``.

    Parses the model modules via AST (no import/execution) so this test does
    not collide with the SQLAlchemy metadata-collision error it is guarding
    against. Catches re-introductions of duplicate ``fuel_prices``
    declarations and similar foot-guns before pytest collection or app boot
    fails.
    """
    import ast
    from pathlib import Path

    models_dir = BACKEND_DIR / "app" / "models"
    assert models_dir.is_dir(), f"models dir missing: {models_dir}"

    seen: dict[str, str] = {}
    dups: list[tuple[str, str, str]] = []
    for py in sorted(models_dir.glob("*.py")):
        if py.name == "__init__.py":
            continue
        source = py.read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            # Find __tablename__ class attribute
            tbl = None
            for item in node.body:
                if isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name) and target.id == "__tablename__":
                            if isinstance(item.value, ast.Constant) and isinstance(item.value.value, str):
                                tbl = item.value.value
                            break
            if not tbl or not isinstance(tbl, str):
                continue
            if tbl in seen:
                dups.append((tbl, seen[tbl], f"{py.stem}.{node.name}"))
            else:
                seen[tbl] = f"{py.stem}.{node.name}"

    if dups:
        msg = "\n".join(f"{t}: {a} vs {b}" for t, a, b in dups)
        pytest.fail(f"Duplicate table names found:\n{msg}")

def test_every_model_table_is_exported_for_create_all() -> None:
    """AUT-4925: every model table must be reachable from ``app.models``.

    ``bootstrap()`` falls back to ``Base.metadata.create_all`` when Alembic
    cannot run. That only creates tables for models imported in
    ``app/models/__init__.py`` — ``PasskeyCredential``/``Engineer`` were
    missing there, so hosted never got those tables.
    """
    import ast

    init_src = (BACKEND_DIR / "app" / "models" / "__init__.py").read_text()
    exported: set[str] = set()
    for node in ast.parse(init_src).body:
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            for alias in node.names:
                exported.add(alias.name)

    models_dir = BACKEND_DIR / "app" / "models"
    for py in sorted(models_dir.glob("*.py")):
        if py.name == "__init__.py":
            continue
        for cls in ast.parse(py.read_text()).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            declares_table = any(
                isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in n.targets)
                for n in ast.walk(cls)
            )
            if not declares_table:
                continue
            assert cls.name in exported, (
                f"{py.stem}.{cls.name} is not imported in app/models/__init__.py — "
                "the create_all fallback will never create its table"
            )
