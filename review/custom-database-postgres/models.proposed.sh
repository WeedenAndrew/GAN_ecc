# Proposed by the reviewer after round 3 of run 2c7256d0b502 on spec `custom-database-postgres`.
# Nothing here is applied until a person runs:  harness/models-apply.sh <this file>
# (it checks every line, shows the change, and asks).
BUILDER_EFFORT=high   # why: behaviour failure test_expire repeated in rounds 1 and 2 (125/126 both times) on one rule; it only went green in round 3
