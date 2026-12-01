"""Sensor platform for Miele Plus."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData
from homeassistant.util import dt as dt_util

from .const import PROGRAM_STATES, STATUS_KEYS, MieleStatus
from .coordinator import MieleConfigEntry, MieleCoordinator
from .entity import MieleEntity, MieleEntityDescription, async_setup_device_entities
from .models import MieleDevice

PARALLEL_UPDATES = 0

STATUS_OPTIONS = sorted({*STATUS_KEYS.values(), "unknown"})


@dataclass(frozen=True, kw_only=True)
class MieleSensorDescription(MieleEntityDescription, SensorEntityDescription):
    """Describes a Miele sensor."""

    value_fn: Callable[[MieleDevice], Any]
    attr_fn: Callable[[MieleDevice], dict[str, Any]] | None = None
    # Value reported while the appliance is offline (e.g. smart plug off)
    off_value: Any = None
    use_off_value: bool = True
    # Also report off_value while the appliance is connected but switched off
    off_when_switched_off: bool = False


# Placeholder for a localized "Off" text on free-text sensors
OFF_TEXT = object()
OFF_TEXTS = {"de": "Aus", "en": "Off", "fr": "Arrêt", "it": "Spento", "nl": "Uit", "es": "Apagado"}


def _washer(dev: MieleDevice) -> bool:
    return dev.is_washer


def _oven(dev: MieleDevice) -> bool:
    return dev.is_oven


def _in_program(dev: MieleDevice, value: Any, idle: Any = 0) -> Any:
    return value if dev.status_raw in PROGRAM_STATES else idle


SENSORS: tuple[MieleSensorDescription, ...] = (
    MieleSensorDescription(
        key="status",
        off_value="off",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value_fn=lambda d: d.status_key,
        attr_fn=lambda d: {
            "status_raw": d.status_raw,
            "status_localized": d.status_localized,
        },
    ),
    MieleSensorDescription(
        key="program",
        off_value=OFF_TEXT,
        off_when_switched_off=True,
        translation_key="program",
        value_fn=lambda d: d.program_name,
        attr_fn=lambda d: {"program_id": d.program_id, "program_type": d.program_type},
    ),
    MieleSensorDescription(
        key="program_phase",
        off_value=OFF_TEXT,
        off_when_switched_off=True,
        translation_key="program_phase",
        value_fn=lambda d: _in_program(d, d.program_phase, None),
        attr_fn=lambda d: {"program_phase_raw": d.program_phase_raw},
    ),
    MieleSensorDescription(
        key="remaining_time",
        off_value=0,
        translation_key="remaining_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _in_program(d, d.remaining_minutes),
    ),
    MieleSensorDescription(
        key="elapsed_time",
        off_value=0,
        translation_key="elapsed_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _in_program(d, d.display_elapsed_minutes),
    ),
    MieleSensorDescription(
        key="progress",
        off_value=0,
        translation_key="progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.progress if d.progress is not None else 0,
    ),
    MieleSensorDescription(
        key="spin_speed",
        exists_fn=_washer,
        off_value=0,
        translation_key="spin_speed",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=lambda d: _in_program(d, d.spin_speed, None),
    ),
    MieleSensorDescription(
        key="target_temperature",
        translation_key="target_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: d.target_temperature(0),
    ),
    MieleSensorDescription(
        key="energy_consumption",
        exists_fn=_washer,
        off_value=0,
        off_when_switched_off=True,
        translation_key="energy_consumption",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.energy_consumption,
    ),
    MieleSensorDescription(
        key="water_consumption",
        exists_fn=_washer,
        off_value=0,
        off_when_switched_off=True,
        translation_key="water_consumption",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        value_fn=lambda d: d.water_consumption,
    ),
    MieleSensorDescription(
        key="energy_forecast",
        exists_fn=_washer,
        translation_key="energy_forecast",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: d.energy_forecast,
    ),
    MieleSensorDescription(
        key="water_forecast",
        exists_fn=_washer,
        translation_key="water_forecast",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: d.water_forecast,
    ),
    MieleSensorDescription(
        key="temperature",
        exists_fn=_oven,
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.temperature(0),
    ),
    MieleSensorDescription(
        key="core_temperature",
        exists_fn=_oven,
        translation_key="core_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.core_temperature,
    ),
    MieleSensorDescription(
        key="core_target_temperature",
        exists_fn=_oven,
        translation_key="core_target_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: d.core_target_temperature,
    ),
)

FILLING_SENSORS: tuple[MieleSensorDescription, ...] = tuple(
    MieleSensorDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        exists_fn=lambda d, raw=raw: d.is_washer and d.filling_level(raw) is not None,
        use_off_value=False,
        value_fn=lambda d, raw=raw: d.filling_level(raw),
    )
    for key, raw in (
        ("twin_dos_1_level", "twinDosContainer1FillingLevel"),
        ("twin_dos_2_level", "twinDosContainer2FillingLevel"),
    )
)

TOTAL_SENSORS: tuple[MieleSensorDescription, ...] = (
    MieleSensorDescription(
        key="energy_total",
        exists_fn=_washer,
        translation_key="energy_total",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value_fn=lambda d: d.energy_consumption,
    ),
    MieleSensorDescription(
        key="water_total",
        exists_fn=_washer,
        translation_key="water_total",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.water_consumption,
    ),
)

FINISH_DESCRIPTION = MieleSensorDescription(
    key="finish_time",
    translation_key="finish_time",
    device_class=SensorDeviceClass.TIMESTAMP,
    value_fn=lambda d: None,
)

START_DESCRIPTION = MieleSensorDescription(
    key="start_time",
    translation_key="start_time",
    device_class=SensorDeviceClass.TIMESTAMP,
    value_fn=lambda d: None,
)

CONNECTION_DESCRIPTION = MieleSensorDescription(
    key="update_mode",
    translation_key="update_mode",
    device_class=SensorDeviceClass.ENUM,
    options=["push", "polling"],
    entity_category=EntityCategory.DIAGNOSTIC,
    value_fn=lambda d: None,
)

LAST_UPDATE_DESCRIPTION = MieleSensorDescription(
    key="last_update",
    translation_key="last_update",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
    value_fn=lambda d: None,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MieleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data

    def _factory(dev: MieleDevice) -> Iterable[MieleEntity]:
        for desc in SENSORS:
            if desc.exists_fn(dev):
                yield MieleSensor(coordinator, dev.serial, desc)
        for desc in FILLING_SENSORS:
            if desc.exists_fn(dev):
                yield MieleSensor(coordinator, dev.serial, desc)
        for desc in TOTAL_SENSORS:
            if desc.exists_fn(dev):
                yield MieleTotalSensor(coordinator, dev.serial, desc)
        yield MieleFinishTimeSensor(coordinator, dev.serial, FINISH_DESCRIPTION)
        yield MieleStartTimeSensor(coordinator, dev.serial, START_DESCRIPTION)
        yield MieleUpdateModeSensor(coordinator, dev.serial, CONNECTION_DESCRIPTION)
        yield MieleLastUpdateSensor(coordinator, dev.serial, LAST_UPDATE_DESCRIPTION)

    async_setup_device_entities(coordinator, entry, async_add_entities, _factory)


class MieleSensor(MieleEntity, SensorEntity):
    """Generic Miele sensor."""

    entity_description: MieleSensorDescription

    def __init__(
        self,
        coordinator: MieleCoordinator,
        serial: str,
        description: MieleSensorDescription,
        suffix: str | None = None,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, serial, description, suffix)

    @property
    def native_value(self) -> Any:
        """Return the state."""
        dev = self.device
        desc = self.entity_description
        offline = not dev.is_connected
        switched_off = desc.off_when_switched_off and dev.status_raw == MieleStatus.OFF
        if desc.use_off_value and (offline or switched_off):
            if desc.off_value is OFF_TEXT:
                language = self.coordinator.api.language.split("-")[0]
                return OFF_TEXTS.get(language, OFF_TEXTS["en"])
            return desc.off_value
        return desc.value_fn(dev)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        if self.entity_description.attr_fn is None:
            return None
        return self.entity_description.attr_fn(self.device)


class _StableTimestampSensor(MieleSensor):
    """Timestamp that only moves when the computed time drifts noticeably.

    Remaining time has minute resolution, so a naively computed end time would
    jitter by up to a minute on every update and spam the recorder.
    """

    _tolerance = timedelta(seconds=90)

    def __init__(self, *args: Any) -> None:
        """Initialize."""
        super().__init__(*args)
        self._value: datetime | None = None

    def _compute(self, dev: MieleDevice) -> datetime | None:
        raise NotImplementedError

    @callback
    def _update_value(self) -> None:
        if self._serial not in (self.coordinator.data or {}):
            return
        new = self._compute(self.device)
        if new is None or self._value is None or abs(new - self._value) > self._tolerance:
            self._value = new

    async def async_added_to_hass(self) -> None:
        """Compute initial value."""
        await super().async_added_to_hass()
        self._update_value()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_value()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> datetime | None:
        """Return the timestamp."""
        return self._value


class MieleFinishTimeSensor(_StableTimestampSensor):
    """Estimated end of the running/scheduled program."""

    def _compute(self, dev: MieleDevice) -> datetime | None:
        remaining = dev.remaining_minutes
        if dev.status_raw not in PROGRAM_STATES or not remaining:
            return None
        if dev.status_raw == MieleStatus.PROGRAM_ENDED:
            return None
        delay = 0
        if dev.status_raw in (MieleStatus.PROGRAMMED, MieleStatus.WAITING_TO_START):
            delay = dev.start_delay_minutes or 0
        return (dt_util.utcnow() + timedelta(minutes=delay + remaining)).replace(
            second=0, microsecond=0
        )


class MieleStartTimeSensor(_StableTimestampSensor):
    """Start time of a delayed program."""

    def _compute(self, dev: MieleDevice) -> datetime | None:
        delay = dev.start_delay_minutes
        if dev.status_raw != MieleStatus.WAITING_TO_START or not delay:
            return None
        return (dt_util.utcnow() + timedelta(minutes=delay)).replace(second=0, microsecond=0)


class MieleUpdateModeSensor(MieleSensor):
    """Whether the integration currently receives push updates."""

    @property
    def native_value(self) -> str:
        """Return push/polling."""
        return "push" if self.coordinator.push_connected else "polling"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose connection statistics."""
        coord = self.coordinator
        return {
            "push_enabled": coord.use_push,
            "push_connected_since": coord.push_connected_since,
            "last_push_message": coord.last_push_message,
            "poll_interval": int(coord.update_interval.total_seconds())
            if coord.update_interval
            else None,
            "last_error": coord.last_error,
            **coord.stats,
        }


class MieleLastUpdateSensor(MieleSensor):
    """Time of the last successful data update."""

    @property
    def native_value(self) -> datetime | None:
        """Return timestamp."""
        return self.coordinator.last_successful_update


@dataclass
class _TotalData(ExtraStoredData):
    total: float
    last_program_value: float | None

    def as_dict(self) -> dict[str, Any]:
        return {"total": self.total, "last_program_value": self.last_program_value}


class MieleTotalSensor(MieleEntity, RestoreSensor):
    """Lifetime consumption accumulated across programs (for the energy dashboard)."""

    entity_description: MieleSensorDescription

    def __init__(
        self,
        coordinator: MieleCoordinator,
        serial: str,
        description: MieleSensorDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, serial, description)
        self._total: float = 0.0
        self._last: float | None = None

    async def async_added_to_hass(self) -> None:
        """Restore the running total."""
        await super().async_added_to_hass()
        # Our own extra data replaces RestoreSensor's, so the total is stored
        # there; older versions only stored the baseline -> fall back to the
        # last recorded state.
        stored = extra.as_dict() if (extra := await self.async_get_last_extra_data()) else {}
        total = stored.get("total")
        if total is None and (state := await self.async_get_last_state()) is not None:
            total = state.state
        try:
            self._total = float(total or 0)
        except (TypeError, ValueError):
            self._total = 0.0
        value = stored.get("last_program_value")
        self._last = float(value) if value is not None else None
        self._accumulate()

    @property
    def extra_restore_state_data(self) -> _TotalData:
        """Persist the per-program baseline."""
        return _TotalData(self._total, self._last)

    @callback
    def _accumulate(self) -> None:
        if self._serial not in (self.coordinator.data or {}):
            return
        value = self.entity_description.value_fn(self.device)
        if value is None:
            return
        try:
            value = float(value)
        except (TypeError, ValueError):
            return
        if self._last is None:
            # First observation: we don't know what happened before
            self._last = value
            return
        if value >= self._last:
            self._total += value - self._last
        else:
            # Counter reset -> a new program started
            self._total += value
        self._last = value

    @callback
    def _handle_coordinator_update(self) -> None:
        self._accumulate()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float:
        """Return the total."""
        return round(self._total, 3)
