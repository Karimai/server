import argparse
import asyncio
from datetime import datetime
from typing import Dict, Optional

from asyncua import Client


NAMESPACE_URI = "http://powerspex.com/psx"
MODEL_NAME = "WaterTask"


async def get_namespace_index(client: Client, uri: str) -> int:
    namespace_array = await client.get_namespace_array()
    for idx, ns in enumerate(namespace_array):
        if ns == uri:
            return idx
    raise RuntimeError(f"Namespace URI not found: {uri}")


async def discover_model_nodes(client: Client) -> Dict[str, object]:
    idx = await get_namespace_index(client, NAMESPACE_URI)
    objects = client.nodes.objects
    children = await objects.get_children()

    model_node = None
    for child in children:
        browse_name = await child.read_browse_name()
        if browse_name.NamespaceIndex == idx and browse_name.Name == MODEL_NAME:
            model_node = child
            break

    if model_node is None:
        raise RuntimeError(f"Model '{MODEL_NAME}' not found under Objects folder")

    model_children = await model_node.get_children()
    mapping: Dict[str, object] = {}
    for child in model_children:
        browse_name = await child.read_browse_name()
        mapping[browse_name.Name] = child

    return mapping


class DataChangePrinter:
    """Print data changes received from OPC UA subscriptions."""

    def datachange_notification(self, node, val, data) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        nodeid = node.nodeid.to_string()
        print(f"[{ts}] {nodeid} -> {val}")


async def stream_status_subscription(
    client: Client,
    status_node,
    duration: Optional[float],
    publish_interval_ms: int,
) -> None:
    handler = DataChangePrinter()
    subscription = await client.create_subscription(publish_interval_ms, handler)
    handle = await subscription.subscribe_data_change(status_node)

    print("\nStreaming Status via OPC UA subscription. Press Ctrl+C to stop.")

    try:
        if duration is None:
            while True:
                await asyncio.sleep(3600)
        else:
            await asyncio.sleep(duration)
    finally:
        await subscription.unsubscribe(handle)
        await subscription.delete()


async def stream_status_polling(status_node, duration: Optional[float], poll_seconds: float) -> None:
    print("\nStreaming Status via polling. Press Ctrl+C to stop.")

    elapsed = 0.0
    while duration is None or elapsed < duration:
        ts = datetime.now().strftime("%H:%M:%S")
        value = await status_node.read_value()
        print(f"[{ts}] Status -> {value}")
        await asyncio.sleep(poll_seconds)
        elapsed += poll_seconds


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Simulator X discovery client for the WaterTask OPC UA model"
    )
    parser.add_argument(
        "--endpoint",
        default="opc.tcp://localhost:4840/psx/",
        help="OPC UA server endpoint URL",
    )
    parser.add_argument(
        "--set-input-flow",
        type=float,
        default=None,
        help="Optional: write a new InputFlowRate value after discovery",
    )
    parser.add_argument(
        "--stream-status",
        action="store_true",
        help="Continuously stream Status updates",
    )
    parser.add_argument(
        "--stream-mode",
        choices=["subscribe", "poll"],
        default="subscribe",
        help="How to stream status data",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=1.0,
        help="Polling period in seconds when --stream-mode poll is used",
    )
    parser.add_argument(
        "--publish-interval-ms",
        type=int,
        default=500,
        help="Requested OPC UA subscription publishing interval in milliseconds",
    )
    parser.add_argument(
        "--duration-seconds",
        type=float,
        default=None,
        help="Optional stream duration; default is infinite",
    )

    args = parser.parse_args()

    async with Client(url=args.endpoint) as client:
        node_map = await discover_model_nodes(client)

        print("Discovered WaterTask nodes:")
        for name in sorted(node_map.keys()):
            nodeid = node_map[name].nodeid.to_string()
            print(f"  - {name}: {nodeid}")

        print("\nCurrent values:")
        for name in sorted(node_map.keys()):
            value = await node_map[name].read_value()
            print(f"  - {name} = {value}")

        if args.set_input_flow is not None:
            if "InputFlowRate" not in node_map:
                raise RuntimeError("InputFlowRate not found in discovered model")

            await node_map["InputFlowRate"].write_value(float(args.set_input_flow))
            updated = await node_map["InputFlowRate"].read_value()
            print(f"\nUpdated InputFlowRate = {updated}")

        if args.stream_status:
            if "Status" not in node_map:
                raise RuntimeError("Status not found in discovered model")

            status_node = node_map["Status"]

            if args.stream_mode == "subscribe":
                await stream_status_subscription(
                    client=client,
                    status_node=status_node,
                    duration=args.duration_seconds,
                    publish_interval_ms=args.publish_interval_ms,
                )
            else:
                await stream_status_polling(
                    status_node=status_node,
                    duration=args.duration_seconds,
                    poll_seconds=args.poll_seconds,
                )


if __name__ == "__main__":
    asyncio.run(main())
