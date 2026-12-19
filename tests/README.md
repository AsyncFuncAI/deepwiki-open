# DeepWiki Tests

This directory contains the DeepWiki test suite, organized by type and scope.

## Directory Structure

```
tests/
|-- unit/                 # Unit tests - test individual components in isolation
|   |-- test_google_embedder.py
|   `-- test_all_embedders.py
|-- integration/          # Integration tests - test component interactions
|   `-- test_full_integration.py
|-- api/                  # Manual API streaming client
|   `-- test_api.py
|-- backend/              # Backend tests for RAG, routers, schemas, and services
|-- frontend/             # JavaScript tests
|-- test_extract_repo_name.py  # Repository-name regression tests
`-- run_tests.py          # Category-based test runner script
```

## Running Tests

### Pytest Discovery

`pytest.ini` configures pytest to discover Python tests under `tests/`.

```bash
python -m pytest
```

From the repository root, use `-P api` to select the Poetry environment in `api/` while keeping the shell's working directory:

```bash
poetry -P api run python -m pytest
```

To run only the backend tests:

```bash
poetry -P api run python -m pytest tests/backend
```

### Category-Based Test Runner

The script runner can launch the standalone unit and integration checks by category.

```bash
python tests/run_tests.py --unit
python tests/run_tests.py --integration
```

### Individual Test Files

```bash
# Unit tests
python -m pytest tests/unit/test_google_embedder.py
python -m pytest tests/unit/test_all_embedders.py

# Integration tests
python -m pytest tests/integration/test_full_integration.py

# Repository-name regression tests
python -m pytest tests/test_extract_repo_name.py
```

## Test Requirements

### Environment Variables

- `GOOGLE_API_KEY`: Required for Google AI embedder tests
- `OPENAI_API_KEY`: Required for some integration tests
- `DEEPWIKI_EMBEDDER_TYPE`: Set to `google` for Google embedder tests

### Dependencies

With Python 3.11 or later, install the dependencies from the repository root:

```bash
python -m pip install "poetry>=2.0"
poetry -P api install
```

The test dependencies are declared in `api/pyproject.toml`.

## Test Categories

### Unit Tests

- Purpose: Test individual components in isolation
- Speed: Fast
- Dependencies: Minimal external dependencies
- Examples: Embedder response parsing and configuration loading

### Integration Tests

- Purpose: Test how components work together
- Speed: Medium
- Dependencies: May require API keys and external services
- Examples: End-to-end embedding pipeline and RAG workflow

### API Tests

- Purpose: Test HTTP endpoints and WebSocket connections
- Speed: Medium-slow
- Dependencies: Requires a running API server
- Examples: Chat completion endpoints and streaming responses

## Adding New Tests

1. Choose the right category: unit, integration, API, or focused regression.
2. Place tests in the appropriate subdirectory under `tests/`.
3. Follow the naming convention: `test_<component_name>.py`.
4. Add the project root to `sys.path` when needed.
5. Add docstrings or clear test names explaining what the test covers.
6. Update this README when adding new test files or commands.

## Troubleshooting

### Import Errors

If you get import errors, ensure the test file includes the project root path setup:

```python
from pathlib import Path
import sys

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
```

Adjust the parent traversal to match the test file's depth under `tests/`.

### API Key Issues

Make sure you have a `.env` file in the project root with the required API keys:

```bash
GOOGLE_API_KEY=your_google_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
DEEPWIKI_EMBEDDER_TYPE=google
```

### Server Dependencies

Start FastAPI from the repository root using the Poetry environment. The server listens on port 8001 by default.

```bash
poetry -P api run python -m api.main
```
