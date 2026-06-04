# OPC UA WaterTask Warmup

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
- browse `Objects -> WaterTask`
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

`artifacts/plots/watertask_simulation_plot.png`

To print the saved path in terminal output:

```bash
uv run pytest -q -s tests/test_watertask_simulation.py
```

To save in a custom directory:

```bash
PLOT_DIR=artifacts/my-plots uv run pytest -q -s tests/test_watertask_simulation.py
```

To try opening an interactive plot window (desktop environments):

```bash
SHOW_PLOT=1 uv run pytest -q -s tests/test_watertask_simulation.py
```
