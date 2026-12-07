# Clinical placement coordinator (Claude Managed Agent)

Turns one export of the CoMHS Clinical Training app into a placement status pack:
`placement-status.xlsx`, `chase-list.docx` and `brief.docx`.

## Set up once

```sh
ant auth login   # or set ANTHROPIC_API_KEY
ant apply --dry-run -v agents/clinical-placement-coordinator.md environments/clinical-placement.yaml
ant apply agents/clinical-placement-coordinator.md environments/clinical-placement.yaml
```

Keep the `claude-lock.json` it writes, then copy the two IDs out of it:

```sh
export PLACEMENT_AGENT_ID=$(jq -r '.resources["./agents/clinical-placement-coordinator.md"].id' claude-lock.json)
export PLACEMENT_ENV_ID=$(jq -r '.resources["./environments/clinical-placement.yaml"].id' claude-lock.json)
```

## Each run

In the app, open **Import & sync** and press **Export sync file**. Then:

```sh
pip install anthropic
python run_placement_pack.py comhs-sync-2026-12-07-online.json
```

The pack is saved to `placement-pack/`. Each run is capped at $15 (`PLACEMENT_BUDGET_CENTS`).

To change what the agent does, edit `agents/clinical-placement-coordinator.md` and run `ant apply` again.
