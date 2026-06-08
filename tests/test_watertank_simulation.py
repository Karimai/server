import os
import sys
from pathlib import Path

import matplotlib

# Default to non-interactive backend for CI/headless runs.
# If SHOW_PLOT=1, we keep the default backend and attempt to open a window.
if os.getenv("SHOW_PLOT", "0") != "1":
    matplotlib.use("Agg")

import matplotlib.pyplot as plt

# Make project root importable when running `pytest` from this workspace.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server import WaterTankConfig, WaterTankState, compute_next_state


def _resolve_output_file() -> Path:
    """Return a stable output file path for plot artifacts."""
    plot_dir = Path(os.getenv("PLOT_DIR", "artifacts/plots"))
    plot_dir.mkdir(parents=True, exist_ok=True)
    return plot_dir / "watertank_simulation_plot.png"


def test_watertank_simulation_with_plot(tmp_path: Path):
    """
    Tutorial-style integration test:
    - Simulate many cycles with constant outflow.
    - Assert model safety constraints.
    - Save a plot so behavior can be visually inspected.
    """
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

    steps = 140
    x = []
    levels = []
    inflows = []
    outflows = []
    valves = []

    for i in range(steps):
        state = compute_next_state(state=state, cfg=cfg)
        x.append(i)
        levels.append(state.tank_level)
        inflows.append(state.input_flow_rate if state.input_valve_open else 0.0)
        outflows.append(state.output_flow_rate)
        valves.append(1 if state.input_valve_open else 0)

    # Safety checks: tank level must always stay within physical limits.
    assert min(levels) >= cfg.min_level
    assert max(levels) <= cfg.max_level

    # We expect both valve states to appear at least once in a long run.
    assert any(v == 1 for v in valves)
    assert any(v == 0 for v in valves)

    # Build a learning-focused plot.
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    ax1.plot(x, levels, label="Tank Level (%)", linewidth=2)
    ax1.axhline(state.low_level_threshold, linestyle="--", label="Low Threshold")
    ax1.axhline(state.high_level_threshold, linestyle="--", label="High Threshold")
    ax1.set_ylabel("Tank Level (%)")
    ax1.set_title("WaterTank Simulation: Tank Level and Valve Control")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    ax2.plot(x, inflows, label="Input Flow", linewidth=2)
    ax2.plot(x, outflows, label="Output Flow (Constant)", linewidth=2)
    ax2.step(x, valves, where="post", label="Valve Open (1/0)", linewidth=1.8)
    ax2.set_xlabel("Step")
    ax2.set_ylabel("Flow / Valve")
    ax2.grid(True, alpha=0.3)
    ax2.legend()

    fig.tight_layout()

    # Save in a persistent location by default so users can inspect after pytest.
    # You can override this location with: PLOT_DIR=/some/path
    output_file = _resolve_output_file()
    fig.savefig(output_file, dpi=130)

    # Optional interactive display for local desktop use.
    # Run with SHOW_PLOT=1 if you want a popup window.
    if os.getenv("SHOW_PLOT", "0") == "1":
        plt.show()

    plt.close(fig)

    # Print path so it appears in `pytest -s` output.
    print(f"Saved plot: {output_file.resolve()}")

    assert output_file.exists()
    assert output_file.stat().st_size > 0
