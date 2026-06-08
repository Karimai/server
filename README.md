# OPC UA WaterTank Warmup

This project runs a simple OPC UA simulation of a water tank process.

## Quick Start

```bash
uv sync
uv run python server.py
```

Server endpoint:

`opc.tcp://0.0.0.0:4840/psx/`

## Learn the Model

See `TUTORIAL.md` for:
- control logic explanation
- architecture notes
- Mermaid diagram
- experiments you can try from an OPC UA client

## Simulator X Discovery (Implementation)

Run the server in one terminal:

```bash
uv run python server.py
```

In another terminal, run the discovery client:

```bash
uv run python simulator_x_client.py
```

It will:
- connect to `opc.tcp://localhost:4840/psx/`
- browse `Objects -> WaterTank`
- print discovered node names + NodeIds
- read and print current values

Optional: write a new `InputFlowRate` value:

```bash
uv run python simulator_x_client.py --set-input-flow 6.5
```

Stream `Status` continuously (subscription mode):

```bash
uv run python simulator_x_client.py --stream-status
```

Stream `Status` for a fixed duration:

```bash
uv run python simulator_x_client.py --stream-status --duration-seconds 20
```

Use polling mode instead of subscriptions:

```bash
uv run python simulator_x_client.py --stream-status --stream-mode poll --poll-seconds 1.0
```

## Run Tests and Generate Plot

```bash
uv sync --group dev
uv run pytest -q
```

The simulation test saves a plot here by default:

`artifacts/plots/watertank_simulation_plot.png`

To print the saved path in terminal output:

```bash
uv run pytest -q -s tests/test_watertank_simulation.py
```

To save in a custom directory:

```bash
PLOT_DIR=artifacts/my-plots uv run pytest -q -s tests/test_watertank_simulation.py
```

To try opening an interactive plot window (desktop environments):

```bash
SHOW_PLOT=1 uv run pytest -q -s tests/test_watertank_simulation.py
```

---

## `pub_sub` branch — MQTT Pub/Sub

This branch replaces the direct OPC UA client-server coupling with an MQTT pub/sub
architecture. `server.py` publishes simulation state, `simulator_x_client.py` subscribes to
it, and [Eclipse Mosquitto](https://mosquitto.org/) acts as the decoupling broker.
The core simulation logic (`compute_next_state`, dataclasses) is unchanged.

### What you need

| Extra | Purpose |
|---|---|
| Docker + Docker Compose | Runs the Mosquitto broker |
| `aiomqtt` Python library | Replaces `asyncua` in this branch (installed via `uv sync`) |

### Start the broker

```bash
docker compose up -d
```

### MQTT Topics

| Topic | Direction | Payload |
|---|---|---|
| `psx/watertank/state` | server → subscriber | JSON state snapshot (retained, QoS 0) |
| `psx/watertank/cmd/input_flow_rate` | client → server | float string (QoS 1) |
| `psx/watertank/cmd/output_flow_rate` | client → server | float string (QoS 1) |
| `psx/watertank/cmd/low_level_threshold` | client → server | float string (QoS 1) |
| `psx/watertank/cmd/high_level_threshold` | client → server | float string (QoS 1) |

### Run the server (publisher)

```bash
uv run python server.py
```

### Run the client (subscriber)

```bash
uv run python simulator_x_client.py
```

Tune parameters at runtime:

```bash
uv run python simulator_x_client.py --set-input-flow 8.0
uv run python simulator_x_client.py --set-low-threshold 20.0 --set-high-threshold 90.0
```

Stream for a fixed duration:

```bash
uv run python simulator_x_client.py --duration-seconds 30
```

Connect to a remote broker:

```bash
uv run python simulator_x_client.py --broker 192.168.1.10
```

### Inspect raw messages

```bash
mosquitto_sub -h localhost -t 'psx/watertank/#' -v
```

