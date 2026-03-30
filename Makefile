.PHONY: install run render setup

install:
	uv sync

run:
	uv run streamlit run app.py

render:
	uv run manim render -qh animate.py TwoPhaseCommit

setup: install
	@echo "Ready! Run 'make run' to start the app."
	@echo "Run 'make render' to generate the animation video."
