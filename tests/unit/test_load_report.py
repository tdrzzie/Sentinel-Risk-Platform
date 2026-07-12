from tests.load.simple_api_load import percentile


def test_percentile_handles_empty_and_ordered_samples() -> None:
    assert percentile([], 0.95) == 0
    assert percentile([50, 10, 40, 20, 30], 0.5) == 30
    assert percentile([50, 10, 40, 20, 30], 0.95) == 50
