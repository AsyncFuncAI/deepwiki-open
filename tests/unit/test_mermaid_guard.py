"""Unit-Tests fuer api/mermaid_guard (Mermaid-Sanitizer + Validierung).

Portiert aus helm/Wiki/tests/test_mermaid_guard.py (Patch 0004). Befund
2026-11-30: generierte Diagramme enthalten unquotierte Node-Labels mit
Sonderzeichen (`CLI[CLI Layer: main()]`) — Mermaid bricht dort mit
Syntaxfehler. Kasuistik entnommen aus dem echten Wiki-Cache von
ulbi/SortImages.
"""

import textwrap

from api import mermaid_guard as mg

MERRAID_DIRECTIVE_RE = mg.MERRAID_DIRECTIVE_RE
diagram_errors = mg.diagram_errors
merge_repaired_content = mg.merge_repaired_content
sanitize_block = mg.sanitize_block
sanitize_content = mg.sanitize_content


class TestSanitizeBlock:
    def test_unquoted_label_with_parens_and_colon(self):
        block = "graph TD\n    CLI[CLI Layer: main()] --> Orchestration[Orchestration: sort_images()]"
        out = sanitize_block(block)
        assert 'CLI["CLI Layer: main()"]' in out
        assert 'Orchestration["Orchestration: sort_images()"]' in out

    def test_label_with_embedded_quotes(self):
        block = 'graph TD\n    Command[python -c "import sortinfolder"]'
        out = sanitize_block(block)
        assert 'Command["python -c &quot;import sortinfolder&quot;"]' in out

    def test_quoted_labels_untouched(self):
        block = 'graph TD\n    A["main() CLI"] --> B["sort_images()"]'
        assert sanitize_block(block) == block

    def test_diamond_decision_with_question_mark_untouched(self):
        block = "graph TD\n    Fallback{FEXIF missing?}"
        assert sanitize_block(block) == block

    def test_edge_pipes_untouched(self):
        block = "graph TD\n    A -->|Yes| B[sys.exit(1)]"
        out = sanitize_block(block)
        assert "-->|Yes|" in out
        assert 'B["sys.exit(1)"]' in out

    def test_stadium_shape_untouched(self):
        block = "graph TD\n    Start([Start]) --> Walk[os.walk basepath]"
        out = sanitize_block(block)
        assert "Start([Start])" in out
        assert "Walk[os.walk basepath]" in out

    def test_multi_line_graph_all_labels(self):
        block = textwrap.dedent(
            """\
            graph TD
                A[main()] --> B[argparse.parse_args()]
                B --> C[Validate --log level]
            """
        )
        out = sanitize_block(block)
        assert 'A["main()"]' in out
        assert 'B["argparse.parse_args()"]' in out
        assert "C[Validate --log level]" in out

    def test_sequence_diagram_untouched(self):
        block = textwrap.dedent(
            """\
            sequenceDiagram
                participant W as Worker thread
                W->>P: Submit file path
                P-->>W: Return success (skipped)
            """
        )
        assert sanitize_block(block) == block


class TestDiagramErrors:
    def test_missing_directive_is_error(self):
        errs = diagram_errors("A[x] --> B[y]")
        assert any("directive" in e for e in errs)

    def test_valid_flowchart_no_errors(self):
        errs = diagram_errors('flowchart TD\n    A["f(x)"] --> B["y: z"]')
        assert errs == []

    def test_cylinder_shape_fixed_by_sanitize(self):
        block = "graph TD\n    A[(x: y)]"
        out = sanitize_block(block)
        assert '[("x: y")]' in out
        assert diagram_errors(out) == []


class TestSanitizeContent:
    def test_content_fences_left_in_place(self):
        content = (
            "Intro\n\n```mermaid\n"
            "graph TD\n    CLI[CLI Layer: main()] --> W[Worker]\n"
            "```\n\nOutro"
        )
        out = sanitize_content(content)
        assert "```mermaid" in out
        assert 'CLI["CLI Layer: main()"]' in out
        assert "Outro" in out

    def test_non_mermaid_fences_untouched(self):
        content = "```python\ndef f():\n    return A[cli layer: main()]\n```"
        assert sanitize_content(content) == content


class TestRepairHelpers:
    def test_blocks_needing_repair_finds_unfixable(self):
        content = (
            "text\n\n```mermaid\nmain paragraph, no diagram here\n```\n\nmore"
        )
        broken = mg.blocks_needing_repair(content)
        assert len(broken) == 1
        block, errs = broken[0]
        assert "directive" in errs[0]

    def test_blocks_needing_repair_skips_sanitized_ok(self):
        content = (
            "text\n\n```mermaid\n"
            "graph TD\n    CLI[CLI Layer: main()] --> W[Worker]\n"
            "```\n\nmore"
        )
        assert mg.blocks_needing_repair(content) == []

    def test_merge_repaired_content_replaces_block(self):
        old_block = "graph TD\n    A[broken: (x)]"
        repaired = 'graph TD\n    A["fixed"]'
        content = f"before\n\n```mermaid\n{old_block}\n```\n\nafter"
        out = merge_repaired_content(content, old_block, repaired)
        assert 'graph TD\n    A["fixed"]' in out
        assert "broken" not in out
        assert "before" in out and "after" in out

    def test_merge_strips_fences_from_model_reply(self):
        old_block = "graph TD\n    A[x]"
        repaired = '```mermaid\ngraph TD\n    A["x: (y)"]\n```'
        content = f"```mermaid\n{old_block}\n```"
        out = merge_repaired_content(content, old_block, repaired)
        assert 'graph TD\n    A["x: (y)"]' in out
        assert out.count("```") == 2


class TestDirectiveRegex:
    def test_directive_re_matches(self):
        assert MERRAID_DIRECTIVE_RE.match("graph TD")
        assert MERRAID_DIRECTIVE_RE.match("flowchart LR")
        assert not MERRAID_DIRECTIVE_RE.match("sequenceDiagram")

    def test_sanitized_sortimages_cache_diagrams_have_no_errors(self):
        block = (
            "graph TD\n"
            "    CLI[CLI Layer: main()] --> Orchestration[Orchestration: sort_images()]\n"
            "    Orchestration --> Worker[Worker: process_image()]\n"
            "    Worker --> Filesystem[Filesystem: Output Tree]"
        )
        assert diagram_errors(sanitize_block(block)) == []
