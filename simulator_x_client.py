import argparse
import asyncio
import json
import time
from datetime import datetime
from typing import Optional

import aiomqtt


BROKER_HOST_DEFAULT = "localhost"
BROKER_PORT_DEFAULT = 1883
TOPIC_STATE = "psx/watertank/state"

_CMD_TOPICS: dict[str, str] = {
    "input_flow_rate": "psx/watertank/cmd/input_flow_rate",
    "output_flow_rate": "psx/watertank/cmd/output_flow_rate",
    "low_level_threshold": "psx/watertank/cmd/low_level_threshold",
    "high_level_threshold": "psx/watertank/cmd/high_level_threshold",
}


def _format_state(data: dict) -> str:
    ts = datetime.now().strftime("%H:%M:%S")
    inflow = data.get("input_flow_rate", 0.0) if data.get("input_valve_open") else 0.0
    return (
        f"[{ts}] "
        f"TankLevel={data.get('tank_level', 0.0):.2f}% "
        f"ValveOpen={data.get('input_valve_open', False)} "
        f"In={inflow:.2f} "
        f"Out={data.get('output_flow_rate', 0.0):.2f} "
        f"Status={data.get('status', '?')}"
    )


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Simulator X MQTT subscriber for the WaterTank pub/sub model"
    )
    parser.add_argument(
        "--broker",
        default=BROKER_HOST_DEFAULT,
        help="MQTT broker hostname (default: localhost)",
    )
    parser.add_argument(
        "--broker-port",
        type=int,
        default=BROKER_PORT_DEFAULT,
        help="MQTT broker port (default: 1883)",
    )
    parser.add_argument(
        "--set-input-flow",
        type=float,
        default=None,
        help="Publish a new InputFlowRate value",
    )
    parser.add_argument(
        "--set-output-flow",
        type=float,
        default=None,
        help="Publish a new OutputFlowRate value",
    )
    parser.add_argument(
        "--set-low-threshold",
        type=float,
        default=None,
        help="Publish a new LowLevelThreshold value",
    )
    parser.add_argument(
        "--set-high-threshold",
        type=float,
        default=None,
        help="Publish a new HighLevelThreshold value",
    )
    parser.add_argument(
        "--duration-seconds",
        type=float,
        default=None,
        help="Optional stream duration in seconds; default is infinite",
    )

    args = parser.parse_args()

    commands: dict[str, float] = {}
    if args.set_input_flow is not None:
        commands["input_flow_rate"] = args.set_input_flow
    if args.set_output_flow is not None:
        commands["output_flow_rate"] = args.set_output_flow
    if args.set_low_threshold is not None:
        commands["low_level_threshold"] = args.set_low_threshold
    if args.set_high_threshold is not None:
        commands["high_level_threshold"] = args.set_high_threshold

    async with aiomqtt.Client(args.broker, port=args.broker_port) as client:
        for field, value in commands.items():
            await client.publish(_CMD_TOPICS[field], str(value), qos=1)
            print(f"[CMD] Sent {field} = {value}")

        await client.subscribe(TOPIC_STATE, qos=0)
        print(f"\nSubscribed to {TOPIC_STATE}. Press Ctrl+C to stop.\n")

        first = True
        deadline: Optional[float] = (
            time.monotonic() + args.duration_seconds
            if args.duration_seconds is not None
            else None
        )

        async for message in client.messages:
            try:
                data = json.loads(message.payload)
            except (json.JSONDecodeError, ValueError):
                continue

            if first:
                print("Current WaterTank state:")
                for key, value in data.items():
                    if key != "timestamp":
                        print(f"  - {key} = {value}")
                print()
                first = False

            print(_format_state(data))

            if deadline is not None and time.monotonic() >= deadline:
                break


if __name__ == "__main__":
    asyncio.run(main())

