# smart-elevator

## Agent skills

### Issue tracker

GitHub Issues on ofeq-dev/smart-elevator, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Local model

Delegate tickets that need no judgement to the local model (qwen3.5 9b via OpenCode): Claude writes the failing tests, qwen makes them green. See `docs/agents/local-model.md`. Standing rules for any coding agent are in `AGENTS.md`.
