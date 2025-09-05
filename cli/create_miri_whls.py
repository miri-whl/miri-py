#!/usr/bin/env python3
"""Tool to create MIRI-enhanced WHL files from standard WHLs."""

import sys
import zipfile
import tempfile
import shutil
import json
from pathlib import Path
from typing import Dict, Any

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

try:
    from src.miri_py.core.generator import MetadataGenerator
    from src.miri_py.core.models import PackageInfo
except ImportError as e:
    print(f"❌ Error importing MIRI modules: {e}")
    print("Make sure you're running from the miri-py root directory")
    sys.exit(1)


class MiriWhlEnhancer:
    """Enhance standard WHL files with MIRI metadata."""
    
    def __init__(self):
        """Initialize the enhancer."""
        self.generator = MetadataGenerator()
    
    def enhance_whl(self, input_whl: Path, output_dir: Path) -> Path:
        """Enhance a WHL file with MIRI metadata.
        
        Args:
            input_whl: Path to the standard WHL file
            output_dir: Directory to save the enhanced WHL
            
        Returns:
            Path to the enhanced WHL file
        """
        print(f"🔮 Enhancing WHL: {input_whl.name}")
        
        # Create temporary directories
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            extract_dir = temp_path / "extracted"
            miri_dir = temp_path / "miri"
            
            # Extract the original WHL
            print("  📦 Extracting original WHL...")
            self._extract_whl(input_whl, extract_dir)
            
            # Generate MIRI metadata
            print("  🧠 Generating MIRI metadata...")
            package_info = self._extract_package_info(extract_dir)
            miri_metadata = self._generate_miri_metadata(extract_dir, package_info, miri_dir)
            
            # Add MIRI metadata to WHL structure
            print("  ⚡ Adding metadata to WHL...")
            self._add_miri_metadata_to_whl(extract_dir, miri_metadata)
            
            # Create enhanced WHL
            print("  📦 Creating enhanced WHL...")
            enhanced_whl = self._create_enhanced_whl(extract_dir, input_whl, output_dir)
            
            print(f"  ✅ Enhanced WHL created: {enhanced_whl.name}")
            return enhanced_whl
    
    def _extract_whl(self, whl_path: Path, extract_dir: Path) -> None:
        """Extract WHL file to directory."""
        extract_dir.mkdir(parents=True, exist_ok=True)
        
        with zipfile.ZipFile(whl_path, 'r') as zip_file:
            zip_file.extractall(extract_dir)
    
    def _extract_package_info(self, extract_dir: Path) -> PackageInfo:
        """Extract package information from WHL contents."""
        
        # Look for METADATA file in .dist-info directory
        dist_info_dirs = list(extract_dir.glob("*.dist-info"))
        if dist_info_dirs:
            metadata_file = dist_info_dirs[0] / "METADATA"
            if metadata_file.exists():
                return self._parse_metadata_file(metadata_file)
        
        # Fallback: create basic package info
        package_name = extract_dir.name
        if dist_info_dirs:
            package_name = dist_info_dirs[0].name.split("-")[0]
        
        return PackageInfo(
            name=package_name,
            version="1.0.0",
            description=f"Generated package info for {package_name}",
            author="Unknown",
            license="Unknown"
        )
    
    def _parse_metadata_file(self, metadata_file: Path) -> PackageInfo:
        """Parse METADATA file to extract package information."""
        
        metadata = {}
        content = metadata_file.read_text(encoding='utf-8')
        
        for line in content.split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip()
                value = value.strip()
                metadata[key] = value
        
        return PackageInfo(
            name=metadata.get("Name", "unknown"),
            version=metadata.get("Version", "1.0.0"),
            description=metadata.get("Summary", ""),
            author=metadata.get("Author", ""),
            license=metadata.get("License", "")
        )
    
    def _generate_miri_metadata(
        self, 
        package_dir: Path, 
        package_info: PackageInfo, 
        output_dir: Path
    ) -> Dict[str, Any]:
        """Generate MIRI metadata for the package."""
        
        output_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Use the MIRI generator to create metadata
            result = self.generator.generate_metadata(
                package_dir=package_dir,
                package_info=package_info,
                output_dir=output_dir
            )
            
            metadata_files = {}
            
            # Read generated metadata files
            for file_name in ["sdk-manifest.json", "usage-patterns.json", "examples-index.json"]:
                file_path = output_dir / file_name
                if file_path.exists():
                    with open(file_path, 'r') as f:
                        metadata_files[file_name] = json.load(f)
                else:
                    # Create minimal metadata if generation failed
                    metadata_files[file_name] = self._create_minimal_metadata(file_name, package_info)
            
            return metadata_files
            
        except Exception as e:
            print(f"  ⚠️  Metadata generation failed: {e}")
            print("  📝 Creating minimal MIRI metadata...")
            
            # Create minimal metadata as fallback
            return {
                "sdk-manifest.json": self._create_minimal_metadata("sdk-manifest.json", package_info),
                "usage-patterns.json": self._create_minimal_metadata("usage-patterns.json", package_info),
                "examples-index.json": self._create_minimal_metadata("examples-index.json", package_info)
            }
    
    def _create_minimal_metadata(self, file_name: str, package_info: PackageInfo) -> Dict[str, Any]:
        """Create minimal MIRI metadata."""
        
        if file_name == "sdk-manifest.json":
            return {
                "name": package_info.name,
                "version": package_info.version,
                "description": package_info.description,
                "api_surface": {
                    "classes": {},
                    "functions": {},
                    "modules": []
                },
                "capabilities": [],
                "dependencies": []
            }
        
        elif file_name == "usage-patterns.json":
            return {
                "patterns": [
                    {
                        "name": "basic_usage",
                        "description": f"Basic usage pattern for {package_info.name}",
                        "code_example": f"# Import {package_info.name}\n# Use the package functionality",
                        "use_case": "General usage",
                        "complexity": "beginner"
                    }
                ]
            }
        
        elif file_name == "examples-index.json":
            return {
                "examples": [
                    {
                        "name": "basic_example",
                        "description": f"Basic example for {package_info.name}",
                        "file_path": "examples/basic.py",
                        "tags": ["basic", "getting-started"]
                    }
                ]
            }
        
        return {}
    
    def _add_miri_metadata_to_whl(self, extract_dir: Path, miri_metadata: Dict[str, Any]) -> None:
        """Add MIRI metadata to the WHL structure."""
        
        # Find .dist-info directory
        dist_info_dirs = list(extract_dir.glob("*.dist-info"))
        if not dist_info_dirs:
            print("  ⚠️  No .dist-info directory found, creating one...")
            # Create a basic .dist-info directory
            package_name = "unknown"
            dist_info_dir = extract_dir / f"{package_name}-1.0.0.dist-info"
            dist_info_dir.mkdir(exist_ok=True)
        else:
            dist_info_dir = dist_info_dirs[0]
        
        # Create MIRI metadata directory within .dist-info
        miri_metadata_dir = dist_info_dir / "miri-metadata"
        miri_metadata_dir.mkdir(exist_ok=True)
        
        # Write MIRI metadata files
        for file_name, metadata in miri_metadata.items():
            metadata_file = miri_metadata_dir / file_name
            with open(metadata_file, 'w') as f:
                json.dump(metadata, f, indent=2)
        
        print(f"  📁 MIRI metadata added to: {miri_metadata_dir}")
    
    def _create_enhanced_whl(self, extract_dir: Path, original_whl: Path, output_dir: Path) -> Path:
        """Create the enhanced WHL file."""
        
        # Create output filename with "miri" identifier
        original_name = original_whl.stem
        if "-py3-none-any" in original_name:
            enhanced_name = original_name.replace("-py3-none-any", "-miri-py3-none-any")
        else:
            enhanced_name = f"{original_name}-miri"
        
        enhanced_whl = output_dir / f"{enhanced_name}.whl"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create ZIP file
        with zipfile.ZipFile(enhanced_whl, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for file_path in extract_dir.rglob('*'):
                if file_path.is_file():
                    arc_name = file_path.relative_to(extract_dir)
                    zip_file.write(file_path, arc_name)
        
        return enhanced_whl


def main():
    """Main function to enhance WHLs with MIRI metadata."""
    
    print("🔮 MIRI WHL Enhancer")
    print("===================")
    
    # Set up paths
    standard_whls_dir = Path("test-packages/standard-whls")
    miri_whls_dir = Path("test-packages/miri-enhanced-whls")
    
    if not standard_whls_dir.exists():
        print("❌ No standard WHLs directory found")
        print("Run 'make agent-copy-whls' first")
        return
    
    # Find standard WHL files
    whl_files = list(standard_whls_dir.glob("*.whl"))
    if not whl_files:
        print("❌ No WHL files found in test-packages/standard-whls/")
        print("Run 'make agent-copy-whls' first")
        return
    
    print(f"📦 Found {len(whl_files)} WHL files to enhance")
    
    # Create enhancer
    enhancer = MiriWhlEnhancer()
    
    # Enhance each WHL
    enhanced_count = 0
    for whl_file in whl_files:
        try:
            enhanced_whl = enhancer.enhance_whl(whl_file, miri_whls_dir)
            enhanced_count += 1
        except Exception as e:
            print(f"❌ Failed to enhance {whl_file.name}: {e}")
    
    print(f"\n✅ Enhanced {enhanced_count}/{len(whl_files)} WHL files")
    print(f"📁 MIRI-enhanced WHLs saved to: {miri_whls_dir}")


if __name__ == "__main__":
    main()
