import asyncio
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import aiomqtt


# ------------------------------
# Tutorial Data Structures
# ------------------------------
# We keep process data in dataclasses so each step is easy to inspect,
# debug, and unit-test outside the OPC UA runtime.


@dataclass
class WaterTankState:
    """Current process values for one simulation step."""

    tank_level: float
    input_valve_open: bool
    input_flow_rate: float
    output_flow_rate: float
    low_level_threshold: float
    high_level_threshold: float
    status: str


@dataclass
class WaterTankConfig:
    """General simulation limits and timing."""

    min_level: float = 0.0
    max_level: float = 100.0
    cycle_seconds: float = 1.0


def clamp(value: float, low: float, high: float) -> float:
    """Keep a number inside [low, high]."""
    return max(low, min(high, value))


def decide_input_valve(
    level: float,
    low_threshold: float,
    high_threshold: float,
    current_valve_state: bool,
) -> bool:
    """
    Hysteresis control:
    - Open valve when level <= low threshold.
    - Close valve when level >= high threshold.
    - Otherwise keep previous valve state.
    """
    if level <= low_threshold:
        return True
    if level >= high_threshold:
        return False
    return current_valve_state


async def compute_next_state(
    state: WaterTankState,
    cfg: WaterTankConfig,
) -> WaterTankState:
    """Compute one simulation step for the water task model."""

    valve_open = decide_input_valve(
        level=state.tank_level,
        low_threshold=state.low_level_threshold,
        high_threshold=state.high_level_threshold,
        current_valve_state=state.input_valve_open,
    )

    # Constant outflow: water consumption is fixed each cycle.
    outflow = max(0.0, state.output_flow_rate)

    # Inflow only exists when the valve is open.
    inflow = max(0.0, state.input_flow_rate) if valve_open else 0.0

    # Tank level change for this step.
    net_flow = inflow - outflow
    next_level = clamp(state.tank_level + net_flow, cfg.min_level, cfg.max_level)

    # Re-check valve after update so status matches final level.
    valve_open = decide_input_valve(
        level=next_level,
        low_threshold=state.low_level_threshold,
        high_threshold=state.high_level_threshold,
        current_valve_state=valve_open,
    )

    await asyncio.sleep(10)  # Yield control to allow command processing between steps
    
    phase = "FILLING" if valve_open else "CONSUMING"
    next_status = f"{phase} | in={inflow:.2f} out={outflow:.2f}"

    return WaterTankState(
        tank_level=round(next_level, 2),
        input_valve_open=valve_open,
        input_flow_rate=max(0.0, state.input_flow_rate),
        output_flow_rate=outflow,
        low_level_threshold=state.low_level_threshold,
        high_level_threshold=state.high_level_threshold,
        status=next_status,
    )


BROKER_HOST = "localhost"
BROKER_PORT = 1883
TOPIC_STATE = "psx/watertank/state"
TOPIC_CMD_WILDCARD = "psx/watertank/cmd/#"

_CMD_PARAMS = {
    "input_flow_rate",
    "output_flow_rate",
    "low_level_threshold",
    "high_level_threshold",
}


async def main() -> None:
    cfg = WaterTankConfig()
    state = WaterTankState(
        tank_level=40.0,
        input_valve_open=False,
        input_flow_rate=5.0,
        output_flow_rate=2.0,
        low_level_threshold=30.0,
        high_level_threshold=80.0,
        status="IDLE",
    )

    async with aiomqtt.Client(BROKER_HOST, port=BROKER_PORT) as client:
        await client.subscribe(TOPIC_CMD_WILDCARD, qos=1)
        print(f"MQTT server connected  broker={BROKER_HOST}:{BROKER_PORT}")
        print(f"Publishing state  -> {TOPIC_STATE}")
        print(f"Listening commands <- {TOPIC_CMD_WILDCARD}")

        async def simulation_loop() -> None:
            nonlocal state
            while True:
                state = await compute_next_state(state, cfg)
                msg = json.dumps(
                    {**asdict(state), "timestamp": datetime.now(timezone.utc).isoformat()}
                )
                await client.publish(TOPIC_STATE, msg, qos=0, retain=True)
                print(
                    "[SERVER] "
                    f"TankLevel={state.tank_level:.2f}% "
                    f"ValveOpen={state.input_valve_open} "
                    f"In={state.input_flow_rate if state.input_valve_open else 0.0:.2f} "
                    f"Out={state.output_flow_rate:.2f} "
                    f"Status={state.status}"
                )
                await asyncio.sleep(cfg.cycle_seconds)

        async def command_listener() -> None:
            nonlocal state
            async for message in client.messages:  # an asyncronous iterator of incoming messages
                field = str(message.topic).split("/")[-1]
                if field not in _CMD_PARAMS:
                    continue
                try:
                    value = float(message.payload)
                    state = WaterTankState(**{**asdict(state), field: value})
                    print(f"[CMD] {field} = {value}")
                except (ValueError, TypeError):
                    print(f"[CMD] Invalid payload for {field}: {message.payload!r}")

        # In Python 3.11+, TaskGroup is the recommended way to run tasks
        # concurrently. It ensures that if one task fails, all other tasks
        # in the group are automatically cancelled.
        async with asyncio.TaskGroup() as tg:
            tg.create_task(simulation_loop())
            tg.create_task(command_listener())


if __name__ == "__main__":
    asyncio.run(main())
