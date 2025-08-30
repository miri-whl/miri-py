# Project Brief: MIRI-py

## Overview
MIRI-py is a comprehensive CLI toolkit and Python library that validates Python packages against the MIRI Standard and generates agent-friendly metadata. It serves as the reference implementation for the MIRI Standard's Python ecosystem.

## Core Mission
Enable Python developers to create packages that are optimized for autonomous agent consumption through:
- **Validation**: Comprehensive compliance checking against MIRI Standard specifications
- **Generation**: Automated creation of structured metadata from source code
- **Tooling**: Beautiful CLI interface with Rich formatting and comprehensive developer experience

## Key Problems Solved

### 1. Agent-Friendly Package Discovery
- Current Python packages lack structured metadata for agent consumption
- No standardized way to describe SDK capabilities, usage patterns, or migration paths
- Agents struggle to understand package functionality and integration points

### 2. Developer Experience Gap
- Manual metadata creation is error-prone and time-consuming  
- No validation tools to ensure MIRI Standard compliance
- Lack of tooling to bootstrap MIRI-compliant projects

### 3. Ecosystem Fragmentation
- No reference implementation for MIRI Standard in Python
- Inconsistent approaches to agent-friendly packaging
- Missing development workflows for MIRI adoption

## Success Criteria

### Phase 1: Foundation (✅ COMPLETED)
- [x] Complete CLI implementation with Rich/Click
- [x] Poetry-based development environment
- [x] Comprehensive testing framework (43% coverage)
- [x] Modular architecture following MIRI specifications
- [x] Beautiful developer experience with formatted output

### Phase 2: Core Functionality (🚧 IN PROGRESS)
- [ ] JSON Schema validation system
- [ ] Metadata generation from AST analysis
- [ ] Project initialization templates
- [ ] Real-world validation testing

### Phase 3: Ecosystem Integration (📋 PLANNED)
- [ ] CI/CD integration examples
- [ ] Documentation generation
- [ ] Plugin architecture
- [ ] Community adoption tools

## Technical Scope

### In Scope
- CLI tools for MIRI Standard operations
- Python package validation and metadata generation
- Developer tooling and templates
- Integration with existing Python packaging ecosystem
- Comprehensive testing and quality assurance

### Out of Scope
- Multi-language MIRI implementations (separate projects)
- Package hosting or distribution
- Runtime agent integration (handled by consuming agents)
- MIRI Standard specification itself (maintained separately)

## Key Stakeholders
- **Python Developers**: Primary users creating agent-friendly packages
- **AI/Agent Developers**: Consumers of MIRI-compliant packages  
- **MIRI Standard Committee**: Specification maintainers
- **Open Source Community**: Contributors and adopters

## Success Metrics
- Adoption rate by Python package maintainers
- Quality of generated metadata (agent feedback)
- Developer satisfaction with tooling experience
- Contribution to MIRI Standard ecosystem growth

---
*This document serves as the foundation for all other memory bank files and project decisions.*
