# Refactoring Discipline Skill

Guidelines for the alfred-core extraction refactor. Reference this before making changes.

## Core Principles

### 1. Parallel Structure First
- Build new abstractions alongside old code
- Never break existing functionality during extraction
- Old code continues working until new code is proven

### 2. Phase Gates
- Tests must pass before moving to next phase
- No skipping verification steps
- If tests fail, fix before proceeding

### 3. Deprecation Over Deletion
- Add deprecation aliases for moved constants
- Old imports should warn, not break
- Only delete after full migration is verified

## Refactoring Checklist

Before each change:
- [ ] Read the existing code thoroughly
- [ ] Understand all callers/consumers
- [ ] Write test for current behavior if missing
- [ ] Make smallest possible change
- [ ] Run tests after each atomic change

After each change:
- [ ] Verify no behavior change (unless intentional)
- [ ] Update any affected imports
- [ ] Check for duplicate definitions
- [ ] Run `pytest` to verify nothing broke

## Common Pitfalls

### 1. Breaking Circular Imports
When extracting to new modules:
- Watch for circular import chains
- Use TYPE_CHECKING imports for type hints
- Consider interface modules for breaking cycles

### 2. Losing Context in Abstractions
- Preserve semantic meaning in method names
- Don't over-abstract on first pass
- Kitchen-specific behavior should remain explicit

### 3. Copy-Paste Drift
- When duplicating code temporarily, track all copies
- Use TODO comments with ticket references
- Set deadline for consolidation

### 4. Test Coverage Gaps
- Extraction can orphan test coverage
- Verify tests exercise the new code paths
- Add integration tests for cross-module boundaries

### 5. Documentation Staleness
- Update docstrings when moving code
- Keep CLAUDE.md constraints in sync
- Update architecture docs for significant changes

## Documentation Discipline

### When Moving Code
1. Update the source file's docstring/comments
2. Add deprecation notice if leaving stub
3. Update any architecture docs that reference it
4. Add entry to migration changelog if public API

### When Adding Abstractions
1. Document the protocol/interface contract
2. Explain why this abstraction exists
3. Provide example implementation
4. Note any invariants that must be preserved

## Unit Test Strategy

### For Extracted Core Code
- Use StubDomainConfig (minimal implementation)
- Mock database with in-memory store
- Test protocol compliance, not kitchen specifics

### For Domain-Specific Code
- Use KITCHEN_DOMAIN config
- Test against real fixtures
- Verify integration with core

### Test Naming Convention
```
test_{component}_{behavior}_{scenario}
test_id_registry_translates_uuid_to_ref
test_workflow_routes_to_correct_subdomain
```

## Red Flags

Stop and reassess if you see:
- More than 3 files changing in one commit
- Test failures you don't understand
- Circular import errors
- "This would be easier if we just..."
- Urge to refactor adjacent code

## Recovery Patterns

If something breaks:
1. `git stash` current work
2. Verify main branch works
3. Identify smallest breaking change
4. Fix that one thing
5. Re-apply other changes incrementally

## Archive: Core/Kitchen Extraction (Feb 2026)

Completed extraction notes preserved for reference. See `docs/architecture/core-domain-architecture.md` for the resulting two-package design.

**Extraction items — ALL COMPLETE (Phase 6, 2026-02-15):**
1. ~~`db/__init__.py` shim~~ — removed (D3)
2. ~~`config.py` shim~~ — removed (D2)
3. ~~`parent_recipe_id` edge case~~ — moved to `get_fk_field_aliases()` (K1)
4. ~~`pyproject.toml` split~~ — core deps + `[kitchen]`/`[fpl]` extras (P1)

`grep -r "alfred_kitchen" src/alfred/` returns zero results.
