# Phase 2.4.1: Wheel Discovery & Dual Analysis System

**Status**: 📋 PLANNED
**Priority**: HIGH
**Dependencies**: Phase 2.4 (MIRI Linter) ✅ COMPLETE

## 🎯 **Objective**
Implement intelligent wheel discovery for installed packages and create a dual analysis system that can validate both wheel files and installed packages, giving users complete control over the analysis scope.

## 📊 **Current State Analysis**
- **Current Limitation**: Can only analyze wheel files OR installed packages, not both
- **Missing Capability**: No wheel discovery for installed packages
- **User Confusion**: Users don't know when external tools will run
- **Incomplete Analysis**: Missing wheel metadata when analyzing installed packages

## 🏗️ **Architecture: Dual Analysis Pipeline**

### **Core Components**

#### **1. Wheel Discovery Engine**
```python
class WheelDiscoveryEngine:
    """Finds wheel files for installed packages"""

    def find_wheel_for_package(self, package_path: Path) -> Optional[Path]:
        # 1. Check pip cache
        # 2. Check dist-info installation records
        # 3. Check common wheel locations
        # 4. Return None if not found

    def download_wheel_for_package(self, package_name: str, version: str) -> Path:
        # Download wheel from PyPI using pip download
```

#### **2. Analysis Mode Controller**
```python
class AnalysisController:
    """Controls what gets analyzed based on user options and availability"""

    def determine_analysis_plan(self, input_path: Path, options: AnalysisOptions) -> AnalysisPlan:
        # Returns plan for what to analyze (wheel, installed, both)
```

#### **3. Dual Validator Pipeline**
```python
class DualValidator:
    """Runs validation on both wheel and installed package when available"""

    def validate_wheel_and_installed(self, wheel_path: Path, installed_path: Path) -> DualValidationResult
    def validate_wheel_only(self, wheel_path: Path) -> WheelValidationResult
    def validate_installed_only(self, installed_path: Path) -> InstalledValidationResult
```

## 🚀 **Implementation Plan**

### **Step 1: Wheel Discovery Investigation**
- [ ] Research pip cache structure and locations
- [ ] Analyze `.dist-info` directory contents for wheel tracking
- [ ] Test wheel discovery across different installation methods
- [ ] Implement `WheelDiscoveryEngine` with multiple discovery strategies

### **Step 2: CLI Interface Enhancement**
- [ ] Add new command-line options (see Options Table below)
- [ ] Implement analysis mode selection logic
- [ ] Add validation and error handling for option combinations
- [ ] Update help text and documentation

### **Step 3: Dual Analysis Pipeline**
- [ ] Refactor existing validators to support dual mode
- [ ] Create combined result models
- [ ] Implement wheel cleanup logic with override option
- [ ] Add progress indicators for multi-step analysis

### **Step 4: Enhanced Reporting**
- [ ] Create separate sections for wheel vs installed results
- [ ] Add wheel discovery status reporting
- [ ] Show analysis scope clearly to users
- [ ] Implement comparison insights when both are available

### **Step 5: Integration & Testing**
- [ ] Update Makefile targets to use new options
- [ ] Add comprehensive test coverage
- [ ] Update documentation and help text
- [ ] Performance testing with large package sets

## 📋 **CLI Options Table**

| Option | Short | Description | Default | Behavior |
|--------|-------|-------------|---------|----------|
| `--wheel-mode=MODE` | `-w MODE` | Wheel discovery mode | `auto` | `auto`, `skip`, `download`, `required` |
| `--installed-only` | `-i` | Skip wheel analysis entirely | `false` | Only analyze installed package |
| `--download-wheel` | `-d` | Download wheel if not found | `false` | Force download from PyPI |
| `--keep-wheel` | `-k` | Keep downloaded wheels | `false` | Don't delete after analysis |
| `--wheel-cache-dir=DIR` | | Custom wheel cache directory | `~/.cache/miri-wheels` | Where to store wheels |
| `--no-external-tools` | | Skip external tool validation | `false` | Skip twine, pyroma, etc. |

### **Wheel Mode Options**
- `auto` (default): Try to find wheel, fallback to installed-only if not found
- `skip`: Never look for wheels, installed-only analysis
- `download`: Always download wheel from PyPI if not found locally
- `required`: Fail if wheel cannot be found or downloaded

## 🔄 **Analysis Flow Matrix**

| Input Type | Wheel Mode | Wheel Found | Download | Analysis Performed |
|------------|------------|-------------|----------|-------------------|
| `.whl` file | any | ✅ Direct | N/A | **Wheel**: External tools + structure<br/>**Extracted**: MIRI validation |
| Installed pkg | `auto` | ✅ Local | No | **Both**: Wheel tools + Installed MIRI |
| Installed pkg | `auto` | ❌ None | No | **Installed only**: Agent-focused validation |
| Installed pkg | `download` | ❌ None | ✅ Yes | **Both**: Downloaded wheel + Installed |
| Installed pkg | `skip` | N/A | No | **Installed only**: Agent-focused validation |
| Installed pkg | `required` | ❌ None | ✅ Try | **Error** if download fails |

## 📊 **Reporting Structure**

### **Dual Analysis Report Format**
```
╭─────────────────────── MIRI Package Analysis ────────────────────────╮
│ 📦 Package: click v8.1.8                                              │
│ 🔍 Analysis Scope: Wheel + Installed Package                          │
│ 🎯 Wheel Source: Found in pip cache                                   │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 🔧 Wheel File Analysis ───────────────────────╮
│ ✅ Score: 85.2/100                                                     │
│                                                                        │
│ 🔧 External Tool Results:                                              │
│ 🔍 ✅ check-wheel-contents                                             │
│ 📦 ✅ twine check                                                      │
│ 🔎 ❌ pydistcheck                                                      │
│   • Missing changelog file                                             │
│ ⭐ ✅ pyroma (8/10)                                                    │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 📦 Installed Package Analysis ────────────────╮
│ ✅ Score: 45.1/100                                                     │
│                                                                        │
│ 🤖 Agent Readiness:                                                    │
│ ❌ Missing sdk-manifest.json                                           │
│ ❌ Missing usage-patterns.json                                         │
│ ✅ Good import structure                                               │
│ ⚠️  Limited docstring coverage                                         │
╰────────────────────────────────────────────────────────────────────────╯

💡 Key Insights:
• Wheel is well-formed but installed package lacks MIRI metadata
• Consider adding sdk-manifest.json for better AI agent support
• Package has good PyPI compliance but poor agent discoverability
```

### **Installed-Only Report Format**
```
╭─────────────────────── MIRI Package Analysis ────────────────────────╮
│ 📦 Package: click v8.1.8                                              │
│ 🔍 Analysis Scope: Installed Package Only                             │
│ ⚠️  Wheel not found (use --download-wheel for complete analysis)      │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 📦 Installed Package Analysis ────────────────╮
│ ✅ Score: 45.1/100                                                     │
│                                                                        │
│ 🤖 Agent Readiness Focus:                                              │
│ ❌ Missing MIRI metadata files                                         │
│ ✅ Clear package structure                                             │
│ ⚠️  Documentation could be improved                                    │
╰────────────────────────────────────────────────────────────────────────╯

💡 For complete analysis including wheel validation:
  miri lint .venv/lib/python3.13/site-packages/click --download-wheel
```

## 🎯 **Success Criteria**

### **Functional Requirements**
- [ ] Can discover wheels for 80%+ of common installed packages
- [ ] Downloads work for packages available on PyPI
- [ ] Dual analysis provides meaningful comparison insights
- [ ] CLI options work in all documented combinations
- [ ] Wheel cleanup works reliably with override option

### **User Experience Requirements**
- [ ] Clear reporting of what analysis was performed
- [ ] Helpful suggestions when wheels aren't found
- [ ] Fast fallback to installed-only when appropriate
- [ ] No confusing error messages about missing tools

### **Performance Requirements**
- [ ] Wheel discovery adds <2 seconds per package
- [ ] Batch analysis handles 50+ packages efficiently
- [ ] Memory usage stays reasonable with large packages
- [ ] Cleanup prevents disk space accumulation

## 📚 **Documentation Updates Needed**

### **Make Help Integration**
```bash
make miri-lint-help  # Add new options to help output
```

### **CLI Help Enhancement**
```bash
miri lint --help  # Update with all new options and examples
```

### **Project Documentation**
- [ ] Add wheel discovery explanation to docs/
- [ ] Create analysis mode comparison guide
- [ ] Add troubleshooting section for wheel issues
- [ ] Update API documentation for new classes

## 🔗 **Integration Points**

### **Makefile Targets**
- Update `miri-lint-package` to use new options
- Add `miri-lint-package-full` for wheel+installed analysis
- Add `miri-lint-package-wheel-only` for wheel-focused analysis

### **Existing Code Integration**
- Enhance `StandardWHLValidator` for dual mode
- Update `MIRIComplianceValidator` for installed package focus
- Modify CLI reporting functions for new format

### **Future Phases**
- Phase 2.5: Batch analysis optimization using wheel discovery
- Phase 3.1: Package recommendation system using dual analysis data
- Phase 3.2: CI/CD integration with configurable analysis modes

---

**Next Steps**: Begin with Step 1 (Wheel Discovery Investigation) to understand the technical feasibility and implementation approach for finding wheels associated with installed packages.
