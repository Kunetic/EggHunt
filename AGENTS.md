# Development Guidelines

## Commits and branches
- Keep commits focused and atomic.
- Use an imperative, capitalized commit subject with no trailing period.
- Inspect staged changes before committing.
- Do not add AI co-author or attribution lines.
- Prefer follow-up commits over amending commits while addressing review feedback.

# ----------------
# PROJECT SPECIFIC
# ----------------

# PROJECT STRUCTURE
- policies/: trained policies.
- scripts/: executable entry points.
- automatedtests/: automated tests named test_<topic>.py.

# ----------------
# PROJECT AGNOSTIC
# ----------------

# ADDITIONAL RULES AND GUIDELINES
Carefully read these additional .md files, and follow the instructions in them:
- .agents/ARCHITECTURE.md
- .agents/CODE.md
- .agents/FORMATTING.md
- .agents/RESPONSES.md
- .agents/WORKFLOW.md (includes the planning workflow)
- .agents/ROBOT-CONTROLLERS.md
