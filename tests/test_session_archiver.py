"""Testes do arquivamento e da migração, sempre em pastas temporárias (tmp_path)."""

import pytest

from src.session_archiver import archive_session, migrate_legacy_files

SESSION_FILES = {
    "ABC001_transcricao_final.txt": "transcriptions",
    "ABC001_cronica.md": "chronicles",
    "ABC001_log.md": "logs",
}


def write(path, content="conteudo"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def snapshot(root):
    """Retrato da pasta: cada arquivo (com o conteúdo) e cada subpasta."""
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") if p.is_file() else None
        for p in root.rglob("*")
    }


def archived(root, file_name, table_id="ABC"):
    return root / "archive" / SESSION_FILES[file_name] / table_id / file_name


# ----------------------------------------------------------------------
# archive_session
# ----------------------------------------------------------------------

def test_archive_moves_files_and_builds_consolidated_log(tmp_path):
    for name in SESSION_FILES:
        write(tmp_path / "workbench" / name, f"texto de {name}")

    result = archive_session(str(tmp_path), "ABC", "ABC001")

    assert len(result["moved"]) == 3
    assert result["missing"] == []
    assert result["conflicts"] == []
    for name in SESSION_FILES:
        assert not (tmp_path / "workbench" / name).exists()
        assert archived(tmp_path, name).read_text(encoding="utf-8") == f"texto de {name}"

    consolidated = tmp_path / "archive" / "logs" / "ABC" / "ABC_Logs_Consolidados_Parte_1.md"
    assert "texto de ABC001_log.md" in consolidated.read_text(encoding="utf-8")


def test_archive_reports_missing_file_and_moves_the_others(tmp_path):
    write(tmp_path / "workbench" / "ABC001_transcricao_final.txt")
    write(tmp_path / "workbench" / "ABC001_cronica.md")

    result = archive_session(str(tmp_path), "ABC", "ABC001")

    assert len(result["moved"]) == 2
    assert result["missing"] == ["ABC001_log.md"]
    assert archived(tmp_path, "ABC001_cronica.md").exists()


@pytest.mark.parametrize("existing_file", SESSION_FILES)
def test_archive_moves_nothing_when_a_destination_exists(tmp_path, existing_file):
    for name in SESSION_FILES:
        write(tmp_path / "workbench" / name, "novo")
    write(archived(tmp_path, existing_file), "antigo")
    before = snapshot(tmp_path)

    result = archive_session(str(tmp_path), "ABC", "ABC001")

    assert result["moved"] == []
    assert result["conflicts"] == [str(archived(tmp_path, existing_file))]
    assert snapshot(tmp_path) == before


def test_archive_without_session_files_changes_nothing(tmp_path):
    write(tmp_path / "workbench" / "ABC002_cronica.md")
    before = snapshot(tmp_path)

    result = archive_session(str(tmp_path), "ABC", "ABC001")

    assert result["moved"] == []
    assert len(result["missing"]) == 3
    assert snapshot(tmp_path) == before


def test_archive_keeps_audio_and_parts_in_workbench(tmp_path):
    others = [
        "ABC001w.wav",
        "ABC001_parte_000.wav",
        "ABC001_transcricao_final_parte_000.txt",
    ]
    for name in [*others, *SESSION_FILES]:
        write(tmp_path / "workbench" / name)

    archive_session(str(tmp_path), "ABC", "ABC001")

    assert sorted(p.name for p in (tmp_path / "workbench").iterdir()) == sorted(others)


# ----------------------------------------------------------------------
# migrate_legacy_files
# ----------------------------------------------------------------------

LEGACY = "Crônicas e Transcrições"


def test_migration_dry_run_is_the_default_and_changes_nothing(tmp_path):
    write(tmp_path / "ABC001_cronica.md")
    write(tmp_path / LEGACY / "ABC002_transcricao_final.txt")
    before = snapshot(tmp_path)

    result = migrate_legacy_files(str(tmp_path))

    assert result["moved"] == []
    assert len(result["planned"]) == 2
    assert snapshot(tmp_path) == before


def test_migration_moves_files_from_both_origins(tmp_path):
    write(tmp_path / "ABC001_cronica.md", "cronica")
    write(tmp_path / LEGACY / "ABC002_transcricao_final.txt", "transcricao")

    result = migrate_legacy_files(str(tmp_path), dry_run=False)

    assert len(result["moved"]) == 2
    chronicle = tmp_path / "archive" / "chronicles" / "ABC" / "ABC001_cronica.md"
    transcription = tmp_path / "archive" / "transcriptions" / "ABC" / "ABC002_transcricao_final.txt"
    assert chronicle.read_text(encoding="utf-8") == "cronica"
    assert transcription.read_text(encoding="utf-8") == "transcricao"
    assert not (tmp_path / "ABC001_cronica.md").exists()
    assert not (tmp_path / LEGACY / "ABC002_transcricao_final.txt").exists()


def test_migration_skips_name_found_in_both_origins(tmp_path):
    write(tmp_path / "ABC001_cronica.md", "da raiz")
    write(tmp_path / LEGACY / "ABC001_cronica.md", "da pasta antiga")
    before = snapshot(tmp_path)

    result = migrate_legacy_files(str(tmp_path), dry_run=False)

    assert result["moved"] == []
    assert len(result["conflicts"]) == 1
    assert snapshot(tmp_path) == before


def test_migration_does_not_overwrite_existing_destination(tmp_path):
    write(tmp_path / "ABC001_cronica.md", "novo")
    write(archived(tmp_path, "ABC001_cronica.md"), "antigo")
    before = snapshot(tmp_path)

    result = migrate_legacy_files(str(tmp_path), dry_run=False)

    assert result["moved"] == []
    assert len(result["conflicts"]) == 1
    assert snapshot(tmp_path) == before


def test_migration_ignores_parts_logs_and_audio(tmp_path):
    for name in [
        "ABC001_transcricao_final_parte_000.txt",
        "ABC001_log.md",
        "ABC001w.wav",
        "README.md",
    ]:
        write(tmp_path / name)
    before = snapshot(tmp_path)

    result = migrate_legacy_files(str(tmp_path), dry_run=False)

    assert result["moved"] == []
    assert result["conflicts"] == []
    assert snapshot(tmp_path) == before


def test_migration_filters_by_table_id_with_case(tmp_path):
    write(tmp_path / "ABC001_cronica.md")
    write(tmp_path / "Abc001_transcricao_final.txt")
    write(tmp_path / "XYZ001_cronica.md")

    result = migrate_legacy_files(str(tmp_path), dry_run=False, table_ids=["ABC"])

    assert len(result["moved"]) == 1
    assert (tmp_path / "Abc001_transcricao_final.txt").exists()
    assert (tmp_path / "XYZ001_cronica.md").exists()
