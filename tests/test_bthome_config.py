"""Tests for the Python side of the bthome component (config validation, type tables)."""

import bthome
import esphome.config_validation as cv
from esphome.const import KEY_CORE, KEY_TARGET_PLATFORM
from esphome.core import CORE
import pytest


@pytest.fixture(autouse=True)
def platform():
    """Default to ESP32; tests override with set_platform()."""
    set_platform("esp32")
    yield
    CORE.reset()


def set_platform(name):
    CORE.reset()
    CORE.data[KEY_CORE] = {KEY_TARGET_PLATFORM: name}


# --- type tables -----------------------------------------------------------


@pytest.mark.parametrize("table", [bthome.SENSOR_TYPES, bthome.BINARY_SENSOR_TYPES])
def test_object_ids_unique_and_in_range(table):
    ids = [v[0] if isinstance(v, tuple) else v for v in table.values()]
    assert len(ids) == len(set(ids)), "duplicate BTHome object id"
    assert all(0x00 <= i <= 0xFF for i in ids)


def test_sensor_type_tuples_are_well_formed():
    for name, (object_id, size, signed, factor) in bthome.SENSOR_TYPES.items():
        assert isinstance(object_id, int), name
        assert size in (1, 2, 3, 4), name
        assert isinstance(signed, bool), name
        assert factor > 0, name


def test_sensor_and_binary_ids_do_not_overlap():
    sensor_ids = {v[0] for v in bthome.SENSOR_TYPES.values()}
    assert not sensor_ids & set(bthome.BINARY_SENSOR_TYPES.values())


# --- encryption key --------------------------------------------------------


def test_encryption_key_normalised():
    key = "231D39C1-D7CC-1AB1-AEE2-24CD096DB932"
    assert bthome.validate_encryption_key(key) == "231d39c1d7cc1ab1aee224cd096db932"


@pytest.mark.parametrize("key", ["", "abcd", "z" * 32, "0" * 31 + "g", "0" * 31, "0" * 33])
def test_encryption_key_rejected(key):
    with pytest.raises(cv.Invalid):
        bthome.validate_encryption_key(key)


# --- tx power --------------------------------------------------------------


def test_tx_power_esp32_maps_to_enum():
    assert bthome.validate_tx_power(0) == 4
    assert bthome.validate_tx_power("9dBm") == 7


def test_tx_power_esp32_rejects_unsupported():
    with pytest.raises(cv.Invalid):
        bthome.validate_tx_power(-40)


def test_tx_power_nrf52_passes_dbm_through():
    set_platform("nrf52")
    assert bthome.validate_tx_power(-40) == -40
    with pytest.raises(cv.Invalid):
        bthome.validate_tx_power(9)


# --- CONFIG_SCHEMA ---------------------------------------------------------


def test_defaults():
    cfg = bthome.CONFIG_SCHEMA({})
    assert cfg[bthome.CONF_MIN_INTERVAL].total_milliseconds == 1000
    assert cfg[bthome.CONF_MAX_INTERVAL].total_milliseconds == 1000
    assert cfg[bthome.CONF_BLE_STACK] == "bluedroid"
    assert cfg[bthome.CONF_RETRANSMIT_COUNT] == 0


def test_min_interval_above_max_rejected():
    with pytest.raises(cv.Invalid, match="min_interval"):
        bthome.CONFIG_SCHEMA({"min_interval": "5s", "max_interval": "2s"})


@pytest.mark.parametrize("value", ["500ms", "11s"])
def test_interval_range(value):
    with pytest.raises(cv.Invalid):
        bthome.CONFIG_SCHEMA({"min_interval": value})


@pytest.mark.parametrize("value", ["bluedroid", "NimBLE"])
def test_ble_stack_accepted_case_insensitive(value):
    assert bthome.CONFIG_SCHEMA({"ble_stack": value})["ble_stack"] == value.lower()


def test_ble_stack_rejected():
    with pytest.raises(cv.Invalid):
        bthome.CONFIG_SCHEMA({"ble_stack": "other"})


def test_retransmit_count_limit():
    with pytest.raises(cv.Invalid):
        bthome.CONFIG_SCHEMA({"retransmit_count": 11})


def test_unknown_sensor_type_rejected():
    with pytest.raises(cv.Invalid):
        bthome.CONFIG_SCHEMA({"sensors": [{"type": "nope", "id": "s1"}]})


def test_unknown_binary_sensor_type_rejected():
    with pytest.raises(cv.Invalid):
        bthome.CONFIG_SCHEMA({"binary_sensors": [{"type": "nope", "id": "b1"}]})


def test_sensor_type_case_insensitive():
    cfg = bthome.CONFIG_SCHEMA({"sensors": [{"type": "Temperature", "id": "s1"}]})
    assert cfg["sensors"][0]["type"] == "temperature"
