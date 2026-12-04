import pytest

from api.rag.pipeline import read_all_documents


@pytest.fixture
def classification_repo(tmp_path):
    (tmp_path / "Dockerfile").write_text("FROM python:3.11-slim\n")
    (tmp_path / "Dockerfile.prod").write_text("FROM python:3.11-slim\n")
    (tmp_path / "docker-compose.yml").write_text("services: {}\n")
    (tmp_path / "code.py").write_text("x = 1\n")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "Dockerfile").write_text("FROM python:3.11-slim\n")
    return tmp_path


def _meta_by_name(docs):
    return {d.meta_data["file_path"]: d.meta_data for d in docs}


def test_dockerfile_is_code(classification_repo):
    docs = _meta_by_name(read_all_documents(str(classification_repo)))
    assert docs["Dockerfile"]["is_code"] is True
    assert docs["Dockerfile"]["is_implementation"] is True
    assert docs["Dockerfile.prod"]["is_code"] is True
    assert docs["Dockerfile.prod"]["is_implementation"] is True
    assert docs["sub/Dockerfile"]["is_code"] is True


def test_non_dockerfile_classification_unchanged(classification_repo):
    docs = _meta_by_name(read_all_documents(str(classification_repo)))
    assert docs["code.py"]["is_code"] is True
    assert docs["docker-compose.yml"]["is_code"] is False
