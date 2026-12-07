"""Run the clinical placement coordinator on one exported file.

    python run_placement_pack.py comhs-sync-2026-12-07-online.json

Needs PLACEMENT_AGENT_ID and PLACEMENT_ENV_ID (from claude-lock.json after
`ant apply`) and credentials: `ant auth login`, or ANTHROPIC_API_KEY.
"""

import os
import sys
import time
from pathlib import Path

import anthropic

AGENT_ID = os.environ["PLACEMENT_AGENT_ID"]
ENV_ID = os.environ["PLACEMENT_ENV_ID"]
BUDGET_CENTS = os.environ.get("PLACEMENT_BUDGET_CENTS", "1500")  # hard cap per run, $15.00
OUT_DIR = Path("placement-pack")

# Starter rubric: tune the criteria to what you actually check before using the pack.
RUBRIC = """# Placement status pack
- /mnt/session/outputs/ holds placement-status.xlsx, chase-list.docx and brief.docx, and all three open without error.
- placement-status.xlsx has the sheets Summary, Students, Exceptions, Forms and documents, Cost and Rates.
- The Students, Forms and documents, and Cost sheets each have exactly one row per student in the input, and the three row counts are equal.
- Forms and documents has one column for every form in config.main.forms plus photo, passport, Emirates ID and visa, and each cell says received, missing or not yet due.
- The Cost totals row equals the sum of the rows above it, and every student without a cost shows one of: No site, No rate in MOU, Course hours not set.
- Every student with a missing form that is already due, no folder, or a missing core document appears in chase-list.docx with a draft email naming exactly what is outstanding.
- No student who has everything in place appears in chase-list.docx.
- The pack states the date of the OneDrive folder listing it relied on.
- No Emirates ID number appears in any deliverable.
- brief.docx is at most two pages and lists what could not be determined and why.
"""


def approve(event) -> bool:
    """A tool call the server could not judge: ask the person running the script."""
    print(f"\nThe agent wants to run {event.name}: {event.input}")
    return input("Allow? [y/N] ").strip().lower() == "y"


def main(path: Path) -> None:
    client = anthropic.Anthropic()

    uploaded = client.beta.files.upload(file=path)
    mount = f"/{path.name}"  # lands at /mnt/session/uploads/<name>
    session = client.beta.sessions.create(
        agent=AGENT_ID,
        environment_id=ENV_ID,
        title=f"Placement pack: {path.name}",
        resources=[{"type": "file", "file_id": uploaded.id, "mount_path": mount}],
        budget={"type": "limit", "max_list_cost": {"amount": BUDGET_CENTS, "currency": "USD"}},
    )
    # Swap 'default' for your workspace if your credentials are in another one.
    print(f"Watch live: https://platform.claude.com/workspaces/default/sessions/{session.id}")

    with client.beta.sessions.events.stream(session_id=session.id) as stream:
        client.beta.sessions.events.send(
            session_id=session.id,
            events=[
                {
                    "type": "user.define_outcome",
                    "description": (
                        f"Build the placement status pack from /mnt/session/uploads{mount}, "
                        "covering every student in the file."
                    ),
                    "rubric": {"type": "text", "content": RUBRIC},
                    "max_iterations": 4,
                }
            ],
        )
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)
            elif event.type == "agent.tool_use" and event.evaluated_permission == "ask":
                client.beta.sessions.events.send(
                    session_id=session.id,
                    events=[
                        {
                            "type": "user.tool_confirmation",
                            "tool_use_id": event.id,
                            "result": "allow" if approve(event) else "deny",
                        }
                    ],
                )
            elif event.type == "span.outcome_evaluation_end":
                print(f"\n[grader, round {event.iteration + 1}: {event.result}] {event.explanation}")
            elif event.type == "session.status_idle":
                if event.stop_reason.type == "budget_reached":
                    print(f"\nStopped at the budget cap. Raise PLACEMENT_BUDGET_CENTS and run again.")
                if event.stop_reason.type != "requires_action":
                    break
            elif event.type == "session.status_terminated":
                print("\nThe session ended early.")
                break

    OUT_DIR.mkdir(exist_ok=True)
    files = []
    for _ in range(5):  # outputs take a few seconds to be listed
        files = client.beta.files.list(scope_id=session.id, betas=["managed-agents-2026-04-01"]).data
        if files:
            break
        time.sleep(2)
    for f in files:
        client.beta.files.download(f.id).write_to_file(OUT_DIR / f.filename)
        print(f"Saved {OUT_DIR / f.filename}")
    if not files:
        print("No output files were produced. Open the session link above to see why.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
