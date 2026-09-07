# Skills, partitioned by role

```
skills/
  generator/       loaded by the generator's harness only
  discriminator/   loaded by the discriminator's harness only
  shared/          loaded by both — see the bar below
```

A skill is *context*. Putting one where both sides read it is the same act as
merging the two instruction files, just less obvious, so the partition is not
housekeeping — it is the same wall one layer down.

## The bar for `shared/`

A skill may live here only if it would be safe to hand to **either** role with
no edit. In practice that means it describes a mechanic, not a job: file
formats, output conventions, how to read a spec.

If it names a role, describes a handoff, explains why a rule exists in terms of
the other side, or would let a reader infer which model is on the other end —
it is not shared. Documents that must describe both roles belong to the
harness, where no agent reads them. See `harness/preflight.md`, which is there
for exactly that reason.

## The partition is not a wall by itself

**Two mechanisms, and only one of them is enforcement.**

The manifest controls what is *auto-loaded*: `.claude-plugin/plugin.json`
points at `discriminator/` and `shared/`, never at `generator/`. That governs
context, and nothing else.

It does not govern *reach*. An agent holding `Read` can open any path not
denied to it, and a directory name has never stopped anything. So
`policy/scopes.json` denies each role read access to the other's subtree.

Directory layout that looks isolated but is only a loading convention is this
project's recurring bug in miniature: a layer reporting a guarantee it never
made. The deny rules are what make it true.
