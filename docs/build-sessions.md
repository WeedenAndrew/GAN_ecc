# Build sessions and the scope guard

*(Moved from the README on 2026-11-24.)*

The scope guard (`scripts/scope-guard.js`, `policy/scopes.json`, loaded by
`.claude/settings.json`) governs the round loop's own agents: the generator,
verifier, grader and reviewer. A build session that Andrew starts himself to
change the harness is not one of them. He starts it in
`C:\Users\andre\Desktop\projects`, outside GAN_ecc, where the guard is not
loaded. Such a session never sets `GAN_ROLE`, and never edits `policy/`,
`scripts/scope-guard*.js`, `.claude/` or `hooks/`. Andrew checks every commit
it makes (`git show --stat`) for those paths before it is pushed.
