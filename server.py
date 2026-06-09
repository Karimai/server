import asyncio
import random
from dataclasses import dataclass
from pathlib import Path
from asyncua import Server, ua


# ------------------------------
# Tutorial Data Structures
# ------------------------------
# We keep process data in dataclasses so each step is easy to inspect,
# debug, and unit-test outside the OPC UA runtime.


@dataclass
class WaterTaskState:
    """Current process values for one simulation step."""

    tank_level: float
    input_valve_open: bool
    input_flow_rate: float
    output_flow_rate: float
    low_level_threshold: float
    high_level_threshold: float
    status: str


@dataclass
class WaterTaskConfig:
    """General simulation limits and timing."""

    min_level: float = 0.0
    max_level: float = 100.0
    cycle_seconds: float = 1.0


def clamp(value: float, low: float, high: float) -> float:
    """Keep a number inside [low, high]."""
    return max(low, min(high, value))


def normalize_thresholds(
    low_threshold: float, high_threshold: float
) -> tuple[float, float]:
    """Ensure low threshold is always below high threshold."""
    # if low_threshold >= high_threshold:
    #     return low_threshold, low_threshold + 1.0
    return low_threshold, high_threshold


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


def compute_next_state(
    state: WaterTaskState,
    cfg: WaterTaskConfig,
) -> WaterTaskState:
    """Compute one simulation step for the water task model."""
    low_thr, high_thr = normalize_thresholds(
        state.low_level_threshold,
        state.high_level_threshold,
    )

    valve_open = decide_input_valve(
        level=state.tank_level,
        low_threshold=low_thr,
        high_threshold=high_thr,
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
        low_threshold=low_thr,
        high_threshold=high_thr,
        current_valve_state=valve_open,
    )

    phase = "FILLING" if valve_open else "CONSUMING"
    next_status = f"{phase} | in={inflow:.2f} out={outflow:.2f}"

    return WaterTaskState(
        tank_level=round(next_level, 2),
        input_valve_open=valve_open,
        input_flow_rate=max(0.0, state.input_flow_rate),
        output_flow_rate=outflow,
        low_level_threshold=low_thr,
        high_level_threshold=high_thr,
        status=next_status,
    )


def maybe_create_learning_fault() -> str | None:
    """
    20% probability to inject a tutorial fault.
    Returns one of: NO_INFLOW, NO_OUTFLOW, WRONG_LEVEL, or None.
    """
    if random.random() >= 0.15:
        return None
    return random.choice(["NO_INFLOW", "NO_OUTFLOW", "WRONG_LEVEL"])


async def main():
    # 1) Create and initialize OPC UA server runtime.
    server = Server()
    await server.init()

    # cert = str(Path("server_cert.pem").expanduser())
    # key = str(Path("server_key.pem").expanduser())

    # # Load server certificate and private key for secure communication
    # await server.load_certificate(cert)
    # await server.load_private_key(key)

    # server.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_Sign])

    # 2) Bind endpoint where OPC UA clients connect.
    server.set_endpoint("opc.tcp://localhost:4840/psx/")

    # Define namespace for WaterTask model.
    uri = "http://powerspex.com/psx"
    idx = await server.register_namespace(uri)

    # Create a meaningful process model: WaterTask.
    objects = server.nodes.objects
    model = await objects.add_object(idx, "WaterTask")
    # UaExpert event subscriptions require notifier bits on source/parent nodes.
    await objects.set_event_notifier([ua.EventNotifier.SubscribeToEvents])
    # await model.set_event_notifier([ua.EventNotifier.SubscribeToEvents])

    # 3) Create OPC UA variables representing process state.
    # We initialize with a partially filled tank.
    tank_level = await model.add_variable(
        idx,
        "TankLevel",
        40.0,
        varianttype=ua.VariantType.Double,
    )
    input_valve_open = await model.add_variable(
        idx,
        "InputValveOpen",
        False,
        varianttype=ua.VariantType.Boolean,
    )
    input_flow_rate = await model.add_variable(
        idx,
        "InputFlowRate",
        5.0,
        varianttype=ua.VariantType.Double,
    )
    output_flow_rate = await model.add_variable(
        idx,
        "OutputFlowRate",
        2.0,
        varianttype=ua.VariantType.Double,
    )
    low_level_threshold = await model.add_variable(
        idx,
        "LowLevelThreshold",
        30.0,
        varianttype=ua.VariantType.Double,
    )
    high_level_threshold = await model.add_variable(
        idx,
        "HighLevelThreshold",
        80.0,
        varianttype=ua.VariantType.Double,
    )
    status = await model.add_variable(
        idx,
        "Status",
        "IDLE",
        varianttype=ua.VariantType.String,
    )

    # 4) Allow clients to tune selected parameters while server is running.
    # We keep process outputs read-only to avoid inconsistent states.
    await input_flow_rate.set_writable()
    await output_flow_rate.set_writable()
    await low_level_threshold.set_writable()
    await high_level_threshold.set_writable()

    cfg = WaterTaskConfig()
    # Creating a custom event: Approach 1
    # The custom event object automatically will have members from its parent (BaseEventType)
    etype = await server.create_custom_event_type(
        idx,
        "MyFirstEvent",
        ua.ObjectIds.BaseEventType,
        [("MyNumericProperty", ua.VariantType.Float), ("MyStringProperty", ua.VariantType.String)],
    )
    myevgen = await server.get_event_generator(etype, model)

    print("OPC UA Server started at opc.tcp://localhost:4840/psx/")
    print("WaterTask model initialized")

    # 5) Main simulation loop:
    # - Read tunable values from OPC UA nodes
    # - Compute next process state
    # - Publish updated values back to OPC UA nodes
    async with server:
        while True:
            injected_fault = maybe_create_learning_fault()

            current_state = WaterTaskState(
                tank_level=float(await tank_level.read_value()),
                input_valve_open=bool(await input_valve_open.read_value()),
                input_flow_rate=float(await input_flow_rate.read_value()),
                output_flow_rate=float(await output_flow_rate.read_value()),
                low_level_threshold=float(await low_level_threshold.read_value()),
                high_level_threshold=float(await high_level_threshold.read_value()),
                status=str(await status.read_value()),
            )

            next_state = compute_next_state(current_state, cfg=cfg)

            count = random.randint(1, 100)  # Just a random number to show in the event.
            if injected_fault is not None:
                myevgen.event.Message = ua.LocalizedText(f"{injected_fault} -> {count}")
                myevgen.event.Severity = count
                myevgen.event.MyNumericProperty = count
                myevgen.event.MyStringProperty = f"Property {count}"
                await myevgen.trigger()
                print(
                    "[SERVER] Event triggered "
                    f"Message=MyFirstEvent {count} "
                    f"Severity={count} "
                    f"MyNumericProperty={count} "
                    f"MyStringProperty=Property {count}"
                )

            # Keep OPC UA nodes aligned with validated threshold values.
            await low_level_threshold.write_value(next_state.low_level_threshold)
            await high_level_threshold.write_value(next_state.high_level_threshold)

            await input_valve_open.write_value(next_state.input_valve_open)
            await output_flow_rate.write_value(next_state.output_flow_rate)
            await tank_level.write_value(next_state.tank_level)
            await status.write_value(next_state.status)

            print(
                "[SERVER] "
                f"TankLevel={next_state.tank_level:.2f}% "
                f"ValveOpen={next_state.input_valve_open} "
                f"In={next_state.input_flow_rate if next_state.input_valve_open else 0.0:.2f} "
                f"Out={next_state.output_flow_rate:.2f} "
                f"Status={next_state.status}"
            )
            await asyncio.sleep(cfg.cycle_seconds)


if __name__ == "__main__":
    asyncio.run(main())
