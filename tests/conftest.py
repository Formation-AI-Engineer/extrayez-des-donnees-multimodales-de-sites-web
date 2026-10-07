import io

import pytest
from PIL import Image

from checkit.config import Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Configuration de test : sans .env, sans attente, données dans un dossier temporaire."""
    return Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        request_delay_seconds=0,
        http_backoff_seconds=0,
        http_max_retries=3,
        image_max_bytes=50_000,
        google_factcheck_api_key="test-google-key",
        newsdata_api_key="test-newsdata-key",
    )


def make_image_bytes(fmt: str = "PNG", size: tuple[int, int] = (64, 48)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color=(200, 30, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def png_bytes() -> bytes:
    return make_image_bytes()
