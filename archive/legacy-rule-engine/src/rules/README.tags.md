# Rule Tags Documentation

This document defines common tags used for categorizing and filtering validation rules in the MIRI linter system.

## Overview

Tags provide flexible categorization of rules beyond the primary category system. They enable:
- Fine-grained rule filtering
- Cross-category grouping
- Context-specific rule sets
- Progressive validation strategies

## Common Tag Categories

### PEP-Related Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `pep427` | PEP 427 Wheel Format | Wheel filename, structure validation |
| `pep566` | PEP 566 Distribution Metadata | Required fields, metadata format |
| `pep518` | PEP 518 Build System | pyproject.toml build requirements |
| `pep621` | PEP 621 Project Metadata | pyproject.toml project section |
| `pep508` | PEP 508 Dependency Specification | Dependency format validation |

### Quality Level Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `required` | Essential for basic functionality | Required metadata, import structure |
| `recommended` | Best practices and quality | README quality, CHANGELOG presence |
| `optional` | Nice-to-have improvements | Additional documentation, examples |
| `compliance` | Standards compliance | PEP adherence, format validation |

### Content Type Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `metadata` | Package metadata validation | METADATA file, field validation |
| `structure` | File and directory organization | Package hierarchy, file presence |
| `format` | File format compliance | JSON syntax, TOML structure |
| `content` | Content quality and completeness | README length, documentation depth |

### MIRI-Specific Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `miri-compliance` | MIRI Standard adherence | Manifest presence, API documentation |
| `agent-ready` | AI agent discoverability | Usage patterns, example availability |
| `discoverability` | Package findability | API surface documentation |
| `integration` | Integration guidance | Migration guides, compatibility info |

### Validation Context Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `build-time` | Validation during build | Build system configuration |
| `install-time` | Validation during installation | Package integrity, dependencies |
| `runtime` | Validation for runtime use | Import checks, API availability |
| `development` | Development environment checks | Test presence, development tools |

### External Tool Tags
| Tag | Description | Example Rules |
|-----|-------------|---------------|
| `twine-compatible` | Can be validated by twine | Distribution metadata, format |
| `pyroma-compatible` | Can be validated by pyroma | Source distribution quality |
| `external-tool` | Requires external validation | Security scans, format checks |

## Usage Examples

### Filtering by Tags
```python
from miri_py.linter.rules.registry import RuleRegistry

registry = RuleRegistry()

# Get all PEP 427 related rules
pep427_rules = registry.filter_rules(
    tags=["pep427"],
    enabled_only=True
)

# Get required rules only
essential_rules = registry.filter_rules(
    tags=["required", "compliance"],
    enabled_only=True
)

# Get MIRI-specific rules
miri_rules = registry.filter_rules(
    tags=["miri-compliance", "agent-ready"],
    enabled_only=True
)
```

### Progressive Validation Strategy
```python
# Level 1: Essential compliance
level1_tags = ["required", "compliance"]

# Level 2: Quality and best practices
level2_tags = ["required", "compliance", "recommended"]

# Level 3: Full MIRI compliance
level3_tags = ["required", "compliance", "recommended", "miri-compliance"]

# Level 4: Agent readiness
level4_tags = ["required", "compliance", "recommended", "miri-compliance", "agent-ready"]
```

### Context-Specific Validation
```python
# Build-time validation
build_rules = registry.filter_rules(
    tags=["build-time", "compliance"],
    applies_to=["source"],
    enabled_only=True
)

# Runtime validation for agents
runtime_rules = registry.filter_rules(
    tags=["runtime", "agent-ready", "discoverability"],
    applies_to=["installed", "dist_info"],
    enabled_only=True
)
```

## Tag Naming Conventions

### Format Guidelines
- Use lowercase with hyphens: `agent-ready`, `miri-compliance`
- Be descriptive but concise: `recommended` not `recommended-practice`
- Group related tags with common prefixes: `pep427`, `pep566`, `pep518`

### Tag Hierarchy
```
pep-standard/
├── pep427 (wheel format)
├── pep566 (metadata)
├── pep518 (build system)
└── pep621 (project metadata)

quality-level/
├── required
├── recommended
├── optional
└── compliance

miri-standard/
├── miri-compliance
├── agent-ready
├── discoverability
└── integration

validation-context/
├── build-time
├── install-time
├── runtime
└── development
```

## Rule Definition Examples

### PEP Compliance Rule
```json
{
  "code": "PEP427-001",
  "name": "Wheel Filename Format",
  "category": "wheel",
  "tags": ["pep427", "required", "compliance", "format"],
  "applies_to": ["wheel"]
}
```

### MIRI Compliance Rule
```json
{
  "code": "MIRI-001",
  "name": "SDK Manifest Presence",
  "category": "miri_metadata",
  "tags": ["miri-compliance", "required", "agent-ready"],
  "applies_to": ["installed", "wheel"]
}
```

### Quality Recommendation Rule
```json
{
  "code": "DOC-001",
  "name": "README Quality",
  "category": "documentation",
  "tags": ["recommended", "content", "quality"],
  "applies_to": ["wheel", "source", "installed"]
}
```

## Best Practices

### Tag Selection Guidelines
1. **Be Specific**: Use precise tags that clearly indicate purpose
2. **Be Consistent**: Follow established naming patterns
3. **Be Minimal**: Don't over-tag; 3-5 tags per rule is usually sufficient
4. **Be Hierarchical**: Use tag families for related concepts

### Tag Maintenance
- Review tags regularly for consistency
- Consolidate similar tags to avoid confusion
- Document tag meanings clearly
- Remove unused or obsolete tags

### Performance Considerations
- Tag filtering is efficient for rule selection
- Combine with category filtering for best performance
- Cache tag-based rule sets for repeated use
- Consider tag indexing for large rule sets

## Integration with Validation Profiles

Tags work seamlessly with validation profiles:

```json
{
  "name": "Essential Compliance Profile",
  "tags": ["required", "compliance"],
  "categories": ["metadata", "files", "wheel"],
  "applies_to": ["wheel", "installed"]
}
```

This allows for flexible, maintainable rule organization that can adapt to different validation contexts and requirements.
