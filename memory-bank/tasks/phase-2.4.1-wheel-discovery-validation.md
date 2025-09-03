# Phase 2.4.1: Wheel Discovery & Dual Analysis System

**Status**: ✅ COMPLETE
**Priority**: HIGH
**Dependencies**: Phase 2.4 (MIRI Linter) ✅ COMPLETE

## 🎯 **Objective**
Implement intelligent wheel discovery for installed packages and create a **3-tier analysis system** that can validate:
1. **🔧 Wheel Files** - External tool validation + MIRI wheel compliance
2. **📦 Installed Packages** - Agent readiness + MIRI compliance validation
3. **🗂️ Installation Metadata** - .dist-info integrity + installation quality

This gives users complete analysis coverage and clear RED FLAG detection for problematic installations.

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

### **Step 3: 3-Tier Analysis Pipeline**
- [ ] Refactor existing validators to support 3-tier mode (wheel + package + dist-info)
- [ ] Create TripleAnalysisResult model with separate scores for each tier
- [ ] Add Installation Metadata Validator for .dist-info analysis
- [ ] Add MIRI Wheel Compliance Validator for wheel MIRI files
- [ ] Implement wheel cleanup logic with override option
- [ ] Add progress indicators for multi-step analysis

### **Step 4: Enhanced 3-Tier Reporting**
- [ ] Create separate sections for wheel/package/dist-info results
- [ ] Add wheel discovery status reporting with full file paths
- [ ] Show analysis scope clearly (🏆 COMPLETE / ✅ AGENT READY / 🚨 RED FLAG)
- [ ] Display wheel location and dist-info path for user inspection
- [ ] Implement RED FLAG warnings for missing .dist-info
- [ ] Add installation quality scoring and insights
- [ ] Show MIRI compliance comparison between wheel and installed package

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

## 🔄 **3-Tier Analysis Flow Matrix**

### **Analysis Artifacts Available**
1. **🏆 Best Case**: `.whl` + `site-package` + `.dist-info` → **Complete Analysis**
2. **✅ Good Case**: `site-package` + `.dist-info` → **Agent + Installation Validation**
3. **🚨 RED FLAG**: `site-package` only (no `.dist-info`) → **Basic + Installation Warning**

| Input Type | Wheel Mode | Wheel Found | Dist-Info | Analysis Performed |
|------------|------------|-------------|-----------|-------------------|
| `.whl` file | any | ✅ Direct | ✅ Yes | **🏆 COMPLETE**: Wheel tools + Agent readiness + Installation |
| `.whl` file | any | ✅ Direct | ❌ None | **Wheel + Basic**: External tools + basic package structure |
| Installed pkg | `auto` | ✅ Local | ✅ Yes | **🏆 COMPLETE**: Wheel tools + Agent readiness + Installation |
| Installed pkg | `auto` | ✅ Local | ❌ Missing | **Wheel + 🚨 RED FLAG**: External tools + installation warning |
| Installed pkg | `auto` | ❌ None | ✅ Yes | **✅ AGENT READY**: Agent validation + Installation metadata |
| Installed pkg | `auto` | ❌ None | ❌ Missing | **🚨 RED FLAG**: Basic package + serious installation issues |
| Installed pkg | `download` | ✅ Downloaded | ✅ Yes | **🏆 COMPLETE**: All validations (downloaded wheel) |
| Installed pkg | `download` | ❌ Failed | ✅ Yes | **✅ AGENT READY**: Agent validation + download error note |
| Installed pkg | `skip` | N/A | ✅ Yes | **✅ AGENT READY**: Agent-focused validation only |
| Installed pkg | `skip` | N/A | ❌ Missing | **🚨 RED FLAG**: Basic package + installation issues |
| Installed pkg | `required` | ❌ Failed | Any | **❌ ERROR**: Fail validation (wheel required but unavailable) |

## 📊 **Reporting Structure**

### **🏆 Complete Analysis Report Format** (Wheel + Package + Dist-Info)
```
╭─────────────────────── MIRI Package Analysis ────────────────────────╮
│ 📦 Package: click v8.1.8                                              │
│ 🔍 Analysis Scope: 🏆 COMPLETE (Wheel + Package + Installation)       │
│ 🎯 Wheel Source: Found in pip cache                                   │
│ 📁 Wheel Path: ~/.cache/pip/wheels/click-8.1.8-py3-none-any.whl      │
│ 🗂️  Dist-Info: .venv/lib/python3.13/site-packages/click-8.1.8.dist-info │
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
│                                                                        │
│ 📋 MIRI Wheel Compliance:                                              │
│ ❌ Missing sdk-manifest.json in wheel                                  │
│ ❌ Missing usage-patterns.json in wheel                                │
│ ✅ Proper wheel metadata structure                                     │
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

╭─────────────────────── 🗂️  Installation Metadata ────────────────────╮
│ ✅ Score: 95.8/100                                                     │
│                                                                        │
│ 📋 Installation Quality:                                               │
│ ✅ .dist-info directory present                                        │
│ ✅ METADATA file complete                                              │
│ ✅ RECORD file intact (347 files tracked)                             │
│ ✅ WHEEL file valid                                                    │
│ ✅ Installed via: pip 24.2                                            │
╰────────────────────────────────────────────────────────────────────────╯

💡 Key Insights:
• Wheel is well-formed and properly installed
• Installation metadata is excellent (no corruption detected)
• Package lacks MIRI compliance in both wheel and installed forms
• Consider adding sdk-manifest.json for better AI agent support
```

### **✅ Agent Ready Report Format** (Package + Dist-Info, No Wheel)
```
╭─────────────────────── MIRI Package Analysis ────────────────────────╮
│ 📦 Package: click v8.1.8                                              │
│ 🔍 Analysis Scope: ✅ AGENT READY (Package + Installation)            │
│ ⚠️  Wheel not found (use --download-wheel for complete analysis)      │
│ 🗂️  Dist-Info: .venv/lib/python3.13/site-packages/click-8.1.8.dist-info │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 📦 Installed Package Analysis ────────────────╮
│ ✅ Score: 45.1/100                                                     │
│                                                                        │
│ 🤖 Agent Readiness Focus:                                              │
│ ❌ Missing MIRI metadata files                                         │
│ ✅ Clear package structure                                             │
│ ⚠️  Documentation could be improved                                    │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 🗂️  Installation Metadata ────────────────────╮
│ ✅ Score: 95.8/100                                                     │
│                                                                        │
│ 📋 Installation Quality:                                               │
│ ✅ .dist-info directory present                                        │
│ ✅ METADATA file complete                                              │
│ ✅ RECORD file intact (347 files tracked)                             │
│ ✅ Installed via: pip 24.2                                            │
╰────────────────────────────────────────────────────────────────────────╯

💡 For complete analysis including wheel validation:
  miri lint .venv/lib/python3.13/site-packages/click --download-wheel
```

### **🚨 RED FLAG Report Format** (Package Only, No Dist-Info)
```
╭─────────────────────── MIRI Package Analysis ────────────────────────╮
│ 📦 Package: suspicious_package v???                                   │
│ 🔍 Analysis Scope: 🚨 RED FLAG (Package Only)                         │
│ 🚨 CRITICAL: .dist-info directory MISSING                             │
│ ⚠️  Wheel not found                                                    │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 🚨 Installation Issues ───────────────────────╮
│ ❌ Score: 15.0/100                                                     │
│                                                                        │
│ 🚨 Critical Problems:                                                  │
│ ❌ No .dist-info directory found                                       │
│ ❌ Cannot determine package version                                    │
│ ❌ Cannot verify installation integrity                                │
│ ❌ No installation tracking (RECORD missing)                          │
│ ⚠️  Manual installation suspected                                      │
╰────────────────────────────────────────────────────────────────────────╯

╭─────────────────────── 📦 Basic Package Analysis ────────────────────╮
│ ⚠️  Score: 25.0/100                                                    │
│                                                                        │
│ 🔍 Limited Analysis Possible:                                          │
│ ✅ Package directory exists                                            │
│ ⚠️  Cannot validate MIRI compliance                                    │
│ ⚠️  Cannot assess agent readiness                                      │
│ ❌ Installation method unknown                                         │
╰────────────────────────────────────────────────────────────────────────╯

🚨 URGENT: This package appears to be improperly installed!
• Reinstall using: pip install --force-reinstall package_name
• Or contact package maintainer if issue persists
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
- [ ] Display full wheel file paths when found for user inspection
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
