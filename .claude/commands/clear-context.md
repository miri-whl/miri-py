# Clear Context Command

## Purpose
Reset the current conversation context while maintaining essential project knowledge.

## When to Use
Use this command when:
- Switching between different tasks/features
- Context has become cluttered or confusing
- Starting a new work session
- After completing a major task
- When conversation history is too long

## Behavior

### What Gets Cleared
- ✅ Conversation history and chat messages
- ✅ Temporary context from previous interactions
- ✅ Unrelated file references

### What Gets Preserved
- ✅ Project structure and architecture knowledge
- ✅ Current branch name and recent changes
- ✅ Active phase plans (from `memory-bank/tasks/`)
- ✅ Recent errors/issues encountered
- ✅ Engineering standards (from `.cursor/rules/`)
- ✅ Current working directory and file state

### After Clearing
Provide a summary of:
1. **Current State:**
   - Current branch name
   - Recent commits (last 3-5)
   - Modified files (if any)
   - Active phase plans

2. **Project Context:**
   - Key project structure
   - Current development focus
   - Recent changes summary

3. **Next Steps:**
   - Suggested actions based on current state
   - Available commands for current context

## Process

### Step 1: Save Current Context Summary
Before clearing, capture:
- Current task/feature being worked on
- Recent file changes
- Any active issues or blockers
- Current phase plan status

### Step 2: Clear Conversation History
Reset the conversation while preserving:
- Project knowledge from `.cursor/rules/`
- Memory bank information
- Current git state
- File system state

### Step 3: Provide Fresh Start Summary
Display:
```
🔄 Context Cleared

📋 Current State:
- Branch: feature/example-branch
- Recent commits: 3 commits ahead of main
- Modified files: 2 files
- Active phase plan: memory-bank/tasks/phase-4.0/README.md

🎯 Project Context:
- miri-py v0.2.0
- Phase 4.0 standards alignment in progress
- Integration tests passing

💡 Suggested Next Steps:
- Review recent changes: git diff main..HEAD
- Continue the active phase plan
- Run tests: make test-integration
```

## Examples

### Example 1: Switching Tasks
```
User: /clear-context
Assistant: [Clears context, provides summary]
User: Now I want to work on the linter scoring engine
Assistant: [Provides linter scoring context]
```

### Example 2: After Long Session
```
User: /clear-context
Assistant: [Clears context, shows current state]
User: What should I work on next?
Assistant: [Suggests next steps based on phase plan]
```

## Related Commands


## Notes

- This command does NOT affect:
  - Git repository state
  - File system
  - Project configuration
  - Memory bank files
- Use this to maintain focus, not to forget important context
- Essential project knowledge remains available

---

**End of Clear Context Command**
