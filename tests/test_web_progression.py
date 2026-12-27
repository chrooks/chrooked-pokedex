"""Progression map routes (#144 M2): list, detail, region image, slug guard."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chrooked_pokedex.web.app import create_app

_FIXTURE = Path(__file__).parent / "fixtures" / "progression" / "minimal.json"
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _namespace(ruleset: Path, slug: str, *, label: str, with_map: bool = True) -> Path:
    ns = ruleset / "targets" / slug
    ns.mkdir(parents=True)
    (ns / "meta.yaml").write_text(f"engine: essentials\nlabel: {label}\nslug: {slug}\n")
    if with_map:
        (ns / "progression").mkdir()
        shutil.copyfile(_FIXTURE, ns / "progression" / "progression.json")
        (ns / "progression" / "region.png").write_bytes(_PNG)
    return ns


@pytest.fixture()
def ruleset(tmp_path: Path) -> Path:
    root = tmp_path / "ruleset"
    _namespace(root, "solar-eclipse", label="Solar Eclipse")
    _namespace(root, "nova", label="Nova", with_map=False)
    return root


def _client(ruleset: Path, tmp_path: Path, targets: list[dict] | None = None) -> TestClient:
    registry = tmp_path / "targets.json"
    registry.write_text(json.dumps(targets or []))
    return TestClient(create_app(ruleset_dir=ruleset, targets_path=registry))


@pytest.mark.integration
def test_list_names_only_namespaces_with_a_map(ruleset: Path, tmp_path: Path) -> None:
    body = _client(ruleset, tmp_path).get("/api/progression").json()
    assert body == [
        {"slug": "solar-eclipse", "label": "Solar Eclipse", "engine": "essentials", "target_id": None}
    ]


@pytest.mark.integration
def test_list_links_the_first_registered_target(ruleset: Path, tmp_path: Path) -> None:
    targets = [
        {"id": "aaa", "label": "Nova", "path": "/x", "engine": "essentials", "namespace": "nova"},
        {"id": "bbb", "label": "SE", "path": "/y", "engine": "essentials", "namespace": "solar-eclipse"},
        {"id": "ccc", "label": "SE2", "path": "/z", "engine": "essentials", "namespace": "solar-eclipse"},
    ]
    body = _client(ruleset, tmp_path, targets).get("/api/progression").json()
    assert body[0]["target_id"] == "bbb"


@pytest.mark.integration
def test_detail_serves_the_map(ruleset: Path, tmp_path: Path) -> None:
    resp = _client(ruleset, tmp_path).get("/api/progression/solar-eclipse")
    assert resp.status_code == 200
    assert resp.json() == json.loads(_FIXTURE.read_text())


@pytest.mark.integration
def test_region_image_is_served_as_png(ruleset: Path, tmp_path: Path) -> None:
    resp = _client(ruleset, tmp_path).get("/api/progression/solar-eclipse/region.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.content == _PNG


@pytest.mark.integration
def test_unknown_slug_is_404_naming_it(ruleset: Path, tmp_path: Path) -> None:
    client = _client(ruleset, tmp_path)
    for path in ("/api/progression/nope", "/api/progression/nova", "/api/progression/nope/region.png"):
        resp = client.get(path)
        assert resp.status_code == 404, path
        assert "nope" in resp.json()["detail"] or "nova" in resp.json()["detail"]


@pytest.mark.integration
def test_off_contract_file_is_404_with_the_problem(ruleset: Path, tmp_path: Path) -> None:
    path = ruleset / "targets" / "solar-eclipse" / "progression" / "progression.json"
    raw = json.loads(path.read_text())
    del raw["species"]
    path.write_text(json.dumps(raw))
    resp = _client(ruleset, tmp_path).get("/api/progression/solar-eclipse")
    assert resp.status_code == 404
    assert "missing 'species'" in resp.json()["detail"]


@pytest.mark.integration
@pytest.mark.parametrize("slug", ["Solar", "..", "-x", "a_b", "%2e%2e"])
def test_malformed_slug_is_rejected(ruleset: Path, tmp_path: Path, slug: str) -> None:
    resp = _client(ruleset, tmp_path).get(f"/api/progression/{slug}")
    assert 400 <= resp.status_code < 500
    assert resp.status_code != 200


@pytest.mark.integration
def test_traversal_never_reaches_a_file(ruleset: Path, tmp_path: Path) -> None:
    resp = _client(ruleset, tmp_path).get("/api/progression/..%2F..%2Fsecret")
    assert 400 <= resp.status_code < 500
