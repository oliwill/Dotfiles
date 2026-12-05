# defaults: 3
# budget: medium (high)
# In T3 Code read ~/.cursor/rules/pstack-models.mdc (also available at
# ~/Dotfiles/agents/cursor/rules/pstack-models.mdc). Use its nine role lines
# and exact T3 provider/model/options targets, including for cross-vendor seats.
# The following role lines apply to standalone Claude Code's native Agent tool.
feature, refactoring: opus high
bug-fix: opus high
perf-issue: opus high
hillclimb: opus high
judgment and prose: opus high
arena runners: inherit-parent, opus medium, inherit-parent
arena cross-judge pool: opus medium, inherit-parent
swarm workers: inherit-parent
interrogate reviewers: inherit-parent, opus medium, inherit-parent
