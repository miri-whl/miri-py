# MIRI-py Memory Bank

This directory contains the complete memory bank system for the MIRI-py project, designed to maintain project continuity across development sessions and provide comprehensive project intelligence.

## Structure

### Core Memory Bank Files
These files form the foundation of project knowledge and must be maintained:

- **`projectbrief.md`** - Foundation document defining scope, goals, and success criteria
- **`productContext.md`** - Why MIRI-py exists, problems solved, and user experience goals  
- **`systemPatterns.md`** - Architecture, design patterns, and component relationships
- **`techContext.md`** - Technologies, development setup, and technical constraints
- **`activeContext.md`** - Current work focus, recent changes, and next steps
- **`progress.md`** - What works, what's left to build, current status, and known issues

### Task Management System

#### `tasks/` Directory
Contains active development phases and task planning:
- **`phase-2-core-functionality.md`** - Next major development phase (Schema integration, metadata generation)
- **`phase-3-ecosystem-integration.md`** - Future phase (Documentation, CI/CD, plugins)
- **`task-template.md`** - Template for creating new task documents

#### `archive/` Directory  
Contains completed phases and historical context:
- **`phase-1-foundation.md`** - Completed foundation phase with CLI, testing, Poetry setup

## Memory Bank Hierarchy

```mermaid
flowchart TD
    PB[projectbrief.md] --> PC[productContext.md]
    PB --> SP[systemPatterns.md]
    PB --> TC[techContext.md]
    
    PC --> AC[activeContext.md]
    SP --> AC
    TC --> AC
    
    AC --> P[progress.md]
    
    T[tasks/] --> AC
    A[archive/] --> P
```

## Usage Guidelines

### For Development Sessions
1. **Start Every Session**: Read `activeContext.md` and `progress.md` first
2. **During Development**: Update `activeContext.md` with decisions and changes
3. **Complete Features**: Update `progress.md` with what's working
4. **End Sessions**: Document current state and next steps in `activeContext.md`

### For Phase Planning
1. **New Phases**: Create detailed task files in `tasks/` directory
2. **Active Work**: Track progress in phase task files
3. **Completion**: Move completed phases to `archive/` directory
4. **Templates**: Use `task-template.md` for consistent task documentation

### For Memory Bank Updates
Memory bank should be updated when:
- Discovering new project patterns or architectural decisions
- After implementing significant features or changes
- When user provides feedback that changes direction
- At the completion of major development phases
- When **update memory bank** is explicitly requested

## Current Project State

### Phase Status
- ✅ **Phase 1: Foundation** - COMPLETED (CLI, Poetry, testing, architecture)
- 🚧 **Memory Bank Setup** - IN PROGRESS (this system)
- 📋 **Phase 2: Core Functionality** - PLANNED (schemas, metadata generation)
- 📋 **Phase 3: Ecosystem Integration** - PLANNED (docs, CI/CD, plugins)

### Key Achievements
- Beautiful Rich + Click CLI with 26/26 tests passing
- Poetry-based development environment with .venv isolation
- Comprehensive testing framework with 43% coverage
- Modular architecture following MIRI Standard specifications
- Organized build system with quality tools (black, mypy, flake8)

### Next Priorities
1. JSON Schema integration for real MIRI Standard validation
2. AST-based code analysis and metadata generation
3. Project initialization templates and real functionality
4. Expand test coverage to 80%+ across all modules

## Maintenance

### File Relationships
- **projectbrief.md** shapes all other files and decisions
- **activeContext.md** should be updated most frequently
- **progress.md** tracks concrete achievements and current status
- **systemPatterns.md** documents architectural decisions and code patterns

### Quality Standards
- All files use Markdown format for consistency
- Include specific examples and code snippets where helpful
- Maintain clear section headers and consistent structure
- Update timestamps and status indicators regularly

### Integration with .cursor/rules
The memory bank works with `.cursor/rules/` files to provide:
- **Core workflow rules** in `core.mdc`
- **Memory bank system rules** in `memory-bank.mdc`  
- **Project-specific patterns** in `miri-py-patterns.mdc`

---
*This memory bank system ensures project continuity and enables effective development across sessions.*
