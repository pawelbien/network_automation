# network_automation/tests/test_results.py

from network_automation.results import OperationResult

def test_operation_result_timing():
    result = OperationResult(success=True)

    result.mark_started()
    result.mark_finished()

    assert result.duration_seconds is not None
    assert result.duration_seconds >= 0


def test_operation_result_records_library_version():
    from network_automation import __version__

    result = OperationResult(success=True)

    assert result.metadata["library_version"] == __version__


def test_operation_result_records_library_version_with_explicit_metadata():
    from network_automation import __version__

    result = OperationResult(success=True, metadata={"backup_name": "x"})

    assert result.metadata == {"backup_name": "x", "library_version": __version__}
