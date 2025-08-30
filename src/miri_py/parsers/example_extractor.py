"""
Example extractor for MIRI Standard

Extracts usage patterns and examples from Python code files.
"""

import ast
import re
from pathlib import Path
from typing import Dict, List, Any, Optional


class ExampleExtractor:
    """Extract usage patterns from example files and tests."""
    
    def __init__(self):
        """Initialize example extractor."""
        pass
    
    def extract_from_directory(
        self, 
        directory: Path, 
        include_complexity: bool = True
    ) -> List[Dict[str, Any]]:
        """Extract patterns from all Python files in a directory.
        
        Args:
            directory: Directory containing example files
            include_complexity: Include complexity analysis
            
        Returns:
            List of extracted patterns
        """
        patterns = []
        
        for py_file in directory.rglob("*.py"):
            if py_file.name == "__init__.py":
                continue
            
            try:
                file_patterns = self.extract_from_file(py_file, include_complexity)
                patterns.extend(file_patterns)
            except Exception as e:
                print(f"Warning: Could not extract from {py_file}: {e}")
        
        return patterns
    
    def extract_from_file(
        self, 
        file_path: Path, 
        include_complexity: bool = True
    ) -> List[Dict[str, Any]]:
        """Extract patterns from a single Python file.
        
        Args:
            file_path: Path to Python file
            include_complexity: Include complexity analysis
            
        Returns:
            List of extracted patterns
        """
        try:
            content = file_path.read_text(encoding='utf-8')
            
            # Parse AST to get structure
            tree = ast.parse(content)
            docstring = ast.get_docstring(tree)
            
            # Extract metadata from docstring
            metadata = self._extract_metadata_from_docstring(docstring)
            
            # Generate pattern ID from file path
            pattern_id = self._generate_pattern_id(file_path)
            
            # Extract code sections
            code_sections = self._extract_code_sections(content)
            
            pattern = {
                "id": pattern_id,
                "name": metadata.get("name", file_path.stem.replace("_", " ").title()),
                "description": metadata.get("description", ""),
                "complexity": metadata.get("complexity", "unknown"),
                "category": metadata.get("category", "general"),
                "tags": metadata.get("tags", []),
                "code": content,
                "explanation": {
                    "steps": self._extract_steps(content, docstring),
                    "key_points": metadata.get("key_points", [])
                },
                "variations": [],
                "related_patterns": metadata.get("related_patterns", []),
                "prerequisites": metadata.get("prerequisites", []),
                "estimated_time": metadata.get("estimated_time", "unknown")
            }
            
            if include_complexity:
                pattern["complexity_analysis"] = self._analyze_code_complexity(tree)
            
            return [pattern]
            
        except Exception as e:
            print(f"Error extracting from {file_path}: {e}")
            return []
    
    def extract_from_tests(
        self, 
        tests_dir: Path, 
        include_complexity: bool = True
    ) -> List[Dict[str, Any]]:
        """Extract patterns from test files.
        
        Args:
            tests_dir: Directory containing test files
            include_complexity: Include complexity analysis
            
        Returns:
            List of extracted test patterns
        """
        patterns = []
        
        for test_file in tests_dir.rglob("test_*.py"):
            try:
                test_patterns = self._extract_test_patterns(test_file, include_complexity)
                patterns.extend(test_patterns)
            except Exception as e:
                print(f"Warning: Could not extract from test {test_file}: {e}")
        
        return patterns
    
    def _extract_metadata_from_docstring(self, docstring: str) -> Dict[str, Any]:
        """Extract metadata from file docstring."""
        metadata = {}
        
        if not docstring:
            return metadata
        
        lines = docstring.split('\n')
        
        # Extract title/name (first line)
        if lines:
            metadata["name"] = lines[0].strip()
        
        # Extract description (lines before metadata)
        description_lines = []
        metadata_started = False
        
        for line in lines[1:]:
            line = line.strip()
            
            if line.startswith("Complexity:"):
                metadata["complexity"] = line.split(":", 1)[1].strip().lower()
                metadata_started = True
            elif line.startswith("Category:"):
                metadata["category"] = line.split(":", 1)[1].strip().lower()
                metadata_started = True
            elif line.startswith("Tags:"):
                tags_str = line.split(":", 1)[1].strip()
                metadata["tags"] = [t.strip() for t in tags_str.split(",")]
                metadata_started = True
            elif line.startswith("Estimated time:"):
                metadata["estimated_time"] = line.split(":", 1)[1].strip()
                metadata_started = True
            elif line.startswith("Prerequisites:"):
                prereq_str = line.split(":", 1)[1].strip()
                if prereq_str.lower() != "none":
                    metadata["prerequisites"] = [p.strip() for p in prereq_str.split(",")]
                metadata_started = True
            elif line.startswith("Related patterns:"):
                related_str = line.split(":", 1)[1].strip()
                metadata["related_patterns"] = [p.strip() for p in related_str.split(",")]
                metadata_started = True
            elif not metadata_started and line:
                description_lines.append(line)
        
        if description_lines:
            metadata["description"] = " ".join(description_lines)
        
        return metadata
    
    def _generate_pattern_id(self, file_path: Path) -> str:
        """Generate a pattern ID from file path."""
        # Convert file path to snake_case ID
        name = file_path.stem
        # Remove common prefixes/suffixes
        name = re.sub(r'^(example_|test_)', '', name)
        name = re.sub(r'(_example|_test)$', '', name)
        return name
    
    def _extract_code_sections(self, content: str) -> List[Dict[str, str]]:
        """Extract distinct code sections from file."""
        # This is a simplified implementation
        # In a full version, this would identify logical code blocks
        return [{"name": "main", "code": content}]
    
    def _extract_steps(self, content: str, docstring: str) -> List[str]:
        """Extract step-by-step explanation from code and docstring."""
        steps = []
        
        # Look for numbered comments in code
        step_pattern = r'#\s*(\d+)\.?\s*(.+)'
        
        for line in content.split('\n'):
            match = re.match(step_pattern, line.strip())
            if match:
                step_num, step_desc = match.groups()
                steps.append(f"{step_num}. {step_desc}")
        
        # If no numbered steps found, extract from docstring
        if not steps and docstring:
            lines = docstring.split('\n')
            in_steps = False
            
            for line in lines:
                line = line.strip()
                if line.lower().startswith("steps:"):
                    in_steps = True
                    continue
                elif in_steps and line.startswith("-"):
                    steps.append(line[1:].strip())
                elif in_steps and line and not line.startswith(" "):
                    break
        
        return steps
    
    def _analyze_code_complexity(self, tree: ast.AST) -> Dict[str, Any]:
        """Analyze code complexity."""
        complexity = {
            "cyclomatic_complexity": 1,  # Base complexity
            "cognitive_complexity": 0,
            "lines_of_code": 0,
            "function_count": 0,
            "class_count": 0
        }
        
        for node in ast.walk(tree):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.Try)):
                complexity["cyclomatic_complexity"] += 1
                complexity["cognitive_complexity"] += 1
            elif isinstance(node, ast.FunctionDef):
                complexity["function_count"] += 1
            elif isinstance(node, ast.ClassDef):
                complexity["class_count"] += 1
        
        return complexity
    
    def _extract_test_patterns(
        self, 
        test_file: Path, 
        include_complexity: bool
    ) -> List[Dict[str, Any]]:
        """Extract patterns from a test file."""
        # Simplified test pattern extraction
        # In a full implementation, this would analyze test methods
        # and extract usage patterns from them
        
        try:
            content = test_file.read_text(encoding='utf-8')
            tree = ast.parse(content)
            
            patterns = []
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    # Extract test as a usage pattern
                    pattern_id = f"test_{node.name[5:]}"  # Remove 'test_' prefix
                    
                    pattern = {
                        "id": pattern_id,
                        "name": f"Test: {node.name[5:].replace('_', ' ').title()}",
                        "description": ast.get_docstring(node) or f"Test pattern for {node.name[5:]}",
                        "complexity": "intermediate",
                        "category": "testing",
                        "tags": ["test", "validation"],
                        "code": ast.get_source_segment(content, node) or "",
                        "explanation": {
                            "steps": ["Setup test data", "Execute function", "Assert results"],
                            "key_points": ["Test validation", "Error handling"]
                        },
                        "source_file": str(test_file),
                        "estimated_time": "5 minutes"
                    }
                    
                    patterns.append(pattern)
            
            return patterns
            
        except Exception as e:
            print(f"Error extracting test patterns from {test_file}: {e}")
            return []
