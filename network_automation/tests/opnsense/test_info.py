# network_automation/tests/opnsense/test_info.py

import pytest
from unittest.mock import MagicMock
from network_automation.results import OperationResult
from network_automation.platforms.opnsense.info import (
    _get_hostname,
    _get_opnsense_version,
    _get_freebsd_version,
    _get_uptime,
    _get_serial,
    _get_sku,
    _get_vm_guest,
    get_info,
    read_info,
    extract_discovery_facts,
    normalize_branch,
    is_newer_branch,
    normalize_version,
    is_newer_version,
)


_HOSTNAME = "fw01.example.com"
_OPNSENSE_VERSION = "OPNsense 24.7.2_1"
_FREEBSD_VERSION = "14.1-RELEASE-p6"
_UPTIME_RAW = "3:45PM up 10 days, 4:32, 1 user, load averages: 0.10, 0.08, 0.05"
_UPTIME_DURATION = "10 days, 4:32"
_LOAD_AVERAGES = (0.10, 0.08, 0.05)
_SERIAL = "66911"
_SKU = "DEC2752"
_VM_GUEST_NONE = "none"


# ---------- Fixtures ----------

@pytest.fixture
def fake_conn():
    return MagicMock()


# ---------- _get_hostname ----------

def test_get_hostname_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _HOSTNAME
    opnsense_client.conn = fake_conn

    assert _get_hostname(opnsense_client) == _HOSTNAME


def test_get_hostname_empty_raises(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = ""
    opnsense_client.conn = fake_conn

    with pytest.raises(ValueError, match="Hostname not found"):
        _get_hostname(opnsense_client)


# ---------- _get_opnsense_version ----------

def test_get_opnsense_version_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _OPNSENSE_VERSION
    opnsense_client.conn = fake_conn

    assert _get_opnsense_version(opnsense_client) == _OPNSENSE_VERSION


def test_get_opnsense_version_empty_raises(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = "   "
    opnsense_client.conn = fake_conn

    with pytest.raises(ValueError, match="OPNsense version not found"):
        _get_opnsense_version(opnsense_client)


# ---------- _get_freebsd_version / _get_uptime (best-effort) ----------

def test_get_freebsd_version_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _FREEBSD_VERSION
    opnsense_client.conn = fake_conn

    assert _get_freebsd_version(opnsense_client) == _FREEBSD_VERSION


def test_get_freebsd_version_command_error_returns_none(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = Exception("unknown command")
    opnsense_client.conn = fake_conn

    assert _get_freebsd_version(opnsense_client) is None


def test_get_uptime_parsing_returns_duration_and_loads(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _UPTIME_RAW
    opnsense_client.conn = fake_conn

    assert _get_uptime(opnsense_client) == (_UPTIME_DURATION, _LOAD_AVERAGES)


def test_get_uptime_short_form(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = (
        "11:13AM  up 54 mins, 1 user, load averages: 0.58, 0.56, 0.54"
    )
    opnsense_client.conn = fake_conn

    assert _get_uptime(opnsense_client) == ("54 mins", (0.58, 0.56, 0.54))


def test_get_uptime_empty_returns_none(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = ""
    opnsense_client.conn = fake_conn

    assert _get_uptime(opnsense_client) == (None, None)


def test_get_uptime_falls_back_to_raw_when_no_up_marker(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = "unexpected uptime output"
    opnsense_client.conn = fake_conn

    assert _get_uptime(opnsense_client) == ("unexpected uptime output", None)


def test_get_uptime_falls_back_when_loads_not_found(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = "11:13AM  up 54 mins"
    opnsense_client.conn = fake_conn

    assert _get_uptime(opnsense_client) == ("54 mins", None)


def test_get_serial_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _SERIAL + "\n"
    opnsense_client.conn = fake_conn

    assert _get_serial(opnsense_client) == _SERIAL


@pytest.mark.parametrize("output", ["", "   ", "To be filled by O.E.M.", "Not Specified", "None"])
def test_get_serial_missing_or_placeholder_returns_none(opnsense_client, fake_conn, output):
    fake_conn.send_command.return_value = output
    opnsense_client.conn = fake_conn

    assert _get_serial(opnsense_client) is None


def test_get_serial_command_error_returns_none(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = Exception("kenv: unable to get smbios.system.serial")
    opnsense_client.conn = fake_conn

    assert _get_serial(opnsense_client) is None


def test_get_sku_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = _SKU
    opnsense_client.conn = fake_conn

    assert _get_sku(opnsense_client) == _SKU
    fake_conn.send_command.assert_called_once_with("/bin/kenv -q smbios.system.sku")


def test_get_sku_missing_returns_none(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = ""
    opnsense_client.conn = fake_conn

    assert _get_sku(opnsense_client) is None


def test_get_vm_guest_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.return_value = "vmware\n"
    opnsense_client.conn = fake_conn

    assert _get_vm_guest(opnsense_client) == "vmware"
    fake_conn.send_command.assert_called_once_with("/sbin/sysctl -n kern.vm_guest")


def test_get_vm_guest_command_error_returns_none(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = Exception("unknown oid")
    opnsense_client.conn = fake_conn

    assert _get_vm_guest(opnsense_client) is None


# ---------- get_info ----------

def test_get_info_parsing(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        _VM_GUEST_NONE,
        _SERIAL,
        _SKU,
    ]
    opnsense_client.conn = fake_conn

    info = get_info(opnsense_client)

    assert info == {
        "units": [
            {
                "id": 0,
                "role": "master",
                "hostname": _HOSTNAME,
                "opnsense_version": _OPNSENSE_VERSION,
                "freebsd_version": _FREEBSD_VERSION,
                "uptime": _UPTIME_DURATION,
                "load_averages": _LOAD_AVERAGES,
                "vm_guest": _VM_GUEST_NONE,
                "serial": _SERIAL,
                "model": _SKU,
            }
        ]
    }
    assert opnsense_client.hostname == _HOSTNAME
    assert opnsense_client.opnsense_version == _OPNSENSE_VERSION


def test_get_info_vm_skips_smbios(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        "vmware",
    ]
    opnsense_client.conn = fake_conn

    unit = get_info(opnsense_client)["units"][0]

    assert unit["vm_guest"] == "vmware"
    assert unit["serial"] is None
    assert unit["model"] is None
    assert fake_conn.send_command.call_count == 5


def test_get_info_vm_guest_unknown_reads_smbios(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        "",
        _SERIAL,
        _SKU,
    ]
    opnsense_client.conn = fake_conn

    unit = get_info(opnsense_client)["units"][0]

    assert unit["vm_guest"] is None
    assert unit["serial"] == _SERIAL


def test_get_info_missing_version_raises(opnsense_client, fake_conn):
    fake_conn.send_command.side_effect = [_HOSTNAME, ""]
    opnsense_client.conn = fake_conn

    with pytest.raises(ValueError, match="OPNsense version not found"):
        get_info(opnsense_client)


# ---------- read_info workflow ----------

def test_read_info_returns_units(monkeypatch, opnsense_client, fake_conn):
    monkeypatch.setattr(opnsense_client, "connect", lambda: None)
    monkeypatch.setattr(opnsense_client, "disconnect", lambda: None)
    monkeypatch.setattr(opnsense_client, "_ensure_shell", lambda: None)

    opnsense_client.conn = fake_conn
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        _VM_GUEST_NONE,
        _SERIAL,
        _SKU,
    ]

    info = read_info(opnsense_client)

    assert isinstance(info, dict)
    assert "units" in info
    unit = info["units"][0]
    assert unit["hostname"] == _HOSTNAME
    assert unit["opnsense_version"] == _OPNSENSE_VERSION


def test_read_info_returns_result(monkeypatch, opnsense_client, fake_conn):
    monkeypatch.setattr(opnsense_client, "connect", lambda: None)
    monkeypatch.setattr(opnsense_client, "disconnect", lambda: None)
    monkeypatch.setattr(opnsense_client, "_ensure_shell", lambda: None)

    opnsense_client.conn = fake_conn
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        _VM_GUEST_NONE,
        _SERIAL,
        _SKU,
    ]

    result = read_info(opnsense_client, return_result=True)

    assert isinstance(result, OperationResult)
    assert result.success is True
    assert result.operation == "info"
    assert result.metadata["units"][0]["hostname"] == _HOSTNAME


def test_read_info_calls_ensure_shell(monkeypatch, opnsense_client, fake_conn):
    monkeypatch.setattr(opnsense_client, "connect", lambda: None)
    monkeypatch.setattr(opnsense_client, "disconnect", lambda: None)

    ensure_shell_mock = MagicMock()
    monkeypatch.setattr(opnsense_client, "_ensure_shell", ensure_shell_mock)

    opnsense_client.conn = fake_conn
    fake_conn.send_command.side_effect = [
        _HOSTNAME,
        _OPNSENSE_VERSION,
        _FREEBSD_VERSION,
        _UPTIME_RAW,
        _VM_GUEST_NONE,
        _SERIAL,
        _SKU,
    ]

    read_info(opnsense_client)

    ensure_shell_mock.assert_called_once()


def test_read_info_propagates_and_marks_failure(monkeypatch, opnsense_client, fake_conn):
    monkeypatch.setattr(opnsense_client, "connect", lambda: None)
    monkeypatch.setattr(opnsense_client, "disconnect", lambda: None)
    monkeypatch.setattr(opnsense_client, "_ensure_shell", lambda: None)

    opnsense_client.conn = fake_conn
    fake_conn.send_command.side_effect = ["", _OPNSENSE_VERSION]

    with pytest.raises(ValueError):
        read_info(opnsense_client)


# ---------- normalize_branch / is_newer_branch / normalize_version / is_newer_version ----------
#
# opnsense-version's real output is decorated ("OPNsense 26.1.11_10
# (amd64)"), not a bare version string - these must extract the version
# out of that, not just out of a bare "26.1.11_10".

def test_normalize_branch_from_decorated_version():
    assert normalize_branch("OPNsense 26.1.11_10 (amd64)") == (26, 1)


def test_normalize_branch_from_bare_version():
    assert normalize_branch("26.1") == (26, 1)


def test_normalize_branch_raises_when_no_version_found():
    with pytest.raises(ValueError, match="Cannot extract branch"):
        normalize_branch("garbage")


def test_is_newer_branch_true_across_decorated_versions():
    assert is_newer_branch(
        "OPNsense 26.1.11_10 (amd64)", "OPNsense 26.7 (amd64)"
    )


def test_is_newer_branch_false_within_same_branch():
    assert not is_newer_branch(
        "OPNsense 26.1 (amd64)", "OPNsense 26.1.11_10 (amd64)"
    )


def test_normalize_version_from_decorated_version():
    assert normalize_version("OPNsense 26.1.11_10 (amd64)") == (26, 1, 11, 0, 10)


def test_normalize_version_defaults_patch_and_build_to_zero():
    assert normalize_version("OPNsense 26.1 (amd64)") == (26, 1, 0, 0, 0)


def test_normalize_version_parses_hotfix_suffix():
    assert normalize_version("OPNsense 26.7.11p3 (amd64)") == (26, 7, 11, 3, 0)


def test_normalize_version_parses_hotfix_and_build_suffix():
    assert normalize_version("26.7.11p3_2") == (26, 7, 11, 3, 2)


def test_normalize_version_raises_when_no_version_found():
    with pytest.raises(ValueError, match="Cannot parse OPNsense version"):
        normalize_version("garbage")


def test_is_newer_version_true_within_same_branch():
    assert is_newer_version(
        "OPNsense 26.1 (amd64)", "OPNsense 26.1.11_10 (amd64)"
    )


def test_is_newer_version_false_when_unchanged():
    assert not is_newer_version(
        "OPNsense 26.1.11_10 (amd64)", "OPNsense 26.1.11_10 (amd64)"
    )


@pytest.mark.parametrize(
    "current, target",
    [
        ("OPNsense 26.7.11p2 (amd64)", "OPNsense 26.7.11p3 (amd64)"),
        ("OPNsense 26.10.1 (amd64)", "OPNsense 26.10.1p1 (amd64)"),
        ("OPNsense 26.7.11p3 (amd64)", "OPNsense 26.7.12 (amd64)"),
    ],
)
def test_is_newer_version_true_across_hotfix_suffix(current, target):
    assert is_newer_version(current, target) is True


def test_is_newer_version_false_when_hotfix_unchanged():
    assert is_newer_version(
        "OPNsense 26.7.11p3 (amd64)", "OPNsense 26.7.11p3 (amd64)"
    ) is False


# ---------- extract_discovery_facts ----------

def test_extract_discovery_facts_strips_decoration():
    units = [{"opnsense_version": "OPNsense 26.1.11_10 (amd64)", "serial": _SERIAL, "model": _SKU}]

    assert extract_discovery_facts(units) == {
        "serial": _SERIAL,
        "software_version": "26.1.11_10",
        "model": _SKU,
    }


def test_extract_discovery_facts_missing_serial():
    units = [{"opnsense_version": "OPNsense 26.1.11_10 (amd64)", "serial": None}]

    assert extract_discovery_facts(units)["serial"] is None


def test_extract_discovery_facts_bare_branch_version():
    units = [{"opnsense_version": "OPNsense 26.1 (amd64)"}]

    assert extract_discovery_facts(units)["software_version"] == "26.1"


def test_extract_discovery_facts_keeps_hotfix_suffix():
    units = [{"opnsense_version": "OPNsense 26.7.11p3 (amd64)"}]

    assert extract_discovery_facts(units)["software_version"] == "26.7.11p3"


def test_extract_discovery_facts_keeps_unknown_suffix():
    units = [{"opnsense_version": "OPNsense 26.7.r1 (amd64)"}]

    assert extract_discovery_facts(units)["software_version"] == "26.7.r1"


def test_extract_discovery_facts_raises_when_no_version_found():
    with pytest.raises(ValueError, match="Cannot parse OPNsense version"):
        extract_discovery_facts([{"opnsense_version": "garbage"}])
