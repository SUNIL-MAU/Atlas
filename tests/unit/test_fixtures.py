import pytest


@pytest.mark.api
def test_sample(sample_document):
    assert sample_document["filename"] == "boiler_manual.pdf"
    assert sample_document["file_type"] == "pdf"
