import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import number, sensor, text_sensor, uart
from esphome.const import CONF_ID

DEPENDENCIES = ["uart"]
AUTO_LOAD = ["sensor", "number", "text_sensor"]

tds_uart_ns = cg.esphome_ns.namespace("tds_uart")
TDSUARTComponent = tds_uart_ns.class_(
    "TDSUARTComponent", cg.Component, uart.UARTDevice
)

CONF_UART_ID = "uart_id"
CONF_TDS_SENSOR_1 = "tds_sensor_1"
CONF_TDS_SENSOR_2 = "tds_sensor_2"
CONF_TEMP_SENSOR_1 = "temp_sensor_1"
CONF_TEMP_SENSOR_2 = "temp_sensor_2"
CONF_STATUS_TEXT = "status_text_sensor"
CONF_CAL_TDS_1 = "cal_tds_1"
CONF_CAL_TDS_2 = "cal_tds_2"
CONF_CAL_TEMP_1 = "cal_temp_1"
CONF_CAL_TEMP_2 = "cal_temp_2"
CONF_CAL_STATE_TEXT = "cal_state_text_sensor"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(TDSUARTComponent),
        cv.Required(CONF_UART_ID): cv.use_id(uart.UARTComponent),
        cv.Optional(CONF_TDS_SENSOR_1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_TDS_SENSOR_2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_TEMP_SENSOR_1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_TEMP_SENSOR_2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_STATUS_TEXT): cv.use_id(text_sensor.TextSensor),
        cv.Optional(CONF_CAL_TDS_1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CAL_TDS_2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CAL_TEMP_1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CAL_TEMP_2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CAL_STATE_TEXT): cv.use_id(text_sensor.TextSensor),
    }
).extend(cv.COMPONENT_SCHEMA)

_ENTITY_SETTERS = (
    (CONF_TDS_SENSOR_1, "set_tds_sensor_1"),
    (CONF_TDS_SENSOR_2, "set_tds_sensor_2"),
    (CONF_TEMP_SENSOR_1, "set_temp_sensor_1"),
    (CONF_TEMP_SENSOR_2, "set_temp_sensor_2"),
    (CONF_STATUS_TEXT, "set_status_text_sensor"),
    (CONF_CAL_TDS_1, "set_cal_tds_1"),
    (CONF_CAL_TDS_2, "set_cal_tds_2"),
    (CONF_CAL_TEMP_1, "set_cal_temp_1"),
    (CONF_CAL_TEMP_2, "set_cal_temp_2"),
    (CONF_CAL_STATE_TEXT, "set_cal_state_text_sensor"),
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    uart_bus = await cg.get_variable(config[CONF_UART_ID])
    cg.add(var.set_uart_parent(uart_bus))
    for conf_key, setter in _ENTITY_SETTERS:
        if conf_key in config:
            entity = await cg.get_variable(config[conf_key])
            cg.add(getattr(var, setter)(entity))
