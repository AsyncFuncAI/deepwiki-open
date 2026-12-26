import numpy as np
import pytest
from adalflow.core.types import Document

from api.rag.pipeline import (
    count_chunks_without_embeddings,
    transform_documents_and_save_to_db,
)


def _doc(text: str, vector=None) -> Document:
    return Document(text=text, vector=vector, meta_data={})


class TestCountChunksWithoutEmbeddings:
    def test_returns_zero_when_every_chunk_has_a_vector(self):
        docs = [
            _doc("a", [1]),
            _doc("b", np.array([10, 11])),
            _doc("c", (10,)),
        ]
        assert count_chunks_without_embeddings(docs) == 0

    def test_counts_none_vector_as_missing(self):
        docs = [_doc("a", [1]), _doc("b", None)]
        assert count_chunks_without_embeddings(docs) == 1

    def test_counts_empty_vector_as_missing(self):
        docs = [_doc("a", []), _doc("b", [1])]
        assert count_chunks_without_embeddings(docs) == 1

    def test_counts_zero_shape_ndarray_as_missing(self):
        docs = [_doc("a", np.array(42)), _doc("b", np.array([1]))]
        assert count_chunks_without_embeddings(docs) == 1

    def test_counts_multiple_missing_chunks(self):
        docs = [_doc("a", None), _doc("b", []), _doc("c", [1]), _doc("d")]
        assert count_chunks_without_embeddings(docs) == 3


class TestTransformRaisesOnMissingEmbeddings:
    class BrokenTransformer:
        """Stands in for ToEmbeddings silently dropping some chunks."""

        def __call__(self, documents):
            for doc in documents[1:]:
                doc.vector = None
            return documents

    def test_raise_reports_count_of_silently_dropped_chunks(self, monkeypatch):
        import api.rag.pipeline as pipeline_mod

        monkeypatch.setattr(
            pipeline_mod,
            "prepare_data_pipeline",
            lambda *a, **kw: self.BrokenTransformer(),
        )
        with pytest.raises(Exception) as excinfo:
            transform_documents_and_save_to_db(
                [_doc(f"chunk{i}", [1]) for i in range(5)],
                "/tmp/nonexistent-post-validation-test/repo.pkl",
            )
        assert "4" in str(excinfo.value) and "of 5" in str(excinfo.value)

    def test_no_raise_and_db_returned_when_all_chunks_have_vectors(self, monkeypatch):
        import api.rag.pipeline as pipeline_mod

        class IdentityTransformer:
            def __call__(self, documents):
                return documents

            def to_dict(self):
                return {}

        monkeypatch.setattr(
            pipeline_mod,
            "prepare_data_pipeline",
            lambda *a, **kw: IdentityTransformer(),
        )
        db = transform_documents_and_save_to_db(
            [_doc(f"chunk{i}", [1]) for i in range(3)], "/tmp/db.pkl"
        )
        assert len(db.get_transformed_data(key="split_and_embed")) == 3
