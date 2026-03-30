# Two-Phase Commit

Interactive simulator and animated explainer for the Two-Phase Commit (2PC) protocol.

## Interactive Simulator (Streamlit)

Step through the 2PC protocol with real-world scenarios:

- **ATM Withdrawal** — bank DB, cash dispenser, audit log
- **Flight Booking** — airline, hotel, car rental
- **Order Processing** — inventory, payment, shipping

Inject failures (participant votes NO, coordinator crashes) and see how the protocol responds.

```
make install
make run
```

## Animated Explainer (Manim)

Renders a narration-ready video with three scenarios:

1. **Happy path** — all participants vote YES, transaction commits
2. **Participant votes NO** — one node rejects, entire transaction aborts
3. **Coordinator crashes** — the blocking problem, 2PC's fundamental trade-off

```
make render
```

Output: `media/videos/animate/1080p60/TwoPhaseCommit.mp4`

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- ffmpeg, cairo, pango (`brew install ffmpeg pango` on macOS)
