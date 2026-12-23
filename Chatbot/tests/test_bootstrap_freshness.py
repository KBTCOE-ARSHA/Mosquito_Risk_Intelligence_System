"""Focused offline tests for content-aware local Chroma freshness."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import bootstrap


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    raw = tmp_path / "raw" / "docs"
    knowledge = tmp_path / "dataset" / "knowledge"
    raw.mkdir(parents=True)
    knowledge.mkdir(parents=True)
    (raw / "a.txt").write_bytes(b"alpha\r\n")
    (raw / "b.pdf").write_bytes(b"%PDF-demo")
    (raw / "SOURCES.json").write_bytes(b"[]\n")
    monkeypatch.setattr(bootstrap, "PROJECT_ROOT", tmp_path)

    import src.enhanced_ingest as enhanced_ingest

    monkeypatch.setattr(enhanced_ingest, "RAW_DOCS_DIR", str(raw))
    monkeypatch.setattr(enhanced_ingest, "KNOWLEDGE_DIR", str(knowledge))
    return raw, knowledge


def test_fingerprint_is_deterministic_and_includes_paths_bytes_and_manifest(corpus):
    raw, _ = corpus
    original = bootstrap.corpus_fingerprint()
    assert bootstrap.corpus_fingerprint() == original

    (raw / "a.txt").write_bytes(b"changed")
    content_changed = bootstrap.corpus_fingerprint()
    assert content_changed != original

    (raw / "a.txt").rename(raw / "renamed.txt")
    assert bootstrap.corpus_fingerprint() != content_changed

    before_manifest = bootstrap.corpus_fingerprint()
    (raw / "SOURCES.json").write_bytes(b"[{\"file\":\"renamed.txt\"}]\n")
    assert bootstrap.corpus_fingerprint() != before_manifest


def test_added_and_removed_documents_change_fingerprint(corpus):
    raw, _ = corpus
    original = bootstrap.corpus_fingerprint()
    added = raw / "new.txt"
    added.write_bytes(b"new")
    assert bootstrap.corpus_fingerprint() != original
    added.unlink()
    assert bootstrap.corpus_fingerprint() == original


@pytest.mark.parametrize("changed_input", ["document", "manifest"])
def test_same_filename_content_or_manifest_change_rebuilds(corpus, tmp_path, monkeypatch, changed_input):
    raw, _ = corpus
    index_dir = tmp_path / "index"
    original_sources = bootstrap.corpus_sources()
    bootstrap._write_fingerprint(index_dir, bootstrap.corpus_fingerprint())
    if changed_input == "document":
        (raw / "a.txt").write_bytes(b"same name, new content")
    else:
        (raw / "SOURCES.json").write_bytes(b"[{\"file\":\"a.txt\",\"title\":\"changed\"}]\n")

    state = {"built": False}
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: bootstrap.corpus_sources() if state["built"] else original_sources,
        count=lambda: 10,
        ingest=lambda: state.update(built=True),
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert state["built"]
    assert bootstrap._read_fingerprint(index_dir) == bootstrap.corpus_fingerprint()


@pytest.mark.parametrize("path_change", ["added", "removed", "renamed"])
def test_document_path_set_change_rebuilds(corpus, tmp_path, monkeypatch, path_change):
    raw, _ = corpus
    index_dir = tmp_path / "index"
    original_sources = bootstrap.corpus_sources()
    bootstrap._write_fingerprint(index_dir, bootstrap.corpus_fingerprint())
    if path_change == "added":
        (raw / "new.txt").write_bytes(b"new")
    elif path_change == "removed":
        (raw / "a.txt").unlink()
    else:
        (raw / "a.txt").rename(raw / "renamed.txt")

    state = {"built": False}
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: bootstrap.corpus_sources() if state["built"] else original_sources,
        count=lambda: 10,
        ingest=lambda: state.update(built=True),
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert state["built"]
    assert bootstrap._read_fingerprint(index_dir) == bootstrap.corpus_fingerprint()


def _stub_retrieval(monkeypatch, index_dir: Path, *, current_sources, count, ingest):
    import src.vectorstore as vectorstore
    import src.enhanced_ingest as enhanced_ingest

    monkeypatch.setattr(vectorstore, "PINECONE_API_KEY", "")
    monkeypatch.setattr(vectorstore, "ENHANCED_CHROMA_DIR", index_dir)
    monkeypatch.setattr(bootstrap, "indexed_sources", lambda _path: set(current_sources()))
    monkeypatch.setattr(bootstrap, "chroma_count", lambda _path: count())
    monkeypatch.setattr(enhanced_ingest, "main", ingest)


def test_missing_index_rebuilds_and_persists_fingerprint_only_after_success(corpus, tmp_path, monkeypatch):
    index_dir = tmp_path / "index"
    state = {"built": False, "calls": 0}
    expected = bootstrap.corpus_sources()

    def ingest():
        state["calls"] += 1
        state["built"] = True

    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: expected if state["built"] else set(),
        count=lambda: 10 if state["built"] else 0,
        ingest=ingest,
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert state["calls"] == 1
    assert bootstrap._read_fingerprint(index_dir) == bootstrap.corpus_fingerprint()


def test_unchanged_index_skips_rebuild(corpus, tmp_path, monkeypatch):
    index_dir = tmp_path / "index"
    expected = bootstrap.corpus_sources()
    bootstrap._write_fingerprint(index_dir, bootstrap.corpus_fingerprint())
    calls = []
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: expected,
        count=lambda: 10,
        ingest=lambda: calls.append(True),
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert calls == []


@pytest.mark.parametrize("fingerprint_state", ["missing", "legacy", "changed"])
def test_missing_legacy_or_changed_fingerprint_rebuilds(corpus, tmp_path, monkeypatch, fingerprint_state):
    index_dir = tmp_path / "index"
    expected = bootstrap.corpus_sources()
    if fingerprint_state == "legacy":
        index_dir.mkdir()
        (index_dir / bootstrap.CORPUS_FINGERPRINT_FILE).write_text("not-a-sha\n", encoding="ascii")
    elif fingerprint_state == "changed":
        bootstrap._write_fingerprint(index_dir, "0" * 64)
    calls = []
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: expected,
        count=lambda: 10,
        ingest=lambda: calls.append(True),
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert calls == [True]
    assert bootstrap._read_fingerprint(index_dir) == bootstrap.corpus_fingerprint()


def test_reindex_always_rebuilds(corpus, tmp_path, monkeypatch):
    index_dir = tmp_path / "index"
    expected = bootstrap.corpus_sources()
    bootstrap._write_fingerprint(index_dir, bootstrap.corpus_fingerprint())
    calls = []
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: expected,
        count=lambda: 10,
        ingest=lambda: calls.append(True),
    )
    bootstrap.prepare_retrieval(check_only=False, reindex=True)
    assert calls == [True]


def test_check_is_read_only_and_reports_stale(corpus, tmp_path, monkeypatch):
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    sentinel = index_dir / "sentinel"
    sentinel.write_text("unchanged", encoding="ascii")
    calls = []
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: set(),
        count=lambda: 0,
        ingest=lambda: calls.append(True),
    )
    bootstrap.failures.clear()
    before = {p.name: p.read_bytes() for p in index_dir.iterdir()}
    bootstrap.prepare_retrieval(check_only=True, reindex=False)
    after = {p.name: p.read_bytes() for p in index_dir.iterdir()}
    assert calls == []
    assert before == after
    assert "retrieval index" in bootstrap.failures
    bootstrap.failures.clear()


def test_failed_rebuild_does_not_persist_fingerprint(corpus, tmp_path, monkeypatch):
    index_dir = tmp_path / "index"
    bootstrap._write_fingerprint(index_dir, "0" * 64)
    _stub_retrieval(
        monkeypatch, index_dir,
        current_sources=lambda: set(),
        count=lambda: 0,
        ingest=lambda: None,
    )
    bootstrap.failures.clear()
    bootstrap.prepare_retrieval(check_only=False, reindex=False)
    assert bootstrap._read_fingerprint(index_dir) is None
    assert "retrieval index" in bootstrap.failures
    bootstrap.failures.clear()


def test_embedding_change_invalidates_index(corpus, monkeypatch):
    from src import vectorstore
    original = bootstrap.corpus_fingerprint()
    monkeypatch.setattr(vectorstore, "EMBEDDING_MODEL_NAME", "another-encoder")
    assert bootstrap.corpus_fingerprint() != original


def test_preparation_refuses_unmanaged_serving_path(tmp_path, monkeypatch):
    from src import vectorstore
    monkeypatch.setattr(vectorstore, "PINECONE_API_KEY", "")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "custom"))
    monkeypatch.setattr(bootstrap, "failures", [])
    bootstrap.prepare_retrieval(False, False)
    assert bootstrap.failures == ["retrieval index"]
    assert not (tmp_path / "custom").exists()
