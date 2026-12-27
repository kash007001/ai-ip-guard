# Codex Adapter Snippet (`AGENTS.md`)

Paste the block below into your workspace `AGENTS.md` (or install `skills/ai-ip-guard` into `~/.codex/skills/`):

```markdown
## AI IP Guard (`/ai-ip-guard`)
When asked to configure anti-IP-leak / risk-control protection:
1. Read `skills/ai-ip-guard/SKILL.md`.
2. Run read-only detection first: `python3 scripts/ai-ip-guard-ctl.py detect && python3 scripts/ai-ip-guard-ctl.py permissions`.
3. Never print or persist subscription URLs, node passwords, UUIDs, or airport tokens.
4. Use Mainland China mirrors (`mirrors` / `install-plan`) and ask confirmation before installing anything.
5. Use `configure` (backup + auto-rollback) and finish with `doctor`.
```
