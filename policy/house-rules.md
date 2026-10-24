HOUSE RULES — apply to every agent writing code in this project.

Infrastructure from code. The spec's "## Resources" section lists every piece
of infrastructure the code may use — a database, topic, scheduled job, file
storage, cache, secret or endpoint — or says "none".
- Each listed resource exists only as a declaration in the code, made with the
  syntax below, exactly once, under the name the spec gives.
- Nothing else may create, connect to, or stand in for infrastructure: no
  infrastructure files, no direct database or cloud connections, no
  in-memory substitute for a listed resource.
- Declare nothing the section does not list. "none" means none.
This is checked mechanically after the build.
