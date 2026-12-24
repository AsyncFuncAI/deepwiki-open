from functools import partial

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.repository import Repo
from api.routers.codemap import router
from api.services import codemap
from api.schemas import CodeMap
from api.services.codemap import _ground_citations, read_repo_file

GBK_SOURCE = "def main():\n    # 读取配置文件\n    load_config()\n"


def _write_gbk_file(tmp_path):
    (tmp_path / "main.py").write_bytes(GBK_SOURCE.encode("gbk"))


REMOTE = "https://github.com/example/demo"


@pytest.fixture
def clone(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(codemap, "Repo", partial(Repo, root_path=str(cache)))
    root = cache / "example_demo"
    root.mkdir(parents=True)
    _write_gbk_file(root)
    return root


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.mark.parametrize("provider", ["github", "gitlab", "bitbucket"])
def test_read_repo_file_decodes_gbk(clone, provider):
    assert read_repo_file(REMOTE, provider, "main.py") == GBK_SOURCE


def test_remote_file_route(client, clone):
    response = client.get("/codemap/file", params={"repo_url": REMOTE, "file_path": "main.py"})
    assert response.status_code == 200
    assert response.json()["content"] == GBK_SOURCE


@pytest.mark.parametrize("provider", ["github", "local"])
def test_reject_local_before_processing(client, tmp_path, provider):
    _write_gbk_file(tmp_path)
    params = {"repo_url": str(tmp_path), "type": provider}
    response = client.get("/codemap/file", params={**params, "file_path": "main.py"})
    assert response.status_code == 400
    payload = {**params, "question": "Explain startup"}
    assert client.post("/codemap/stream", json=payload).status_code == 400
    with client.websocket_connect("/ws/codemap") as ws:
        ws.send_json(payload)
        assert ws.receive_json()["type"] == "error"


def test_reject_outside_and_metadata(clone, tmp_path):
    _write_gbk_file(tmp_path)
    (clone / "linked").symlink_to(tmp_path / "main.py")
    (clone / ".git").mkdir()
    _write_gbk_file(clone / ".git")
    for path in ("linked", ".git/main.py", "../main.py", str(tmp_path / "main.py")):
        with pytest.raises(ValueError):
            read_repo_file(REMOTE, "github", path)


def test_reject_symlinked_clone(clone, tmp_path):
    clone.rename(tmp_path / "other")
    clone.symlink_to(tmp_path / "other")
    with pytest.raises(ValueError):
        read_repo_file(REMOTE, "github", "main.py")


def test_ground_citations_in_gbk_file(tmp_path):
    _write_gbk_file(tmp_path)
    codemap = CodeMap.model_validate(
        {
            "title": "Startup",
            "sections": [
                {
                    "id": "1",
                    "title": "Load config",
                    "steps": [
                        {
                            "id": "1a",
                            "label": "Read the config file",
                            "citation": {
                                "file_path": "main.py",
                                "start_line": 10,
                                "end_line": 10,
                                "snippet": "    # 读取配置文件\n    load_config()",
                            },
                        }
                    ],
                }
            ],
        }
    )

    _ground_citations(codemap, str(tmp_path))

    citation = codemap.sections[0].steps[0].citation
    assert (citation.start_line, citation.end_line) == (2, 3)


def test_structure_requires_explicit_public_root(tmp_path, monkeypatch):
    from api.routers.wiki import router as wiki_router

    app = FastAPI()
    app.include_router(wiki_router)
    public = tmp_path / "public"
    public.mkdir()
    private = tmp_path / "other.md"
    private.write_text("outside")
    readme = public / "README.md"
    readme.symlink_to(private)
    monkeypatch.delenv("DEEPWIKI_PUBLIC_LOCAL_REPOS", raising=False)
    with TestClient(app) as http:
        def tree(folder):
            return http.get("/local_repo/structure", params={"path": str(folder)})

        assert tree(public).status_code == 403
        monkeypatch.setenv("DEEPWIKI_PUBLIC_LOCAL_REPOS", str(public))
        assert tree(tmp_path).status_code == 403
        assert tree(public).json() == {"file_tree": "", "readme": ""}
        readme.unlink()
        readme.write_text("public")
        assert tree(public).json()["readme"] == "public"
