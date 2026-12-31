"""Offline unit tests for the YUNZII AL68 Home Assistant custom integration."""

from __future__ import annotations

import asyncio
import json
import sys
import types
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CC_DIR = REPO_ROOT / "custom_components" / "yunzii_al68"


def _install_ha_stubs() -> None:
    """Install lightweight Home Assistant & voluptuous stubs for offline testing."""
    if "voluptuous" not in sys.modules:
        vol = types.ModuleType("voluptuous")

        class _Marker:
            def __init__(self, key: Any, default: Any = None) -> None:
                self.key = key
                self.default = default

        class Schema:
            def __init__(self, schema: Any, extra: Any = None) -> None:
                self.schema = schema

            def extend(self, extra: dict[Any, Any]) -> Schema:
                merged = dict(self.schema) if isinstance(self.schema, dict) else {}
                merged.update(extra)
                return Schema(merged)

            def __call__(self, value: Any) -> Any:
                return value

        vol.Schema = Schema
        vol.Required = _Marker
        vol.Optional = _Marker
        vol.In = lambda choices: choices
        vol.All = lambda *args: args
        vol.Coerce = lambda fn: fn
        vol.Range = lambda **kw: kw
        vol.Length = lambda **kw: kw
        sys.modules["voluptuous"] = vol

    if "homeassistant" in sys.modules:
        return

    def _pkg(name: str) -> types.ModuleType:
        m = types.ModuleType(name)
        m.__path__ = []  # type: ignore[attr-defined]
        sys.modules[name] = m
        return m

    ha = _pkg("homeassistant")
    _pkg("homeassistant.components")
    _pkg("homeassistant.components.homeassistant")
    _pkg("homeassistant.components.homeassistant.triggers")
    _pkg("homeassistant.helpers")

    # const
    const = types.ModuleType("homeassistant.const")

    class Platform(StrEnum):
        LIGHT = "light"
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"
        EVENT = "event"

    class EntityCategory(StrEnum):
        DIAGNOSTIC = "diagnostic"
        CONFIG = "config"

    const.Platform = Platform
    const.EntityCategory = EntityCategory
    const.PERCENTAGE = "%"
    const.CONF_DEVICE_ID = "device_id"
    const.CONF_DOMAIN = "domain"
    const.CONF_PLATFORM = "platform"
    const.CONF_TYPE = "type"
    sys.modules["homeassistant.const"] = const

    # core
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = Any
    core.ServiceCall = Any
    core.CALLBACK_TYPE = Any
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    # config_entries
    ce = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, entry_id: str, data: dict[str, Any]) -> None:
            self.entry_id = entry_id
            self.data = data
            self.runtime_data: Any = None

    class ConfigFlow:
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            super().__init_subclass__(**kwargs)
            cls.domain = domain

        def __init__(self) -> None:
            self._entries: list[Any] = []
            self._unique_id: str | None = None

        def _async_current_entries(self) -> list[Any]:
            return self._entries

        async def async_set_unique_id(self, uid: str) -> None:
            self._unique_id = uid

        def _abort_if_unique_id_configured(self) -> None:
            pass

        def async_abort(self, *, reason: str) -> dict[str, Any]:
            return {"type": "abort", "reason": reason}

        def async_show_form(self, *, step_id: str, data_schema: Any = None) -> dict[str, Any]:
            return {"type": "form", "step_id": step_id, "data_schema": data_schema}

        def async_create_entry(self, *, title: str, data: dict[str, Any]) -> dict[str, Any]:
            return {"type": "create_entry", "title": title, "data": data}

    ce.ConfigEntry = ConfigEntry
    ce.ConfigFlow = ConfigFlow
    ce.ConfigFlowResult = dict
    sys.modules["homeassistant.config_entries"] = ce

    # helpers
    dr = types.ModuleType("homeassistant.helpers.device_registry")

    @dataclass
    class DeviceInfo:
        identifiers: set[tuple[str, str]]
        name: str
        manufacturer: str
        model: str

    dr.DeviceInfo = DeviceInfo
    dr.async_get = lambda hass: hass.device_registry
    sys.modules["homeassistant.helpers.device_registry"] = dr

    uc = types.ModuleType("homeassistant.helpers.update_coordinator")

    class DataUpdateCoordinator:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, hass: Any, logger: Any, *, name: str, update_interval: Any = None) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: Any = None
            self.updates = 0

        def async_set_updated_data(self, data: Any) -> None:
            self.data = data
            self.updates += 1

    class CoordinatorEntity:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, coordinator: Any) -> None:
            self.coordinator = coordinator
            self.hass = coordinator.hass

        async def async_added_to_hass(self) -> None:
            pass

        async def async_will_remove_from_hass(self) -> None:
            pass

    uc.DataUpdateCoordinator = DataUpdateCoordinator
    uc.CoordinatorEntity = CoordinatorEntity
    sys.modules["homeassistant.helpers.update_coordinator"] = uc

    ep = types.ModuleType("homeassistant.helpers.entity_platform")
    ep.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep

    trig = types.ModuleType("homeassistant.helpers.trigger")
    trig.TriggerActionType = Any
    trig.TriggerInfo = Any
    sys.modules["homeassistant.helpers.trigger"] = trig

    typ = types.ModuleType("homeassistant.helpers.typing")
    typ.ConfigType = dict
    sys.modules["homeassistant.helpers.typing"] = typ

    # websocket_api
    ws_mod = types.ModuleType("homeassistant.components.websocket_api")
    ws_mod.ActiveConnection = Any
    ws_mod.websocket_command = lambda schema: (lambda fn: fn)
    ws_mod.async_response = lambda fn: fn
    ws_mod.async_register_command = lambda hass, fn: hass.ws_commands.append(fn)
    sys.modules["homeassistant.components.websocket_api"] = ws_mod
    sys.modules["homeassistant.components"].websocket_api = ws_mod  # type: ignore[attr-defined]

    # light
    light_mod = types.ModuleType("homeassistant.components.light")

    class ColorMode(StrEnum):
        HS = "hs"

    class LightEntityFeature:
        EFFECT = 4

    class LightEntity:
        pass

    light_mod.ATTR_BRIGHTNESS = "brightness"
    light_mod.ATTR_EFFECT = "effect"
    light_mod.ATTR_HS_COLOR = "hs_color"
    light_mod.ColorMode = ColorMode
    light_mod.LightEntity = LightEntity
    light_mod.LightEntityFeature = LightEntityFeature
    sys.modules["homeassistant.components.light"] = light_mod

    # sensor
    sensor_mod = types.ModuleType("homeassistant.components.sensor")

    class SensorDeviceClass(StrEnum):
        BATTERY = "battery"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        translation_key: str | None = None
        device_class: Any = None
        native_unit_of_measurement: str | None = None
        state_class: Any = None
        icon: str | None = None
        entity_category: Any = None

    class SensorEntity:
        pass

    sensor_mod.SensorDeviceClass = SensorDeviceClass
    sensor_mod.SensorStateClass = SensorStateClass
    sensor_mod.SensorEntityDescription = SensorEntityDescription
    sensor_mod.SensorEntity = SensorEntity
    sys.modules["homeassistant.components.sensor"] = sensor_mod

    # binary_sensor
    bs_mod = types.ModuleType("homeassistant.components.binary_sensor")

    class BinarySensorDeviceClass(StrEnum):
        CONNECTIVITY = "connectivity"

    @dataclass(frozen=True, kw_only=True)
    class BinarySensorEntityDescription:
        key: str
        translation_key: str | None = None
        device_class: Any = None
        icon: str | None = None
        entity_category: Any = None

    class BinarySensorEntity:
        pass

    bs_mod.BinarySensorDeviceClass = BinarySensorDeviceClass
    bs_mod.BinarySensorEntityDescription = BinarySensorEntityDescription
    bs_mod.BinarySensorEntity = BinarySensorEntity
    sys.modules["homeassistant.components.binary_sensor"] = bs_mod

    # event entity
    event_ent_mod = types.ModuleType("homeassistant.components.event")

    class EventDeviceClass(StrEnum):
        BUTTON = "button"

    class EventEntity:
        def __init__(self) -> None:
            self.triggered: list[tuple[str, dict[str, Any]]] = []

        def _trigger_event(self, event_type: str, event_attributes: dict[str, Any] | None = None) -> None:
            if not hasattr(self, "triggered"):
                self.triggered = []
            self.triggered.append((event_type, event_attributes or {}))

        def async_write_ha_state(self) -> None:
            pass

    event_ent_mod.EventDeviceClass = EventDeviceClass
    event_ent_mod.EventEntity = EventEntity
    sys.modules["homeassistant.components.event"] = event_ent_mod

    # device_automation + event trigger
    da_mod = types.ModuleType("homeassistant.components.device_automation")
    da_mod.DEVICE_TRIGGER_BASE_SCHEMA = sys.modules["voluptuous"].Schema({})
    sys.modules["homeassistant.components.device_automation"] = da_mod

    ev_mod = types.ModuleType("homeassistant.components.homeassistant.triggers.event")
    ev_mod.CONF_PLATFORM = "platform"
    ev_mod.CONF_EVENT_TYPE = "event_type"
    ev_mod.CONF_EVENT_DATA = "event_data"
    ev_mod.TRIGGER_SCHEMA = lambda cfg: cfg

    async def _attach(hass: Any, cfg: dict[str, Any], action: Any, info: Any, platform_type: str = "device") -> Any:
        hass.attached_triggers.append((cfg, platform_type))
        return lambda: None

    ev_mod.async_attach_trigger = _attach
    sys.modules["homeassistant.components.homeassistant.triggers.event"] = ev_mod
    sys.modules["homeassistant.components.homeassistant.triggers"].event = ev_mod  # type: ignore[attr-defined]


_install_ha_stubs()
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class _FakeHass:
    def __init__(self, entry: Any) -> None:
        self.data: dict[str, Any] = {}
        self.ws_commands: list[Any] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.attached_triggers: list[Any] = []
        self._services: dict[tuple[str, str], Any] = {}
        self._entries = [entry]
        self.forwarded_platforms: list[Any] = []

        class _Bus:
            def async_fire(_s, ev_type: str, ev_data: dict[str, Any]) -> None:
                self.events.append((ev_type, ev_data))

        class _Services:
            def has_service(_s, domain: str, name: str) -> bool:
                return (domain, name) in self._services

            def async_register(_s, domain: str, name: str, fn: Any, schema: Any = None) -> None:
                self._services[(domain, name)] = fn

            def async_remove(_s, domain: str, name: str) -> None:
                self._services.pop((domain, name), None)

        class _CE:
            def async_entries(_s, domain: str) -> list[Any]:
                return list(self._entries)

            async def async_forward_entry_setups(_s, e: Any, platforms: list[Any]) -> None:
                self.forwarded_platforms.extend(platforms)

            async def async_unload_platforms(_s, e: Any, platforms: list[Any]) -> bool:
                return True

        class _Dev:
            id = "dev-al68-1"

        class _DR:
            def async_get_device(_s, identifiers: set[tuple[str, str]]) -> Any:
                return _Dev()

        self.bus = _Bus()
        self.services = _Services()
        self.config_entries = _CE()
        self.device_registry = _DR()


class _FakeConn:
    def __init__(self) -> None:
        self.results: list[tuple[int, Any]] = []
        self.errors: list[tuple[int, str, str]] = []

    def send_result(self, msg_id: int, data: Any) -> None:
        self.results.append((msg_id, data))

    def send_error(self, msg_id: int, code: str, message: str) -> None:
        self.errors.append((msg_id, code, message))


def test_manifest_hacs_services_and_translations_parity() -> None:
    hacs = json.loads((REPO_ROOT / "hacs.json").read_text())
    manifest = json.loads((CC_DIR / "manifest.json").read_text())
    strings = json.loads((CC_DIR / "strings.json").read_text())
    en = json.loads((CC_DIR / "translations" / "en.json").read_text())
    services = yaml.safe_load((CC_DIR / "services.yaml").read_text())

    assert hacs["name"] == "YUNZII AL68 Keyboard"
    assert manifest["domain"] == "yunzii_al68"
    assert manifest["config_flow"] is True
    assert manifest["requirements"] == []
    assert "websocket_api" in manifest["dependencies"]
    assert strings == en
    assert "notify" in services
    assert "set_leds" in services
    assert "clear_leds" in services
    assert "show_time" in services

    from custom_components.yunzii_al68.const import TRIGGER_KEYS

    for key in TRIGGER_KEYS:
        assert f"{key.lower()}_pressed" in strings["device_automation"]["trigger_type"]
    assert "any_key_pressed" in strings["device_automation"]["trigger_type"]


def test_config_flow_and_full_lifecycle() -> None:
    from homeassistant.config_entries import ConfigEntry

    from custom_components.yunzii_al68 import (
        async_setup_entry,
        async_unload_entry,
        ws_handle_bridge_status,
        ws_handle_keypress,
        ws_handle_telemetry,
    )
    from custom_components.yunzii_al68.binary_sensor import async_setup_entry as setup_bs
    from custom_components.yunzii_al68.config_flow import YunziiAL68ConfigFlow
    from custom_components.yunzii_al68.device_trigger import async_attach_trigger, async_get_triggers
    from custom_components.yunzii_al68.event import async_setup_entry as setup_event
    from custom_components.yunzii_al68.light import async_setup_entry as setup_light
    from custom_components.yunzii_al68.sensor import async_setup_entry as setup_sensor

    async def run_all() -> None:
        # 1. Config flow
        flow = YunziiAL68ConfigFlow()
        form = await flow.async_step_user()
        assert form["type"] == "form"
        created = await flow.async_step_user({"name": "Desk AL68"})
        assert created["type"] == "create_entry" and created["title"] == "Desk AL68"

        # 2. Setup entry & platforms
        entry = ConfigEntry("entry-1", {"name": "Desk AL68"})
        hass = _FakeHass(entry)
        assert await async_setup_entry(hass, entry) is True
        assert len(hass.ws_commands) == 3
        assert hass.services.has_service("yunzii_al68", "notify")
        assert hass.services.has_service("yunzii_al68", "set_leds")
        assert hass.services.has_service("yunzii_al68", "clear_leds")
        assert hass.services.has_service("yunzii_al68", "show_time")

        lights: list[Any] = []
        sensors: list[Any] = []
        bsensors: list[Any] = []
        events: list[Any] = []
        await setup_light(hass, entry, lights.extend)
        await setup_sensor(hass, entry, sensors.extend)
        await setup_bs(hass, entry, bsensors.extend)
        await setup_event(hass, entry, events.extend)
        await events[0].async_added_to_hass()
        assert len(lights) == 1
        assert len(sensors) == 4
        assert len(bsensors) == 4
        assert len(events) == 1

        # Globally unique IDs
        all_ids = [e._attr_unique_id for e in lights + sensors + bsensors + events]
        assert len(all_ids) == len(set(all_ids))

        # 3. WS telemetry updates entities
        conn = _FakeConn()
        await ws_handle_telemetry(
            hass,
            conn,
            {
                "id": 1,
                "data": {
                    "usb_connected": True,
                    "battery_pct": 88,
                    "usb_plugged": True,
                    "mode": "USB",
                    "layer": "Base (Win/Linux)",
                    "caps_lock": True,
                    "rgb_on": True,
                    "rgb_brightness": 190,
                    "rgb_hs_color": [120.0, 100.0],
                    "rgb_effect": "Breathing",
                },
            },
        )
        assert conn.results[-1] == (1, {"ok": True})
        assert lights[0].available is True
        assert lights[0].is_on is True
        assert lights[0].brightness == 190
        assert lights[0].effect == "Breathing"
        assert sensors[0].native_value == 88

        # 4. Light turn_on/turn_off fires HA bus events for desktop bridge
        await lights[0].async_turn_on(brightness=220, hs_color=(240.0, 80.0), effect="Solid Color")
        assert hass.events[-1] == (
            "yunzii_al68_set_backlight",
            {"state": "on", "brightness": 220, "hs_color": [240.0, 80.0], "effect": "Solid Color"},
        )
        await lights[0].async_turn_off()
        assert hass.events[-1] == ("yunzii_al68_set_backlight", {"state": "off"})

        # 5. WS keypress updates Last Key sensor, EventEntity, & fires Device Trigger event
        await ws_handle_keypress(hass, conn, {"id": 2, "key": "f14", "action": "press"})
        assert sensors[3].native_value == "F14"
        assert events[0].triggered == [("f14", {"key": "F14"})]
        assert hass.events[-1] == (
            "yunzii_al68_key",
            {"key": "F14", "action": "press", "device_id": "dev-al68-1"},
        )

        # 6. Device Triggers expose F13..F24 + any_key_pressed
        triggers = await async_get_triggers(hass, "dev-al68-1")
        assert len(triggers) == 13
        await async_attach_trigger(
            hass,
            {"platform": "device", "device_id": "dev-al68-1", "domain": "yunzii_al68", "type": "f14_pressed"},
            None,
            None,
        )
        assert hass.attached_triggers[-1][0]["event_type"] == "yunzii_al68_key"
        assert hass.attached_triggers[-1][0]["event_data"] == {"device_id": "dev-al68-1", "key": "F14"}

        # 7. Notify service fires yunzii_al68_notify event
        notify_fn = hass._services[("yunzii_al68", "notify")]

        class _Call:
            data = {"mode": "bar_blink", "color": [255, 0, 0], "duration": 4.0, "blink_ms": 200}

        await notify_fn(_Call())
        assert hass.events[-1] == (
            "yunzii_al68_notify",
            {"mode": "bar_blink", "color": [255, 0, 0], "duration": 4.0, "blink_ms": 200},
        )

        # 7b. set_leds & clear_leds services fire HA bus events
        set_leds_fn = hass._services[("yunzii_al68", "set_leds")]
        clear_leds_fn = hass._services[("yunzii_al68", "clear_leds")]

        class _SetLedsCall:
            data = {
                "leds": "esc, bar",
                "animation": "breathe",
                "color": [0, 128, 255],
                "speed_ms": 1000,
                "duration": 10.0,
                "clear_others": True,
            }

        await set_leds_fn(_SetLedsCall())
        assert hass.events[-1] == (
            "yunzii_al68_set_leds",
            {
                "leds": ["esc", "bar"],
                "animation": "breathe",
                "color": [0, 128, 255],
                "speed_ms": 1000,
                "duration": 10.0,
                "clear_others": True,
            },
        )

        class _ClearLedsCall:
            data = {"leds": "esc"}

        await clear_leds_fn(_ClearLedsCall())
        assert hass.events[-1] == ("yunzii_al68_clear_leds", {"leds": ["esc"]})

        # 7c. show_time service fires yunzii_al68_show_time event
        show_time_fn = hass._services[("yunzii_al68", "show_time")]

        class _ShowTimeCall:
            data = {"duration": 8.0, "style": "scroll", "time": "20:18"}

        await show_time_fn(_ShowTimeCall())
        assert hass.events[-1][0] == "yunzii_al68_show_time"
        assert hass.events[-1][1]["duration"] == 8.0
        assert hass.events[-1][1]["style"] == "scroll"
        assert hass.events[-1][1]["time"] == "20:18"

        # 8. Bridge disconnect marks USB & light unavailable
        await ws_handle_bridge_status(hass, conn, {"id": 3, "connected": False})
        assert lights[0].available is False
        assert bsensors[0].is_on is False

        # 9. Unload
        hass._entries.clear()
        assert await async_unload_entry(hass, entry) is True
        assert not hass.services.has_service("yunzii_al68", "notify")
        assert not hass.services.has_service("yunzii_al68", "set_leds")
        assert not hass.services.has_service("yunzii_al68", "clear_leds")
        assert not hass.services.has_service("yunzii_al68", "show_time")

    asyncio.run(run_all())
