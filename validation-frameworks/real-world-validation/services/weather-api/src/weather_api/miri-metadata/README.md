# weather-api - MIRI Agent Integration Guide

## 🤖 **For AI Agents and Autonomous Systems**

This directory contains **MIRI Standard** metadata for the `weather-api` package,
designed specifically for AI agents to understand and integrate this Python package
autonomously.

**Package Version**: 1.0.0
**Description**:

---

## 🎯 **Quick Start Prompt for Agents**

```
I need to use the Python package 'weather-api' in my implementation.

Please:
1. Read the MIRI metadata files in this directory
2. Start with sdk-manifest.json to understand the 5 functions and
   8 classes available
3. Review the 0 usage patterns in usage-patterns.json for working
   code examples
4. Check the 0 examples in examples-index.json for detailed tutorials
5. Implement the functionality following the documented patterns

My specific requirement: [DESCRIBE YOUR TASK HERE]
```

---

## 📋 **Available Metadata Files**

This directory contains the following MIRI metadata files:

### 🔧 **Core API Documentation**
- **[`sdk-manifest.json`](./sdk-manifest.json)** - Complete API reference
  - 5 documented functions with signatures and parameters
  - 8 documented classes with methods and properties
  - Type annotations and return value descriptions
  - Error handling and exception information

### ⚡ **Usage Examples**
- **[`usage-patterns.json`](./usage-patterns.json)** - Executable code patterns
  - 0 working code examples you can copy and adapt
  - Patterns organized by complexity level (beginner → advanced)
  - Real-world usage scenarios with expected outputs

### 📚 **Learning Resources**
- **[`examples-index.json`](./examples-index.json)** - Tutorial catalog
  - 0 available examples and tutorials
  - Examples organized by difficulty and concepts covered
  - Step-by-step guides for complex implementations

---

## 🚀 **Agent Implementation Workflow**

### **Step 1: Understand the Package API**
```python
# Load the SDK manifest to understand available functionality
import json
from pathlib import Path

def load_package_api(package_name):
    try:
        package = __import__(package_name)
        base_path = Path(package.__file__).parent
        manifest_path = base_path / 'miri-metadata' / 'sdk-manifest.json'

        if manifest_path.exists():
            with open(manifest_path) as f:
                return json.load(f)
    except Exception as e:
        print(f"Could not load MIRI metadata: {e}")
    return None

# Usage
api_info = load_package_api('weather-api')
if api_info:
    print(f"Package has {len(api_info['api_index']['functions'])} functions")
    print(f"Most used functions: {api_info['quick_reference']['most_used']}")
```

### **Step 2: Find Relevant Code Patterns**
```python
def find_pattern_for_task(task_description, patterns_file='usage-patterns.json'):
    with open(patterns_file) as f:
        patterns_data = json.load(f)

    # Find patterns matching your task
    relevant_patterns = []
    for pattern in patterns_data.get('patterns', []):
        if task_description.lower() in pattern.get('description', '').lower():
            relevant_patterns.append(pattern)
        elif any(tag in task_description.lower() for tag in pattern.get('tags', [])):
            relevant_patterns.append(pattern)

    return relevant_patterns

# Usage
patterns = find_pattern_for_task("basic usage")
for pattern in patterns:
    print(f"Pattern: {pattern['name']}")
    print(f"Code: {pattern['code']}")
```

### **Step 3: Implement Following the Patterns**
```python
# Use the code from patterns as your starting point
# The patterns contain working, tested code you can adapt

import weather-api

# Example implementation based on patterns
def implement_functionality():
    # Copy relevant pattern code here
    # Adapt parameters for your specific use case
    # Follow error handling shown in patterns
    pass
```

---

## 📖 **File Format Specifications**

### **SDK Manifest Structure**
The `sdk-manifest.json` follows this structure:
```json
{
  "schema_version": "1.0",
  "package_info": {
    "name": "weather-api",
    "version": "1.0.0",
    "description": "Package description"
  },
  "api_index": {
    "functions": [/* 5 documented functions */],
    "classes": [/* 8 documented classes */],
    "constants": [/* Available constants */]
  },
  "quick_reference": {
    "most_used": [/* Most commonly used functions */],
    "entry_points": [/* Main entry functions */],
    "common_patterns": [/* Typical usage patterns */]
  },
  "error_handling": {
    "exceptions": [/* List of exceptions this package can raise */]
  }
}
```

### **Usage Patterns Structure**
The `usage-patterns.json` contains:
```json
{
  "schema_version": "1.0",
  "patterns": [
    {
      "name": "Pattern name",
      "description": "What this pattern does",
      "code": "# Working Python code you can execute",
      "complexity": "beginner|intermediate|advanced",
      "tags": ["quickstart", "basic", "example"],
      "expected_output": "What you should see when running this code"
    }
  ]
}
```

### **Examples Index Structure**
The `examples-index.json` catalogs:
```json
{
  "schema_version": "1.0",
  "examples": [
    {
      "name": "Tutorial name",
      "path": "examples/tutorial.py",
      "description": "What you'll learn",
      "difficulty": "beginner|intermediate|advanced",
      "concepts": ["list", "of", "concepts"],
      "estimated_time": "Time to complete"
    }
  ]
}
```

---

## 🔍 **Agent Usage Examples**

### **Example 1: Basic Function Call**
```python
# 1. Load API information
api_info = load_package_api('weather-api')

# 2. Find the function you need
target_function = None
for func in api_info['api_index']['functions']:
    if 'your_keyword' in func['description'].lower():
        target_function = func
        break

# 3. Use the function according to its signature
if target_function:
    print(f"Function: {target_function['name']}")
    print(f"Signature: {target_function['signature']}")
    # Implement based on signature and description
```

### **Example 2: Error Handling**
```python
# Always check error_handling section for exceptions
import weather-api

try:
    # Your implementation here
    result = weather-api.some_function()
except Exception as e:
    # Handle according to documented exceptions
    error_info = api_info['error_handling']['exceptions']
    for exc in error_info:
        if exc['name'] in str(type(e)):
            print(f"Handling {exc['name']}: {exc['handling']}")
```

---

## ✅ **Success Checklist for Agents**

Your implementation is successful when:

- [ ] You can load and parse all MIRI metadata files
- [ ] Your code follows patterns from `usage-patterns.json`
- [ ] You handle exceptions listed in `sdk-manifest.json`
- [ ] Your implementation matches function signatures in the API documentation
- [ ] Your output matches expected results from the patterns
- [ ] You've tested edge cases mentioned in the error handling section

---

## 🆘 **Troubleshooting for Agents**

### **Common Issues**

1. **Cannot find MIRI metadata**
   ```python
   # Check if package has MIRI metadata
   import package_name
   metadata_path = Path(package_name.__file__).parent / 'miri-metadata'
   if not metadata_path.exists():
       print("This package doesn't have MIRI metadata - use standard discovery")
   ```

2. **Function signature mismatch**
   - Always check the `signature` field in `sdk-manifest.json`
   - Verify parameter types and return types
   - Check for optional parameters with default values

3. **Unexpected exceptions**
   - Review `error_handling.exceptions` in the manifest
   - Implement try-catch blocks for documented exceptions
   - Check parameter validation requirements

4. **Pattern code not working**
   - Verify you have the correct package version
   - Check if you've imported all required modules
   - Ensure you're using the exact pattern code first, then adapt

---

## 📊 **Package Statistics**

- **API Surface**: 5 functions, 8 classes
- **Documentation**: Complete API reference with type annotations
- **Examples**: 0 usage patterns, 0 tutorials
- **Error Handling**: Comprehensive exception documentation
- **Schema Version**: 1.0 (current MIRI standard)

---

## 🔗 **Additional Resources**

- **Package Homepage**: [Add if available in package_info]
- **MIRI Standard**: [https://github.com/miri-standard/miri-standard](https://github.com/miri-standard/miri-standard)
- **MIRI-py Tools**: [https://github.com/miri-standard/miri-py](https://github.com/miri-standard/miri-py)

---

**Generated by MIRI-py**: This file was automatically generated from the package
source code using MIRI metadata generation tools. The metadata is designed specifically
for AI agents and autonomous systems to understand and integrate this Python package
effectively.

*Last updated: Generated with package analysis*
