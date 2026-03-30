"""
Two-Phase Commit Protocol — Animated Explainer

Renders three scenarios:
  1. Happy path (all YES → COMMIT)
  2. Participant votes NO → ABORT
  3. Coordinator crashes → BLOCKED

Run:  make render
      uv run manim render -qh animate.py TwoPhaseCommit
"""

from manim import *

# ---------------------------------------------------------------------------
# Colors (designed for white background)
# ---------------------------------------------------------------------------
BG_COLOR = WHITE
COORD_COLOR = "#1565c0"
PART_COLOR = "#2e7d32"
MSG_COLOR_PREPARE = "#1565c0"
MSG_COLOR_YES = "#2e7d32"
MSG_COLOR_NO = "#c62828"
MSG_COLOR_COMMIT = "#2e7d32"
MSG_COLOR_ABORT = "#c62828"
BLOCKED_COLOR = "#e65100"
CRASHED_COLOR = "#616161"
TEXT_COLOR = "#212121"
DIM_COLOR = "#9e9e9e"
TITLE_COLOR = "#0d47a1"

FONT = "Helvetica Neue"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_node(label: str, color: str, width: float = 2.8, height: float = 1.1) -> VGroup:
    rect = RoundedRectangle(
        corner_radius=0.18, width=width, height=height,
        fill_color=color, fill_opacity=0.12,
        stroke_color=color, stroke_width=2.5,
    )
    text = Text(label, font=FONT, font_size=20, color=TEXT_COLOR)
    text.move_to(rect.get_center())
    return VGroup(rect, text)


def make_status(label: str, color: str, font_size: int = 17) -> Text:
    return Text(label, font=FONT, font_size=font_size, color=color, weight=BOLD)


def _edge_point(node: VGroup, direction: np.ndarray) -> np.ndarray:
    """Get the point on the node's rectangle edge in the given direction."""
    rect = node[0]
    center = rect.get_center()
    w = rect.width / 2
    h = rect.height / 2

    dx, dy = direction[0], direction[1]
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return center

    sx = w / abs(dx) if abs(dx) > 1e-9 else float('inf')
    sy = h / abs(dy) if abs(dy) > 1e-9 else float('inf')
    s = min(sx, sy)

    return center + np.array([dx * s, dy * s, 0])


def send_message(scene: Scene, start, end, label: str, color: str, run_time: float = 0.8):
    """Animate a message arrow from start edge to end edge with a label."""
    direction = end.get_center() - start.get_center()
    unit = direction / np.linalg.norm(direction)

    arrow_start = _edge_point(start, unit) + unit * 0.08
    arrow_end = _edge_point(end, -unit) - unit * 0.08

    arrow = Arrow(
        arrow_start, arrow_end,
        color=color, stroke_width=3, buff=0,
        max_tip_length_to_length_ratio=0.06,
    )

    midpoint = (arrow_start + arrow_end) / 2
    perp = np.array([-direction[1], direction[0], 0])
    perp = perp / np.linalg.norm(perp)
    msg_text = Text(label, font=FONT, font_size=15, color=color, weight=BOLD)
    msg_text.move_to(midpoint + perp * 0.3)

    scene.play(GrowArrow(arrow), FadeIn(msg_text), run_time=run_time)
    return VGroup(arrow, msg_text)


def flash_node(scene: Scene, node: VGroup, color: str, run_time: float = 0.5):
    rect = node[0]
    scene.play(
        rect.animate.set_fill(color, opacity=0.3).set_stroke(color),
        run_time=run_time,
    )


def update_status(scene: Scene, old_status: Text, new_label: str, color: str) -> Text:
    new_status = make_status(new_label, color)
    new_status.move_to(old_status.get_center())
    scene.play(FadeOut(old_status), FadeIn(new_status), run_time=0.4)
    return new_status


# ---------------------------------------------------------------------------
# Main Scene
# ---------------------------------------------------------------------------
# Audio timing from voiceover recording:
#   Intro:               0:02 – 0:40  (~38s)
#   Scenario 1 (happy):  0:43 – 2:14  (~91s)
#   Scenario 2 (NO):     2:17 – 3:23  (~66s)
#   Scenario 3 (crash):  3:26 – 4:55  (~89s)
#   Outro (held state):  4:56 – 5:43  (~47s)
#   Transitions:         ~3s each × 3 = 9s
# ---------------------------------------------------------------------------

class TwoPhaseCommit(Scene):
    def construct(self):
        self.camera.background_color = BG_COLOR

        self.intro()                    # target ~38s
        self.clear_and_pause()          # ~3s
        self.happy_path()               # target ~91s
        self.clear_and_pause()          # ~3s
        self.participant_votes_no()     # target ~66s
        self.clear_and_pause()          # ~3s
        self.coordinator_crashes()      # target ~136s (scenario + outro)

    # -- Utilities ----------------------------------------------------------

    def clear_and_pause(self):
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=0.8)
        self.wait(2)

    def build_layout(self, scenario_title: str, participant_names: list[str]):
        """Create coordinator + participants layout."""

        title = Text(scenario_title, font=FONT, font_size=28, color=TITLE_COLOR, weight=BOLD)
        title.to_edge(UP, buff=0.5)
        self.play(Write(title), run_time=1.0)
        self.wait(2)

        coord = make_node("Coordinator", COORD_COLOR)
        coord.move_to(UP * 1.8)

        n = len(participant_names)
        parts = []
        spacing = min(4.2, 11.0 / max(n, 1))
        total_width = (n - 1) * spacing
        for i, name in enumerate(participant_names):
            p = make_node(name, PART_COLOR)
            x = -total_width / 2 + i * spacing
            p.move_to(DOWN * 1.2 + RIGHT * x)
            parts.append(p)

        self.play(FadeIn(coord), *[FadeIn(p) for p in parts], run_time=0.8)
        self.wait(2)

        coord_status = make_status("INITIAL", DIM_COLOR)
        coord_status.next_to(coord, DOWN, buff=0.2)

        part_statuses = []
        for p in parts:
            s = make_status("INITIAL", DIM_COLOR)
            s.next_to(p, DOWN, buff=0.2)
            part_statuses.append(s)

        self.play(FadeIn(coord_status), *[FadeIn(s) for s in part_statuses], run_time=0.5)
        self.wait(2)

        return coord, parts, coord_status, part_statuses, title

    def show_phase_label(self, text: str, color: str = TEXT_COLOR) -> Text:
        label = Text(text, font=FONT, font_size=22, color=color, slant=ITALIC)
        label.to_edge(LEFT, buff=0.6).shift(DOWN * 3.2)
        self.play(FadeIn(label), run_time=0.5)
        self.wait(1)
        return label

    # -- Intro (~38s) -------------------------------------------------------
    # Audio: "You are standing at an ATM abroad..."
    # 0:02 title visible
    # 0:08 ATM diagram appears
    # 0:19 $200 arrow
    # 0:25 debit/dispense arrows
    # 0:33 "Both must succeed..."
    # 0:38 "That's the problem..."

    def intro(self):
        title = Text("Two-Phase Commit", font=FONT, font_size=42, color=TITLE_COLOR, weight=BOLD)
        subtitle = Text("The Protocol Behind Every All-or-Nothing Guarantee", font=FONT, font_size=20, color=DIM_COLOR)
        subtitle.next_to(title, DOWN, buff=0.3)
        title_group = VGroup(title, subtitle)
        title_group.move_to(ORIGIN)

        self.play(FadeIn(title, shift=UP * 0.3), run_time=1.0)       # 0:00–0:01
        self.play(FadeIn(subtitle), run_time=0.6)                     # 0:01–0:02
        self.wait(5)                                                   # hold until 0:07

        self.play(
            title_group.animate.to_edge(UP, buff=0.5).scale(0.7),
            run_time=0.8,
        )                                                              # 0:07–0:08

        you = make_node("You", COORD_COLOR, width=1.8, height=0.9)
        you.move_to(LEFT * 4.5)
        atm = make_node("ATM", "#7b1fa2", width=2.0, height=0.9)
        atm.move_to(ORIGIN)
        home_bank = make_node("Your Bank", MSG_COLOR_ABORT, width=2.4, height=0.9)
        home_bank.move_to(RIGHT * 2.5 + UP * 1.2)
        local_bank = make_node("Local Bank", MSG_COLOR_ABORT, width=2.4, height=0.9)
        local_bank.move_to(RIGHT * 2.5 + DOWN * 1.2)

        self.play(FadeIn(you), run_time=0.6)                          # 0:08–0:09
        self.wait(1)
        self.play(FadeIn(atm), run_time=0.6)                          # 0:10–0:11
        self.wait(1)
        self.play(FadeIn(home_bank), FadeIn(local_bank), run_time=0.6) # 0:12–0:13
        self.wait(4)                                                   # hold until ~0:17

        req = send_message(self, you, atm, "$200", COORD_COLOR, run_time=0.8)  # 0:17–0:18
        self.wait(3)                                                   # hold until ~0:21

        debit_arrow = send_message(self, atm, home_bank, "Debit account", MSG_COLOR_ABORT, run_time=0.8)  # ~0:22
        self.wait(2)
        dispense_arrow = send_message(self, atm, local_bank, "Dispense cash", MSG_COLOR_ABORT, run_time=0.8)  # ~0:25
        self.wait(4)                                                   # hold until ~0:30

        question = Text("Both must succeed, or neither should proceed.", font=FONT, font_size=22, color=TEXT_COLOR, weight=BOLD)
        question.to_edge(DOWN, buff=0.6)
        self.play(FadeIn(question), run_time=0.8)                      # ~0:31
        self.wait(4)                                                   # hold until ~0:35

        answer = Text("This is the problem Two-Phase Commit solves.", font=FONT, font_size=22, color=TITLE_COLOR, weight=BOLD)
        answer.move_to(question.get_center())
        self.play(FadeOut(question), FadeIn(answer), run_time=0.6)     # ~0:36
        self.wait(3)                                                   # hold until ~0:39

    # -- Scenario 1: Happy Path (~91s) --------------------------------------
    # Audio: 0:43 "Now let's walk through..."
    #        0:58 "Phase 1 is the prepare phase..."
    #        1:07 PREPARE arrows
    #        1:14 "acquires locks..."
    #        1:23 "Then each participant votes..."
    #        1:32 "binding promise..."
    #        1:38 "All three vote YES. Phase 2..."
    #        1:58 "Each participant makes changes permanent..."
    #        2:06 "distributed transaction is complete"

    def happy_path(self):
        coord, parts, cs, ps, title = self.build_layout(
            "Scenario 1: Happy Path — All Commit",
            ["Bank DB", "ATM Dispenser", "Audit Log"],
        )
        # ~8s for build_layout. Now at ~0:51 in audio

        # Phase 1: Prepare
        phase = self.show_phase_label("Phase 1 — Prepare")             # ~0:53
        cs = update_status(self, cs, "WAITING", COORD_COLOR)
        self.wait(4)                                                    # narrator explains prepare phase until ~0:58

        prepare_msgs = []
        for p in parts:
            msg = send_message(self, coord, p, "PREPARE", MSG_COLOR_PREPARE, run_time=0.8)
            prepare_msgs.append(msg)
            self.wait(1)
        # ~1:04. Narrator talks about locks, WAL until 1:23

        self.wait(8)                                                    # hold while narrator explains locks/WAL

        # Participants vote YES
        for i, p in enumerate(parts):
            flash_node(self, p, MSG_COLOR_YES)
            ps[i] = update_status(self, ps[i], "PREPARED", MSG_COLOR_YES)
            self.wait(2)
        # ~1:30

        self.wait(3)                                                    # "binding promise" narration
        self.play(*[FadeOut(m) for m in prepare_msgs], run_time=0.4)
        self.wait(1)

        vote_msgs = []
        for p in parts:
            msg = send_message(self, p, coord, "VOTE YES", MSG_COLOR_YES, run_time=0.8)
            vote_msgs.append(msg)
            self.wait(1)
        # ~1:40

        self.wait(4)                                                    # "All three vote YES. Phase 2..."
        self.play(FadeOut(phase), *[FadeOut(m) for m in vote_msgs], run_time=0.5)
        self.wait(2)

        # Phase 2: Commit
        phase = self.show_phase_label("Phase 2 — Commit")              # ~1:48
        self.wait(2)
        flash_node(self, coord, MSG_COLOR_COMMIT)
        cs = update_status(self, cs, "COMMITTED", MSG_COLOR_COMMIT)
        self.wait(3)                                                    # narrator: "writes commit record..."

        commit_msgs = []
        for p in parts:
            msg = send_message(self, coord, p, "COMMIT", MSG_COLOR_COMMIT, run_time=0.8)
            commit_msgs.append(msg)
            self.wait(1)
        # ~1:58

        self.wait(3)                                                    # "Each participant makes changes permanent..."

        for i, p in enumerate(parts):
            flash_node(self, p, MSG_COLOR_COMMIT)
            ps[i] = update_status(self, ps[i], "COMMITTED", MSG_COLOR_COMMIT)
            self.wait(1.5)
        # ~2:06

        self.wait(2)
        self.play(*[FadeOut(m) for m in commit_msgs], run_time=0.4)
        self.wait(1)

        # ACKs
        ack_msgs = []
        for p in parts:
            msg = send_message(self, p, coord, "ACK", MSG_COLOR_COMMIT, run_time=0.5)
            ack_msgs.append(msg)

        self.wait(2)
        self.play(*[FadeOut(m) for m in ack_msgs], run_time=0.4)

        # Result
        self.play(FadeOut(phase), run_time=0.3)
        result = Text("Transaction Committed — All or Nothing Satisfied", font=FONT, font_size=26, color=MSG_COLOR_COMMIT, weight=BOLD)
        result.to_edge(DOWN, buff=0.5)
        self.play(FadeIn(result), run_time=0.8)
        self.wait(5)                                                    # "all or nothing guarantee is satisfied"
        self.play(FadeOut(result), run_time=0.5)

    # -- Scenario 2: Participant Votes NO (~66s) ----------------------------
    # Audio: 2:17 "Now let's see what happens..."
    #        2:29 "coordinator sends prepare to all three"
    #        2:41 "car rental votes no"
    #        2:50 "all or nothing rule kicks in"
    #        3:00 "coordinator sends abort"
    #        3:07 "roll back using undo logs"
    #        3:16 "don't end up with a flight..."

    def participant_votes_no(self):
        coord, parts, cs, ps, title = self.build_layout(
            "Scenario 2: Participant Votes NO — Abort",
            ["Airline", "Hotel", "Car Rental"],
        )
        # ~8s for build_layout. Now at ~2:25

        # Phase 1: Prepare
        phase = self.show_phase_label("Phase 1 — Prepare")
        cs = update_status(self, cs, "WAITING", COORD_COLOR)
        self.wait(2)                                                    # ~2:29

        prepare_msgs = []
        for p in parts:
            msg = send_message(self, coord, p, "PREPARE", MSG_COLOR_PREPARE, run_time=0.8)
            prepare_msgs.append(msg)
            self.wait(1)
        # ~2:34

        self.wait(3)                                                    # narrator explains prepare

        # First two vote YES, last votes NO
        for i in range(2):
            flash_node(self, parts[i], MSG_COLOR_YES)
            ps[i] = update_status(self, ps[i], "PREPARED", MSG_COLOR_YES)
            self.wait(1.5)
        # ~2:41

        self.wait(1)
        flash_node(self, parts[2], MSG_COLOR_NO)
        ps[2] = update_status(self, ps[2], "VOTE NO", MSG_COLOR_NO)
        self.wait(3)                                                    # "maybe they are sold out"

        self.play(*[FadeOut(m) for m in prepare_msgs], run_time=0.4)
        self.wait(1)

        vote_msgs = []
        for i in range(2):
            msg = send_message(self, parts[i], coord, "VOTE YES", MSG_COLOR_YES, run_time=0.7)
            vote_msgs.append(msg)
            self.wait(0.5)

        self.wait(1)
        msg = send_message(self, parts[2], coord, "VOTE NO", MSG_COLOR_NO, run_time=0.7)
        vote_msgs.append(msg)

        self.wait(4)                                                    # "all or nothing rule kicks in" ~2:50–2:56
        self.play(FadeOut(phase), *[FadeOut(m) for m in vote_msgs], run_time=0.5)
        self.wait(2)

        # Phase 2: Abort
        phase = self.show_phase_label("Phase 2 — Abort")                # ~3:00
        self.wait(1)
        flash_node(self, coord, MSG_COLOR_ABORT)
        cs = update_status(self, cs, "ABORTED", MSG_COLOR_ABORT)
        self.wait(2)

        abort_msgs = []
        for p in parts:
            msg = send_message(self, coord, p, "ABORT", MSG_COLOR_ABORT, run_time=0.8)
            abort_msgs.append(msg)
            self.wait(1)
        # ~3:07

        self.wait(2)                                                    # "roll back using undo logs"

        for i, p in enumerate(parts):
            flash_node(self, p, MSG_COLOR_ABORT)
            ps[i] = update_status(self, ps[i], "ABORTED", MSG_COLOR_ABORT)
            self.wait(1)
        # ~3:13

        self.wait(1)
        self.play(*[FadeOut(m) for m in abort_msgs], run_time=0.4)

        self.play(FadeOut(phase), run_time=0.3)
        result = Text("Transaction Aborted — No Partial Commits", font=FONT, font_size=26, color=MSG_COLOR_ABORT, weight=BOLD)
        result.to_edge(DOWN, buff=0.5)
        self.play(FadeIn(result), run_time=0.8)
        self.wait(5)                                                    # "don't end up with a flight..."
        self.play(FadeOut(result), run_time=0.5)

    # -- Scenario 3: Coordinator Crashes (~89s + 47s outro = 136s) ----------
    # Audio: 3:26 "this is where it gets interesting"
    #        3:35 "coordinator sends prepare"
    #        3:41 "vote yes"
    #        3:53 "it crashes"
    #        4:02 "look at the participants"
    #        4:10 "binding promise... can't abort"
    #        4:18 "can't commit either"
    #        4:24 "stuck. locks held."
    #        4:32 "formally proven..."
    #        4:48 "cascading lock contention"
    #        4:56 "this is why modern systems..."
    #        5:26 "47 years old..."
    #        5:43 end

    def coordinator_crashes(self):
        coord, parts, cs, ps, title = self.build_layout(
            "Scenario 3: Coordinator Crashes — Blocking",
            ["Inventory DB", "Payment", "Shipping"],
        )
        # ~8s for build_layout. Now at ~3:34

        # Phase 1: Prepare
        phase = self.show_phase_label("Phase 1 — Prepare")
        cs = update_status(self, cs, "WAITING", COORD_COLOR)
        self.wait(2)                                                    # ~3:38

        prepare_msgs = []
        for p in parts:
            msg = send_message(self, coord, p, "PREPARE", MSG_COLOR_PREPARE, run_time=0.8)
            prepare_msgs.append(msg)
            self.wait(1)
        # ~3:43

        self.wait(3)                                                    # narrator explains

        # All vote YES
        for i, p in enumerate(parts):
            flash_node(self, p, MSG_COLOR_YES)
            ps[i] = update_status(self, ps[i], "PREPARED", MSG_COLOR_YES)
            self.wait(1.5)
        # ~3:51

        self.wait(2)
        self.play(*[FadeOut(m) for m in prepare_msgs], run_time=0.4)
        self.wait(1)

        vote_msgs = []
        for p in parts:
            msg = send_message(self, p, coord, "VOTE YES", MSG_COLOR_YES, run_time=0.8)
            vote_msgs.append(msg)
            self.wait(1)
        # ~3:58

        self.wait(3)                                                    # "about to decide commit..."
        self.play(FadeOut(phase), *[FadeOut(m) for m in vote_msgs], run_time=0.5)
        self.wait(2)

        # Coordinator CRASHES                                           # ~4:04
        phase = self.show_phase_label("Coordinator Crashes!", MSG_COLOR_ABORT)
        self.wait(2)

        coord_rect = coord[0]
        coord_text = coord[1]
        self.play(
            coord_rect.animate.set_fill(CRASHED_COLOR, opacity=0.6).set_stroke(CRASHED_COLOR),
            coord_text.animate.set_color(WHITE),
            run_time=1.0,
        )
        cs = update_status(self, cs, "CRASHED", CRASHED_COLOR)

        crash_label = Text("No decision sent!", font=FONT, font_size=18, color=MSG_COLOR_ABORT, weight=BOLD)
        crash_label.next_to(coord, RIGHT, buff=0.4)
        self.play(FadeIn(crash_label), run_time=0.5)

        self.wait(5)                                                    # "look at participants... binding promise"

        # Participants become BLOCKED                                   # ~4:14
        for i, p in enumerate(parts):
            flash_node(self, p, BLOCKED_COLOR)
            ps[i] = update_status(self, ps[i], "BLOCKED", BLOCKED_COLOR)
            self.wait(3)                                                # slow reveal, narrator explains each
        # ~4:26

        self.wait(3)
        self.play(FadeOut(phase), run_time=0.3)

        # Hold on blocked state for rest of narration + full outro      # ~4:30
        # Narrator continues: "formally proven... cascading lock contention..."
        # Then outro: "modern systems layer... 47 years old..."
        # Until ~5:43
        self.wait(75)
