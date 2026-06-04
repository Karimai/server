# WaterTask OPC UA Tutorial

This tutorial explains how the WaterTask model works in `server.py`.

## 1) What We Are Modeling

We model a water tank with:
- An input valve (open/close)
- A configurable input flow rate
- A constant output flow rate
- A level sensor that decides when to open/close the input valve

Main idea:
- If tank level is low, open input valve.
- If tank level is high, close input valve.
- Between those two points, keep the previous valve state.

This "keep previous state" behavior is called **hysteresis**. It prevents rapid valve chattering.

## 2) OPC UA Variables Exposed

The model creates these variables under object `WaterTask`:
- `TankLevel` (Double): current tank level percentage [0..100]
- `InputValveOpen` (Boolean): input valve status
- `InputFlowRate` (Double): configured input water speed
- `OutputFlowRate` (Double): constant output water speed
- `LowLevelThreshold` (Double): open valve at/below this level
- `HighLevelThreshold` (Double): close valve at/above this level
- `Status` (String): human-readable status

Writable variables for client tuning:
- `InputFlowRate`
- `OutputFlowRate`
- `LowLevelThreshold`
- `HighLevelThreshold`

## 3) Control Logic Diagram

```mermaid
flowchart TD
    A[Read Current State] --> B[Normalize Thresholds]
    B --> C{Tank Level <= Low?}
    C -- Yes --> D[Open Input Valve]
    C -- No --> E{Tank Level >= High?}
    E -- Yes --> F[Close Input Valve]
    E -- No --> G[Keep Previous Valve State]
    D --> H[Read Constant Output Flow]
    F --> H
    G --> H
    H --> I[Compute Net Flow = Inflow - Outflow]
    I --> J[Update Tank Level and Clamp 0..100]
    J --> K[Re-check Valve with New Level]
    K --> L[Write Updated OPC UA Variables]
    L --> A
```

## 4) Code Structure in `server.py`

The file is intentionally split into small functions to make it easy to learn:
- `clamp(...)`: bounds values inside range.
- `normalize_thresholds(...)`: ensures low < high.
- `decide_input_valve(...)`: hysteresis-based valve decision.
- `compute_next_state(...)`: one complete simulation step.
- `main(...)`: OPC UA integration loop.

## 5) Running the Server

From project root:

```bash
uv run python server.py
```

Expected startup output:
- endpoint message
- periodic lines showing tank level, valve status, in/out flow

## 6) Running Tests + Plot

The test simulates many cycles and creates a plot image.

```bash
uv sync --group dev
uv run pytest -q
```

The test prints where the plot was written (temporary folder).

What the plot shows:
- Tank level over time
- Input flow and output flow
- Input valve ON/OFF state

## 7) Suggested Experiments

Try changing these values from an OPC UA client while the server runs:
- Increase `InputFlowRate` to see faster tank filling.
- Raise `LowLevelThreshold` to open valve earlier.
- Lower `HighLevelThreshold` to close valve earlier.

Observe how hysteresis controls valve behavior and avoids constant toggling.
