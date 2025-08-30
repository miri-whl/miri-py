"""
AST parser for MIRI Standard

Parses Python source code using AST to extract API signatures and metadata.
"""

import ast
from pathlib import Path
from typing import Dict, List, Any, Optional


class MiriASTParser:
    """Parse Python source code for MIRI metadata extraction."""
    
    def __init__(self):
        """Initialize AST parser."""
        pass
    
    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """Analyze a Python file using AST.
        
        Args:
            file_path: Path to Python file
            
        Returns:
            Analysis results with classes, functions, etc.
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            
            analysis = {
                "classes": {},
                "functions": {},
                "imports": [],
                "docstring": ast.get_docstring(tree)
            }
            
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    class_info = self._analyze_class(node)
                    analysis["classes"][node.name] = class_info
                
                elif isinstance(node, ast.FunctionDef):
                    if not node.name.startswith("_"):  # Skip private functions
                        func_info = self._analyze_function(node)
                        analysis["functions"][node.name] = func_info
                
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    import_info = self._analyze_import(node)
                    analysis["imports"].append(import_info)
            
            return analysis
            
        except Exception as e:
            return {
                "error": str(e),
                "classes": {},
                "functions": {},
                "imports": []
            }
    
    def _analyze_class(self, node: ast.ClassDef) -> Dict[str, Any]:
        """Analyze a class AST node."""
        class_info = {
            "name": node.name,
            "docstring": ast.get_docstring(node),
            "methods": {},
            "bases": [self._get_name(base) for base in node.bases],
            "decorators": [self._get_name(dec) for dec in node.decorator_list]
        }
        
        # Analyze methods
        for item in node.body:
            if isinstance(item, ast.FunctionDef):
                method_info = self._analyze_function(item)
                class_info["methods"][item.name] = method_info
        
        return class_info
    
    def _analyze_function(self, node: ast.FunctionDef) -> Dict[str, Any]:
        """Analyze a function AST node."""
        func_info = {
            "name": node.name,
            "docstring": ast.get_docstring(node),
            "parameters": [],
            "return_type": None,
            "decorators": [self._get_name(dec) for dec in node.decorator_list]
        }
        
        # Analyze parameters
        for arg in node.args.args:
            param_info = {
                "name": arg.arg,
                "type": self._get_type_annotation(arg.annotation) if arg.annotation else None
            }
            func_info["parameters"].append(param_info)
        
        # Get return type annotation
        if node.returns:
            func_info["return_type"] = self._get_type_annotation(node.returns)
        
        return func_info
    
    def _analyze_import(self, node: ast.Import | ast.ImportFrom) -> Dict[str, Any]:
        """Analyze an import statement."""
        if isinstance(node, ast.Import):
            return {
                "type": "import",
                "names": [alias.name for alias in node.names]
            }
        else:  # ast.ImportFrom
            return {
                "type": "from_import",
                "module": node.module,
                "names": [alias.name for alias in node.names],
                "level": node.level
            }
    
    def _get_name(self, node: ast.AST) -> str:
        """Get name from AST node."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Constant):
            return str(node.value)
        else:
            return str(node.__class__.__name__)
    
    def _get_type_annotation(self, node: ast.AST) -> str:
        """Get type annotation as string."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Subscript):
            value = self._get_name(node.value)
            slice_val = self._get_name(node.slice)
            return f"{value}[{slice_val}]"
        elif isinstance(node, ast.Constant):
            return str(node.value)
        else:
            return "Any"
