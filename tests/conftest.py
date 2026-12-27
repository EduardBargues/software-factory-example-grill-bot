from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from tests.dsl import Scenario


@pytest.fixture
def scenario(mocker: MockerFixture, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Scenario:
    return Scenario(mocker, tmp_path, caplog)
