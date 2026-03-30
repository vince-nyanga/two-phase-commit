import streamlit as st
from dataclasses import dataclass, field
from copy import deepcopy

# ---------------------------------------------------------------------------
# Data Model
# ---------------------------------------------------------------------------

STATES = {
    "INITIAL": ("#e0e0e0", "⏳"),
    "WAITING": ("#fff3cd", "⏳"),
    "PREPARED": ("#fff3cd", "🔒"),
    "COMMITTED": ("#d4edda", "✅"),
    "ABORTED": ("#f8d7da", "❌"),
    "BLOCKED": ("#ffe0b2", "🚫"),
    "CRASHED": ("#616161", "💥"),
}

DOT_COLORS = {
    "INITIAL": "#e0e0e0",
    "WAITING": "#fff9c4",
    "PREPARED": "#fff9c4",
    "COMMITTED": "#c8e6c9",
    "ABORTED": "#ffcdd2",
    "BLOCKED": "#ffe0b2",
    "CRASHED": "#9e9e9e",
}

SCENARIOS = {
    "ATM Withdrawal": {
        "description": "You withdraw $500 from a foreign ATM. Your home bank must debit your account and the ATM's bank must authorize cash dispensing. Both must succeed or neither proceeds.",
        "coordinator": "ATM Controller",
        "participants": ["Core Banking DB", "ATM Cash Dispenser", "Audit Log", "Fraud Detection", "Fee Ledger"],
        "transaction": "Withdraw $500 from account #4821",
    },
    "Flight Booking": {
        "description": "Booking a vacation package requires reserving a flight, hotel, and rental car atomically. If any reservation fails, none should be confirmed.",
        "coordinator": "Travel Booking Service",
        "participants": ["Airline Reservation", "Hotel Booking", "Car Rental", "Travel Insurance", "Loyalty Points"],
        "transaction": "Book round-trip NYC → LON + Hilton 5 nights + Hertz rental",
    },
    "Order Processing": {
        "description": "An e-commerce order must update inventory, charge payment, and schedule shipment. Partial completion (charged but not shipped) is unacceptable.",
        "coordinator": "Order Service",
        "participants": ["Inventory DB", "Payment Gateway", "Shipping Service", "Invoice Generator", "Notification Service"],
        "transaction": "Process order #9173 — 2× Widget Pro, 1× Gadget Mini",
    },
}

FAILURE_MODES = {
    "Happy Path": "All participants vote YES. The coordinator commits the transaction.",
    "Participant Votes NO": "One participant cannot fulfill the request and votes NO. The coordinator aborts the entire transaction.",
    "Coordinator Crashes": "The coordinator crashes after collecting votes but before sending its decision. Participants are left BLOCKED — the core trade-off of 2PC.",
    "Participant Crashes": "One participant crashes before it can vote. The coordinator times out and aborts.",
}


@dataclass
class Message:
    from_node: str
    to_node: str
    msg_type: str  # PREPARE, VOTE_YES, VOTE_NO, COMMIT, ABORT
    step: int


@dataclass
class Participant:
    name: str
    node_id: str
    state: str = "INITIAL"
    vote: str | None = None
    will_vote: str = "YES"
    crashed: bool = False


@dataclass
class SimState:
    scenario_key: str
    coordinator_name: str
    coordinator_state: str = "INITIAL"
    participants: list[Participant] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)
    step: int = 0
    max_step: int = 5
    failure_mode: str = "Happy Path"
    explanation: str = ""
    phase_name: str = "Initial State"
    done: bool = False


def create_sim(scenario_key: str, num_participants: int, failure_mode: str) -> SimState:
    scenario = SCENARIOS[scenario_key]
    participants = []
    for i in range(num_participants):
        name = scenario["participants"][i] if i < len(scenario["participants"]) else f"Participant {i+1}"
        participants.append(Participant(name=name, node_id=f"p{i}"))

    sim = SimState(
        scenario_key=scenario_key,
        coordinator_name=scenario["coordinator"],
        participants=participants,
        failure_mode=failure_mode,
    )

    if failure_mode == "Participant Votes NO":
        sim.participants[-1].will_vote = "NO"
    elif failure_mode == "Participant Crashes":
        sim.participants[-1].crashed = True

    scenario_desc = scenario["description"]
    tx = scenario["transaction"]
    sim.explanation = f"**Transaction:** {tx}\n\n{scenario_desc}\n\nThe **{scenario['coordinator']}** (coordinator) will manage this distributed transaction across **{num_participants} participants**. Click **Next Step** to begin."
    sim.phase_name = "Initial State"
    return sim


# ---------------------------------------------------------------------------
# Protocol Step Engine
# ---------------------------------------------------------------------------

def advance_step(sim: SimState) -> SimState:
    sim = deepcopy(sim)

    if sim.step == 0:
        # Phase 1 begins: Coordinator sends PREPARE
        sim.step = 1
        sim.coordinator_state = "WAITING"
        sim.phase_name = "Phase 1 — Prepare"
        for p in sim.participants:
            sim.messages.append(Message("coordinator", p.node_id, "PREPARE", step=1))

        participant_names = ", ".join(p.name for p in sim.participants)
        sim.explanation = (
            f"**The coordinator sends PREPARE to all participants.**\n\n"
            f"The {sim.coordinator_name} initiates the transaction by sending a `PREPARE` message to: {participant_names}.\n\n"
            f"Each participant must now determine whether it *can* commit. It will execute the transaction locally, "
            f"acquire locks on the affected resources, and write undo/redo information to its write-ahead log."
        )

    elif sim.step == 1:
        # Participants vote
        sim.step = 2
        sim.phase_name = "Phase 1 — Voting"
        vote_results = []
        for p in sim.participants:
            if p.crashed:
                p.state = "CRASHED"
                vote_results.append(f"- **{p.name}**: 💥 CRASHED — unable to respond")
            elif p.will_vote == "NO":
                p.state = "ABORTED"
                p.vote = "NO"
                sim.messages.append(Message(p.node_id, "coordinator", "VOTE_NO", step=2))
                vote_results.append(f"- **{p.name}**: ❌ Votes **NO** — cannot fulfill the request")
            else:
                p.state = "PREPARED"
                p.vote = "YES"
                sim.messages.append(Message(p.node_id, "coordinator", "VOTE_YES", step=2))
                vote_results.append(f"- **{p.name}**: ✅ Votes **YES** — ready to commit")

        sim.explanation = (
            f"**Each participant votes YES or NO.**\n\n"
            + "\n".join(vote_results)
            + "\n\n"
        )
        if any(p.vote == "NO" or p.crashed for p in sim.participants):
            sim.explanation += "⚠️ Not all participants voted YES. The coordinator will have to **abort**."
        else:
            sim.explanation += "All participants voted YES. Once a participant votes YES, it has made a **binding promise** — it cannot unilaterally back out."

    elif sim.step == 2:
        # Coordinator decides
        sim.step = 3
        sim.phase_name = "Phase 2 — Decision"

        if sim.failure_mode == "Coordinator Crashes":
            sim.coordinator_state = "CRASHED"
            sim.explanation = (
                "**💥 The coordinator has CRASHED!**\n\n"
                "The coordinator received all YES votes and was about to commit — but it crashed before broadcasting its decision.\n\n"
                "This is the **blocking scenario** — the fundamental trade-off of 2PC. "
                "Participants voted YES (a binding promise), so they cannot abort on their own. "
                "But they never received the commit decision, so they cannot commit either. "
                "Their locks are held. Their resources are frozen. They must **wait indefinitely** for the coordinator to recover.\n\n"
                "This has been formally proven: no commit protocol can simultaneously handle arbitrary failures *and* allow independent recovery."
            )
        elif any(p.vote == "NO" or p.crashed for p in sim.participants):
            sim.coordinator_state = "ABORTED"
            sim.explanation = (
                "**The coordinator decides to ABORT.**\n\n"
                "Since not all participants voted YES, the coordinator writes an `ABORT` record to its log. "
                "The all-or-nothing guarantee means the entire transaction must be rolled back — even participants that voted YES will undo their work."
            )
        else:
            sim.coordinator_state = "COMMITTED"
            sim.explanation = (
                "**The coordinator decides to COMMIT.**\n\n"
                "All participants voted YES. The coordinator writes a `COMMIT` record to its durable log. "
                "This is the **point of no return** — once this record is written, the transaction will eventually be committed, "
                "even if the coordinator crashes after this point (it will replay the decision on recovery)."
            )

    elif sim.step == 3:
        # Coordinator sends decision (or stays crashed)
        sim.step = 4
        sim.phase_name = "Phase 2 — Broadcasting Decision"

        if sim.coordinator_state == "CRASHED":
            for p in sim.participants:
                if p.state == "PREPARED":
                    p.state = "BLOCKED"
            sim.explanation = (
                "**No decision is broadcast — participants are BLOCKED.**\n\n"
                "With the coordinator down, no `COMMIT` or `ABORT` message is sent. "
                "Each participant that voted YES is now stuck in a **BLOCKED** state:\n\n"
                "- They hold locks on their resources\n"
                "- They cannot commit (no decision received)\n"
                "- They cannot abort (they made a binding YES promise)\n"
                "- Other transactions waiting for these locks are also stalled\n\n"
                "In practice, this window is typically very short (milliseconds). But when a coordinator failure "
                "coincides with this window, cascading lock contention can bring down significant portions of the system."
            )
            sim.done = True
        elif sim.coordinator_state == "ABORTED":
            for p in sim.participants:
                if not p.crashed:
                    sim.messages.append(Message("coordinator", p.node_id, "ABORT", step=4))
            sim.explanation = (
                "**The coordinator sends ABORT to all participants.**\n\n"
                "Each participant will roll back using the undo information in its write-ahead log, "
                "release all locks, and acknowledge the abort."
            )
        else:
            for p in sim.participants:
                sim.messages.append(Message("coordinator", p.node_id, "COMMIT", step=4))
            sim.explanation = (
                "**The coordinator sends COMMIT to all participants.**\n\n"
                "Each participant will make the transaction permanent using the redo information in its write-ahead log, "
                "release all locks, and acknowledge the commit."
            )

    elif sim.step == 4:
        # Participants apply decision
        sim.step = 5
        sim.phase_name = "Complete"

        if sim.coordinator_state == "COMMITTED":
            for p in sim.participants:
                p.state = "COMMITTED"
                sim.messages.append(Message(p.node_id, "coordinator", "ACK", step=5))
            sim.explanation = (
                "**All participants COMMIT and acknowledge.**\n\n"
                "✅ The distributed transaction is complete. All participants have applied the changes, "
                "released their locks, and sent acknowledgments to the coordinator.\n\n"
                "**Result:** The all-or-nothing guarantee is satisfied — every participant committed."
            )
        elif sim.coordinator_state == "ABORTED":
            for p in sim.participants:
                if not p.crashed:
                    p.state = "ABORTED"
                    sim.messages.append(Message(p.node_id, "coordinator", "ACK", step=5))
            sim.explanation = (
                "**All participants ABORT and acknowledge.**\n\n"
                "❌ The distributed transaction has been rolled back. All participants have undone their changes, "
                "released their locks, and sent acknowledgments.\n\n"
                "**Result:** The all-or-nothing guarantee is satisfied — no participant committed."
            )
        sim.done = True

    return sim


# ---------------------------------------------------------------------------
# Graphviz DOT Builder
# ---------------------------------------------------------------------------

def build_dot(sim: SimState) -> str:
    lines = [
        'digraph G {',
        '  rankdir=TB;',
        '  bgcolor="transparent";',
        '  node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=12, margin="0.3,0.15"];',
        '  edge [fontname="Helvetica", fontsize=10];',
        '',
    ]

    # Coordinator
    c_color = DOT_COLORS.get(sim.coordinator_state, "#e0e0e0")
    c_font = "white" if sim.coordinator_state == "CRASHED" else "black"
    c_label = f"{sim.coordinator_name}\\n[{sim.coordinator_state}]"
    lines.append(f'  coordinator [label="{c_label}", fillcolor="{c_color}", fontcolor="{c_font}"];')
    lines.append('')

    # Participants
    for p in sim.participants:
        p_color = DOT_COLORS.get(p.state, "#e0e0e0")
        p_font = "white" if p.state == "CRASHED" else "black"
        vote_str = f"\\nVote: {p.vote}" if p.vote else ""
        p_label = f"{p.name}\\n[{p.state}]{vote_str}"
        lines.append(f'  {p.node_id} [label="{p_label}", fillcolor="{p_color}", fontcolor="{p_font}"];')

    lines.append('')

    # Messages for current step
    current_messages = [m for m in sim.messages if m.step == sim.step]
    for msg in current_messages:
        from_id = msg.from_node
        to_id = msg.to_node
        label = msg.msg_type

        if msg.msg_type == "PREPARE":
            style = 'style="dashed", color="#1565c0", fontcolor="#1565c0"'
        elif msg.msg_type in ("VOTE_YES", "ACK"):
            style = 'style="bold", color="#2e7d32", fontcolor="#2e7d32"'
        elif msg.msg_type == "VOTE_NO":
            style = 'style="bold", color="#c62828", fontcolor="#c62828"'
        elif msg.msg_type == "COMMIT":
            style = 'style="bold", color="#2e7d32", fontcolor="#2e7d32"'
        elif msg.msg_type == "ABORT":
            style = 'style="bold", color="#c62828", fontcolor="#c62828"'
        else:
            style = ""

        lines.append(f'  {from_id} -> {to_id} [label="  {label}  ", {style}];')

    lines.append('}')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# UI Helpers
# ---------------------------------------------------------------------------

def state_badge(state: str) -> str:
    colors = {
        "INITIAL": "gray",
        "WAITING": "orange",
        "PREPARED": "orange",
        "COMMITTED": "green",
        "ABORTED": "red",
        "BLOCKED": "orange",
        "CRASHED": "gray",
    }
    emoji = STATES.get(state, ("", ""))[1]
    color = colors.get(state, "gray")
    return f":{color}[{emoji} {state}]"


def render_node_card(name: str, state: str, role: str, vote: str | None = None):
    st.markdown(f"**{name}**  \n*{role}*")
    st.markdown(state_badge(state))
    if vote:
        st.markdown(f"Vote: **{vote}**")
    st.divider()


# ---------------------------------------------------------------------------
# Main App
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Two-Phase Commit Simulator",
    page_icon="🔄",
    layout="wide",
)

st.markdown("""
<style>
    .block-container { padding-top: 2rem; }
    [data-testid="stSidebar"] { min-width: 320px; }
</style>
""", unsafe_allow_html=True)

# -- Sidebar --
with st.sidebar:
    st.title("🔄 2PC Simulator")
    st.caption("Interactive Two-Phase Commit Protocol")
    st.divider()

    scenario = st.selectbox(
        "Scenario",
        list(SCENARIOS.keys()),
        help="Choose a real-world scenario to simulate",
    )

    num_participants = st.slider(
        "Number of Participants",
        min_value=2, max_value=5, value=3,
        help="How many nodes participate in the distributed transaction",
    )

    failure_mode = st.radio(
        "Failure Mode",
        list(FAILURE_MODES.keys()),
        help="Inject a failure to see how 2PC handles it",
    )
    st.caption(FAILURE_MODES[failure_mode])

    st.divider()

    # Check if config changed
    config_key = f"{scenario}|{num_participants}|{failure_mode}"
    if "config_key" not in st.session_state or st.session_state.config_key != config_key:
        st.session_state.sim = create_sim(scenario, num_participants, failure_mode)
        st.session_state.config_key = config_key

    sim: SimState = st.session_state.sim

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("⏭️ Next Step", width="stretch", disabled=sim.done, type="primary"):
            st.session_state.sim = advance_step(sim)
            st.rerun()
    with col_b:
        if st.button("🔄 Reset", width="stretch"):
            st.session_state.sim = create_sim(scenario, num_participants, failure_mode)
            st.rerun()

    st.divider()
    total = sim.max_step
    st.progress(min(sim.step / total, 1.0), text=f"Step {sim.step} of {total}")

# -- Main Content --
sim = st.session_state.sim

st.markdown(f"### {SCENARIOS[sim.scenario_key]['transaction']}")
st.caption(f"Scenario: {sim.scenario_key}  •  Failure Mode: {sim.failure_mode}")

left, center, right = st.columns([1, 2, 1])

# -- Left Column: Node States --
with left:
    st.markdown("#### Node States")

    render_node_card(sim.coordinator_name, sim.coordinator_state, "Coordinator")

    for p in sim.participants:
        render_node_card(p.name, p.state, "Participant", p.vote)

# -- Center Column: Protocol Visualization --
with center:
    st.markdown(f"#### {sim.phase_name}")
    dot = build_dot(sim)
    st.graphviz_chart(dot)

# -- Right Column: Explanation --
with right:
    st.markdown(f"#### Step {sim.step}: {sim.phase_name}")
    st.markdown(sim.explanation)

    if sim.done:
        if sim.coordinator_state == "COMMITTED":
            st.success("Transaction committed successfully.")
        elif sim.coordinator_state == "CRASHED":
            st.error("Participants are BLOCKED — waiting for coordinator recovery.")
        else:
            st.warning("Transaction aborted — all changes rolled back.")

    # Message log
    with st.expander("📨 Message Log", expanded=False):
        if sim.messages:
            for msg in sim.messages:
                arrow = "→"
                from_name = sim.coordinator_name if msg.from_node == "coordinator" else next(
                    (p.name for p in sim.participants if p.node_id == msg.from_node), msg.from_node
                )
                to_name = sim.coordinator_name if msg.to_node == "coordinator" else next(
                    (p.name for p in sim.participants if p.node_id == msg.to_node), msg.to_node
                )
                st.text(f"  Step {msg.step}:  {from_name} {arrow} {to_name}  [{msg.msg_type}]")
        else:
            st.caption("No messages yet.")

# -- Bottom: Educational Content --
st.divider()

col1, col2 = st.columns(2)

with col1:
    with st.expander("📖 How Two-Phase Commit Works"):
        st.markdown("""
**Phase 1 — Prepare (The Vote)**
1. The coordinator sends `PREPARE` to every participant.
2. Each participant executes the transaction locally, acquires locks, writes undo/redo info to its write-ahead log.
3. Each participant responds with `YES` (can commit) or `NO` (cannot).
4. A YES vote is a **binding promise** — the participant cannot unilaterally back out.

**Phase 2 — Commit or Abort (The Decision)**
1. If every participant voted YES → coordinator sends `COMMIT`.
2. If any participant voted NO → coordinator sends `ABORT`.
3. Each participant executes the decision, releases locks, and acknowledges.

**Cost:** 2 network round trips, 3N messages for N participants.
In a same-datacenter deployment, this adds ~2-5ms overhead per transaction.
""")

    with st.expander("⚠️ The Blocking Problem"):
        st.markdown("""
If all participants vote YES but the **coordinator crashes before broadcasting its decision**, participants are stuck:

- They voted YES → they surrendered the right to abort
- They never received COMMIT → they cannot commit
- **Locks are held, resources frozen, waiting indefinitely**

This is not theoretical — it has been formally proven that no commit protocol can simultaneously
handle arbitrary failures *and* allow independent recovery. Blocking is baked into the math.

**Three-Phase Commit (3PC)** was proposed to fix this by adding a "pre-commit" phase.
In practice, 3PC assumes no network partitions, which makes it unsafe in real environments.
Virtually no production system uses 3PC.
""")

with col2:
    with st.expander("🏗️ 2PC in the Wild"):
        st.markdown("""
- **Financial Systems:** ATM networks, interbank transfers, stock settlement
- **Travel:** Multi-leg booking (flight + hotel + car) coordination
- **Enterprise (XA):** ERP systems coordinating inventory, billing, and shipping
- **Google Spanner:** 2PC on top of Paxos groups with TrueTime for global consistency
- **CockroachDB:** Parallel Commits — halves final-batch latency
- **Dropbox Edgestore:** Modified 2PC handling 10M+ requests/second
""")

    with st.expander("🔀 Complementary Patterns"):
        st.markdown("""
**Saga Pattern** — Each service runs a local transaction and publishes an event.
Failures trigger compensating transactions. Provides eventual consistency, not strong.

**Transactional Outbox** — Write business data + outbox message in one local transaction.
A separate process publishes to the message broker. No distributed transaction needed.

**Deterministic Databases (Calvin)** — Agree on transaction order *before* execution.
All replicas arrive at the same state without coordination.
Trade-off: must know full read/write set in advance.

**When to use 2PC:** Strong consistency is non-negotiable, participants are co-located,
participant count is small (2-5), and you control all participants.
""")
