#!/bin/bash

# Development Environment Setup Script for MIRI-py
# Sets up a fresh checkout of miri-py for development

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

# Helper functions
print_header() {
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}🚀 $1${NC}"
    echo -e "${BLUE}========================================${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

print_miri_logo() {
    echo -e "${GREEN}"
    cat << 'EOF'
    ███╗   ███╗██╗██████╗ ██╗      ██████╗ ██╗   ██╗
    ████╗ ████║██║██╔══██╗██║      ██╔══██╗╚██╗ ██╔╝
    ██╔████╔██║██║██████╔╝██║█████╗██████╔╝ ╚████╔╝
    ██║╚██╔╝██║██║██╔══██╗██║╚════╝██╔═══╝   ╚██╔╝
    ██║ ╚═╝ ██║██║██║  ██║██║      ██║        ██║
    ╚═╝     ╚═╝╚═╝╚═╝  ╚═╝╚═╝      ╚═╝        ╚═╝
EOF
    echo -e "${NC}"
    echo -e "${PURPLE}MIRI-PY - Python Implementation Tools - Development Setup${NC}"
    echo ""
}

# Check if we're in the project root
check_project_root() {
    if [[ ! -f "pyproject.toml" ]] || [[ ! -f "Makefile" ]] || [[ ! -d "src/miri_py" ]]; then
        print_error "This script must be run from the project root directory"
        print_error "Expected files: pyproject.toml, Makefile, src/miri_py/"
        exit 1
    fi
}

# Check if setup was already completed
check_existing_setup() {
    print_header "Checking Existing Setup"

    local setup_complete=true
    local existing_components=()
    local missing_components=()

    # Check virtual environment
    if [[ -d ".venv" ]] && [[ -f ".venv/bin/python" ]]; then
        local venv_python_version=$(.venv/bin/python --version 2>&1 | awk '{print $2}')
        existing_components+=("Virtual environment (Python $venv_python_version)")
    else
        missing_components+=("Virtual environment")
        setup_complete=false
    fi

    # Check if dependencies are installed
    if [[ -d ".venv" ]] && poetry run python -c "import miri_py" &> /dev/null; then
        existing_components+=("Python dependencies")
    else
        missing_components+=("Python dependencies")
        setup_complete=false
    fi

    # Check git hooks
    if [[ -f ".git/hooks/pre-commit" ]]; then
        existing_components+=("Git hooks")
    else
        missing_components+=("Git hooks")
        setup_complete=false
    fi

    # Check if CLI is working
    if [[ -d ".venv" ]] && poetry run miri --version &> /dev/null; then
        existing_components+=("MIRI CLI")
    else
        missing_components+=("MIRI CLI")
        setup_complete=false
    fi

    # Report findings
    if [[ ${#existing_components[@]} -gt 0 ]]; then
        print_success "Found existing setup components:"
        for component in "${existing_components[@]}"; do
            echo "  ✓ $component"
        done
    fi

    if [[ ${#missing_components[@]} -gt 0 ]]; then
        print_warning "Missing setup components:"
        for component in "${missing_components[@]}"; do
            echo "  ✗ $component"
        done
    fi

    if [[ $setup_complete == true ]]; then
        print_success "Development environment appears to be fully set up!"
        echo ""

        if [[ $FORCE_SETUP == true ]]; then
            print_info "Force flag detected - continuing with full setup anyway..."
        else
            print_info "If you want to re-run setup anyway, you can:"
            echo "  1. Use the force flag: ./scripts/setup/setup_dev_environment.sh --force"
            echo "  2. Remove .venv directory: rm -rf .venv && make setup"
            echo ""
            print_info "Or run individual commands:"
            echo "  poetry install                    # Reinstall dependencies"
            echo "  poetry run pre-commit install     # Reinstall git hooks"
            echo "  make qa-dashboard                 # Check code quality"
            echo ""
            # `make setup` and CI have no terminal, so this prompt used to
            # read EOF, fail, and trip `set -e` before the clean exit two
            # lines below — reporting "Error 1" immediately after printing
            # that the environment is fully set up. A target that succeeds
            # and then claims to have failed teaches people to ignore it.
            if [[ ! -t 0 ]]; then
                print_info "Nothing to do — the environment is already configured."
                print_info "Use 'make setup-force' to re-run setup anyway."
                exit 0
            fi

            REPLY=""
            read -p "Continue with full setup anyway? (y/N): " -n 1 -r || true
            echo
            if [[ ! $REPLY =~ ^[Yy]$ ]]; then
                print_info "Setup cancelled. Your environment is already configured."
                print_info "Use 'make setup-force' or add '--force' flag to force re-setup."
                exit 0
            fi
            print_info "Continuing with full setup..."
        fi
    fi
}

# Check required dependencies
check_dependencies() {
    print_header "Checking System Dependencies"

    local missing_deps=()
    local all_deps_ok=true

    echo ""

    # Check Python version
    print_info "Checking Python..."
    if command -v python3 &> /dev/null; then
        local python_version=$(python3 --version 2>&1 | awk '{print $2}')
        local major=$(echo $python_version | cut -d. -f1)
        local minor=$(echo $python_version | cut -d. -f2)

        if [[ $major -eq 3 ]] && [[ $minor -ge 8 ]]; then
            print_success "Python $python_version found"
        else
            print_error "Python 3.8+ required, found $python_version"
            missing_deps+=("python3.8+")
            all_deps_ok=false
        fi
    else
        print_error "Python 3 not found in PATH"
        missing_deps+=("python3.8+")
        all_deps_ok=false
    fi

    # Check Poetry
    print_info "Checking Poetry..."
    if command -v poetry &> /dev/null; then
        local poetry_version=$(poetry --version 2>&1 | awk '{print $3}')
        print_success "Poetry $poetry_version found"

        # Check Poetry configuration
        print_info "Checking Poetry configuration..."
        if poetry config virtualenvs.in-project true &> /dev/null; then
            print_success "Poetry configured to use .venv in project"
        else
            print_info "Configuring Poetry to use .venv in project..."
            poetry config virtualenvs.in-project true
        fi
    else
        print_error "Poetry not found in PATH"
        missing_deps+=("poetry")
        all_deps_ok=false
    fi

    # Check Git
    print_info "Checking Git..."
    if command -v git &> /dev/null; then
        local git_version=$(git --version 2>&1 | awk '{print $3}')
        print_success "Git $git_version found"
    else
        print_error "Git not found in PATH"
        missing_deps+=("git")
        all_deps_ok=false
    fi

    echo ""

    if [[ $all_deps_ok == false ]]; then
        print_error "❌ SETUP CANNOT CONTINUE - Missing required dependencies!"
        echo ""
        print_error "The following dependencies are missing:"
        for dep in "${missing_deps[@]}"; do
            echo "  ❌ $dep"
        done
        echo ""
        print_info "📋 INSTALLATION INSTRUCTIONS:"
        echo ""

        for dep in "${missing_deps[@]}"; do
            case $dep in
                "python3.8+")
                    print_info "🐍 Install Python 3.8+:"
                    echo "  • macOS (Homebrew): brew install python@3.11"
                    echo "  • macOS (Official): https://www.python.org/downloads/"
                    echo "  • Ubuntu/Debian: sudo apt update && sudo apt install python3.11"
                    echo "  • Windows: https://www.python.org/downloads/"
                    echo ""
                    ;;
                "poetry")
                    print_info "📦 Install Poetry:"
                    echo "  • Official installer: curl -sSL https://install.python-poetry.org | python3 -"
                    echo "  • Homebrew: brew install poetry"
                    echo "  • pip: pip install poetry"
                    echo "  • More options: https://python-poetry.org/docs/#installation"
                    echo ""
                    ;;
                "git")
                    print_info "🔧 Install Git:"
                    echo "  • macOS (Homebrew): brew install git"
                    echo "  • Ubuntu/Debian: sudo apt install git"
                    echo "  • Windows: https://git-scm.com/download/win"
                    echo ""
                    ;;
            esac
        done

        print_error "Please install the missing dependencies and run this script again."
        print_info "After installing, restart your terminal or run: source ~/.bashrc (or ~/.zshrc)"
        exit 1
    fi

    print_success "✅ All system dependencies found and ready!"
}

# Setup virtual environment with Poetry
setup_venv() {
    print_header "Setting Up Virtual Environment"

    # Remove existing .venv if it exists and force is enabled
    if [[ -d ".venv" ]] && [[ $FORCE_SETUP == true ]]; then
        print_warning "Existing .venv found, removing due to --force flag..."
        rm -rf .venv
    fi

    print_info "Creating virtual environment with Poetry..."
    poetry env use python3

    print_info "Installing Python dependencies..."
    poetry install

    print_success "Virtual environment created and dependencies installed"

    # Verify virtual environment
    local venv_python=$(.venv/bin/python --version 2>&1)
    print_success "Virtual environment Python: $venv_python"

    # Verify MIRI CLI is working
    print_info "Testing MIRI CLI..."
    if poetry run miri --version &> /dev/null; then
        print_success "MIRI CLI is working correctly"
    else
        print_warning "MIRI CLI test failed, but installation may still be correct"
    fi
}

# Setup git hooks
setup_git_hooks() {
    print_header "Setting Up Git Hooks"

    # Check if we're in a git repository
    if [[ ! -d ".git" ]]; then
        print_warning "Not a git repository, skipping git hooks setup"
        return
    fi

    # Check if pre-commit config exists
    if [[ ! -f ".pre-commit-config.yaml" ]]; then
        print_info "Creating basic .pre-commit-config.yaml..."
        cat > .pre-commit-config.yaml << 'EOF'
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.4.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
  - repo: https://github.com/psf/black
    rev: 23.3.0
    hooks:
      - id: black
        language_version: python3
  - repo: https://github.com/pycqa/isort
    rev: 5.12.0
    hooks:
      - id: isort
        args: ["--profile", "black"]
  - repo: https://github.com/charliermarsh/ruff-pre-commit
    rev: v0.0.270
    hooks:
      - id: ruff
        args: [--fix, --exit-non-zero-on-fix]
EOF
        print_success "Created .pre-commit-config.yaml"
    fi

    print_info "Installing pre-commit hooks..."
    poetry run pre-commit install

    print_success "Git hooks installed"

    # Optionally run pre-commit on all files to verify setup
    print_info "Testing pre-commit hooks (this may take a moment)..."
    if poetry run pre-commit run --all-files > /dev/null 2>&1; then
        print_success "Pre-commit hooks test passed"
    else
        print_warning "Pre-commit hooks test had issues, but hooks are installed"
        print_info "You can run 'poetry run pre-commit run --all-files' to see details"
    fi
}

# Create .tmp directory structure
setup_tmp_directory() {
    print_header "Setting Up Build Directory Structure"

    print_info "Creating .tmp directory structure..."
    mkdir -p .tmp/{htmlcov,build,dist,logs,coverage}

    print_success ".tmp directory structure created"
}

# Verify installation
verify_setup() {
    print_header "Verifying Setup"

    local issues=()

    # Check virtual environment
    if [[ -d ".venv" ]] && [[ -f ".venv/bin/python" ]]; then
        print_success "Virtual environment: OK"
    else
        issues+=("Virtual environment not found")
    fi

    # Check if Poetry dependencies are installed
    if poetry run python -c "import miri_py" &> /dev/null; then
        print_success "Python packages: OK"
    else
        issues+=("Python packages not properly installed")
    fi

    # Check if CLI is working
    if poetry run miri --version &> /dev/null; then
        print_success "MIRI CLI: OK"
    else
        issues+=("MIRI CLI not working")
    fi

    # Check if pre-commit is installed
    if [[ -f ".git/hooks/pre-commit" ]]; then
        print_success "Git hooks: OK"
    else
        issues+=("Git hooks not installed")
    fi

    # Check .tmp directory
    if [[ -d ".tmp" ]]; then
        print_success "Build directory: OK"
    else
        issues+=("Build directory not created")
    fi

    if [[ ${#issues[@]} -eq 0 ]]; then
        print_success "All verification checks passed!"
    else
        print_warning "Some issues found:"
        for issue in "${issues[@]}"; do
            echo "  - $issue"
        done
    fi
}

# Display next steps
show_next_steps() {
    print_header "Setup Complete!"

    echo ""
    print_info "Your MIRI-py development environment is ready! 🎉"
    echo ""
    echo "  📋 Next steps:"
    echo ""
    echo "  1. Activate the virtual environment:"
    echo "     poetry shell"
    echo ""
    echo "  2. Run the quality dashboard:"
    echo "     make qa-dashboard"
    echo ""
    echo "  3. Run tests to verify everything works:"
    echo "     make test-unit"
    echo "     make test-integration"
    echo ""
    echo "  4. View available Make targets:"
    echo "     make help"
    echo ""
    echo "  5. Start developing:"
    echo "     - Edit code in src/miri_py/"
    echo "     - Add tests in tests/"
    echo "     - Pre-commit hooks will run automatically on commit"
    echo ""

    print_info "🔧 Useful commands:"
    echo "     make qa-dashboard        # Check code quality"
    echo "     make qa-fix             # Auto-fix formatting issues"
    echo "     make format             # Format code (Black + isort)"
    echo "     make lint               # Run linting"
    echo "     make type-check         # Run type checking"
    echo ""

    print_success "Happy coding with MIRI-py! 🚀"
}

# Parse command line arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            --force|-f)
                FORCE_SETUP=true
                shift
                ;;
            --skip-checks|-s)
                SKIP_EXISTING_CHECK=true
                shift
                ;;
            --help|-h)
                show_help
                exit 0
                ;;
            *)
                print_error "Unknown option: $1"
                show_help
                exit 1
                ;;
        esac
    done
}

# Show help
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Set up development environment for MIRI-py"
    echo ""
    echo "Options:"
    echo "  -f, --force        Force full setup even if already configured"
    echo "  -s, --skip-checks  Skip existing setup checks"
    echo "  -h, --help         Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0                 # Normal setup with existing setup detection"
    echo "  $0 --force         # Force complete re-setup"
    echo "  $0 --skip-checks   # Skip existing setup checks and run full setup"
}

# Main execution
main() {
    # Global flags
    FORCE_SETUP=${FORCE_SETUP:-false}
    SKIP_EXISTING_CHECK=${SKIP_EXISTING_CHECK:-false}

    print_miri_logo

    check_project_root

    if [[ $SKIP_EXISTING_CHECK != true ]]; then
        check_existing_setup
    fi

    check_dependencies
    setup_venv
    setup_git_hooks
    setup_tmp_directory
    verify_setup
    show_next_steps
}

# Parse arguments and run main function
parse_args "$@"
main
