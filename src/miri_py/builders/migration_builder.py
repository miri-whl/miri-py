"""
Migration guide builder for MIRI Standard

Builds migration-guide.json files for version changes.
"""

from datetime import datetime
from typing import Dict, List, Any, Optional


class MigrationBuilder:
    """Build migration guides for version changes."""
    
    def __init__(self):
        """Initialize migration builder."""
        pass
    
    def build_migration_guide(
        self,
        from_version: str,
        to_version: str,
        changes: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Build complete migration guide.
        
        Args:
            from_version: Source version
            to_version: Target version
            changes: Dictionary of changes (breaking, new, deprecated)
            
        Returns:
            Complete migration guide
        """
        migration_guide = {
            "$schema": "https://miri-standard.org/schemas/migration-guide-v1.json",
            "from_version": from_version,
            "to_version": to_version,
            "migration_type": self._determine_migration_type(from_version, to_version),
            "generated_at": datetime.now().isoformat(),
            "summary": self._build_summary(changes),
            "breaking_changes": changes.get("breaking_changes", []),
            "new_features": changes.get("new_features", []),
            "deprecations": changes.get("deprecations", []),
            "compatibility": changes.get("compatibility", {})
        }
        
        return migration_guide
    
    def _determine_migration_type(self, from_version: str, to_version: str) -> str:
        """Determine migration type based on version numbers."""
        try:
            from_parts = from_version.split(".")
            to_parts = to_version.split(".")
            
            from_major = int(from_parts[0]) if from_parts else 0
            to_major = int(to_parts[0]) if to_parts else 0
            
            from_minor = int(from_parts[1]) if len(from_parts) > 1 else 0
            to_minor = int(to_parts[1]) if len(to_parts) > 1 else 0
            
            if to_major > from_major:
                return "major"
            elif to_minor > from_minor:
                return "minor"
            else:
                return "patch"
                
        except (ValueError, IndexError):
            return "unknown"
    
    def _build_summary(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Build summary section."""
        breaking_count = len(changes.get("breaking_changes", []))
        new_count = len(changes.get("new_features", []))
        deprecated_count = len(changes.get("deprecations", []))
        
        # Estimate migration time based on changes
        base_time = 15  # Base 15 minutes
        time_per_breaking = 10  # 10 minutes per breaking change
        time_per_feature = 5   # 5 minutes per new feature
        time_per_deprecation = 3  # 3 minutes per deprecation
        
        total_time = (base_time + 
                     (breaking_count * time_per_breaking) + 
                     (new_count * time_per_feature) + 
                     (deprecated_count * time_per_deprecation))
        
        return {
            "breaking_changes": breaking_count,
            "new_features": new_count,
            "deprecations": deprecated_count,
            "estimated_migration_time": f"{total_time} minutes"
        }
