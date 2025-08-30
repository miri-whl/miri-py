"""
Usage patterns builder for MIRI Standard

Builds usage-patterns.json files from extracted code patterns.
"""

from datetime import datetime
from typing import Dict, List, Any, Optional


class PatternsBuilder:
    """Build usage patterns from extracted code patterns."""
    
    def __init__(self):
        """Initialize patterns builder."""
        pass
    
    def build_patterns(
        self,
        patterns: List[Dict[str, Any]],
        include_complexity: bool = True
    ) -> Dict[str, Any]:
        """Build complete usage patterns document.
        
        Args:
            patterns: List of extracted patterns
            include_complexity: Include complexity analysis
            
        Returns:
            Complete usage patterns document
        """
        usage_patterns = {
            "$schema": "https://miri-standard.org/schemas/usage-patterns-v1.json",
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "patterns": patterns,
            "categories": self._build_categories(patterns),
            "learning_paths": self._build_learning_paths(patterns)
        }
        
        return usage_patterns
    
    def _build_categories(self, patterns: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Build categories from patterns."""
        categories = {}
        
        # Group patterns by category
        for pattern in patterns:
            category = pattern.get("category", "general")
            
            if category not in categories:
                categories[category] = {
                    "name": category.replace("_", " ").title(),
                    "description": f"Patterns for {category.replace('_', ' ')} operations",
                    "patterns": []
                }
            
            categories[category]["patterns"].append(pattern["id"])
        
        # Add default categories if none found
        if not categories:
            categories["getting_started"] = {
                "name": "Getting Started",
                "description": "Essential patterns for new users",
                "patterns": [p["id"] for p in patterns if p.get("complexity") == "beginner"]
            }
            
            categories["advanced"] = {
                "name": "Advanced Usage",
                "description": "Complex workflows and patterns",
                "patterns": [p["id"] for p in patterns if p.get("complexity") == "advanced"]
            }
        
        return categories
    
    def _build_learning_paths(self, patterns: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Build learning paths from patterns."""
        learning_paths = {}
        
        # Group patterns by complexity
        beginner_patterns = [p for p in patterns if p.get("complexity") == "beginner"]
        intermediate_patterns = [p for p in patterns if p.get("complexity") == "intermediate"]
        advanced_patterns = [p for p in patterns if p.get("complexity") == "advanced"]
        
        # Create beginner path
        if beginner_patterns:
            learning_paths["beginner"] = {
                "name": "Beginner Path",
                "description": "Essential patterns for getting started",
                "patterns": [p["id"] for p in beginner_patterns],
                "estimated_total_time": self._calculate_total_time(beginner_patterns)
            }
        
        # Create complete path
        all_patterns = beginner_patterns + intermediate_patterns + advanced_patterns
        if all_patterns:
            learning_paths["complete"] = {
                "name": "Complete Guide",
                "description": "Full progression from basics to advanced usage",
                "patterns": [p["id"] for p in all_patterns],
                "estimated_total_time": self._calculate_total_time(all_patterns)
            }
        
        # Create production path (intermediate + advanced)
        production_patterns = intermediate_patterns + advanced_patterns
        if production_patterns:
            learning_paths["production"] = {
                "name": "Production Ready",
                "description": "Patterns for production deployment",
                "patterns": [p["id"] for p in production_patterns],
                "estimated_total_time": self._calculate_total_time(production_patterns)
            }
        
        return learning_paths
    
    def _calculate_total_time(self, patterns: List[Dict[str, Any]]) -> str:
        """Calculate total estimated time for a set of patterns."""
        total_minutes = 0
        
        for pattern in patterns:
            time_str = pattern.get("estimated_time", "5 minutes")
            
            # Extract minutes from time string
            if "minute" in time_str:
                try:
                    # Extract number before "minute"
                    import re
                    match = re.search(r'(\d+)', time_str)
                    if match:
                        total_minutes += int(match.group(1))
                    else:
                        total_minutes += 5  # Default
                except:
                    total_minutes += 5  # Default
            else:
                total_minutes += 5  # Default
        
        if total_minutes < 60:
            return f"{total_minutes} minutes"
        else:
            hours = total_minutes // 60
            minutes = total_minutes % 60
            if minutes == 0:
                return f"{hours} hour{'s' if hours > 1 else ''}"
            else:
                return f"{hours} hour{'s' if hours > 1 else ''} {minutes} minutes"
