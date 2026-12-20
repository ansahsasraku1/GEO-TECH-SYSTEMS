import pytest

from utils import storage


@pytest.fixture(autouse=True)
def _fresh_read_cache():
    """Each test starts with an empty read cache."""
    storage.invalidate_cache()
    yield
    storage.invalidate_cache()
