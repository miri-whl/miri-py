"""Budget management CLI commands."""

import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))
from budget.budget_tracker import get_budget_tracker


def show_budget_status() -> None:
    """Show current budget status and spending."""
    tracker = get_budget_tracker()
    status = tracker.get_budget_status()

    print("💰 Budget Status")
    print("=" * 50)
    print(
        f"📅 Daily:    ${status.daily_spent:.2f} / ${status.daily_limit:.2f} ({status.daily_remaining:.2f} remaining)"
    )
    print(
        f"📅 Monthly:  ${status.monthly_spent:.2f} / ${status.monthly_limit:.2f} ({status.monthly_remaining:.2f} remaining)"
    )
    print(
        f"✅ Status:   {'Within limits' if status.within_limits else '⚠️  OVER BUDGET'}"
    )

    if not status.within_limits:
        print("\n⚠️  WARNING: Budget limits exceeded!")
        if status.daily_spent > status.daily_limit:
            print(
                f"   Daily budget exceeded by ${status.daily_spent - status.daily_limit:.2f}"
            )
        if status.monthly_spent > status.monthly_limit:
            print(
                f"   Monthly budget exceeded by ${status.monthly_spent - status.monthly_limit:.2f}"
            )


def show_spending_summary(days: int = 7) -> None:
    """Show spending summary for the last N days."""
    tracker = get_budget_tracker()
    summary = tracker.get_spending_summary(days)

    print(f"\n📊 Spending Summary (Last {days} Days)")
    print("=" * 50)
    print(f"💰 Total spent: ${summary['total_spent']:.2f}")
    print(f"📈 Average per day: ${summary['average_per_day']:.2f}")
    print(
        f"🔢 Total tokens: {summary['total_tokens']['input']:,} input, {summary['total_tokens']['output']:,} output"
    )

    if summary["model_breakdown"]:
        print("\n🤖 By Model:")
        for model, stats in summary["model_breakdown"].items():
            print(f"   {model}: ${stats['cost']:.2f} ({stats['calls']} calls)")

    if summary["daily_breakdown"]:
        print("\n📅 Daily Breakdown:")
        for date, amount in sorted(summary["daily_breakdown"].items(), reverse=True):
            print(f"   {date}: ${amount:.2f}")


def estimate_cost(
    model: str, prompt_length: int = 1000, expected_output: int = 500
) -> None:
    """Estimate cost for a planned run."""
    tracker = get_budget_tracker()

    # Rough token estimation (4 chars per token)
    input_tokens = prompt_length // 4
    output_tokens = expected_output // 4

    cost_breakdown = tracker.calculate_cost(model, input_tokens, output_tokens)
    min_cost, max_cost = tracker.estimate_cost(model, input_tokens, output_tokens)

    print(f"\n💡 Cost Estimate for {model}")
    print("=" * 50)
    print(f"📝 Estimated tokens: {input_tokens:,} input, {output_tokens:,} output")
    print(f"💰 Estimated cost: ${min_cost:.4f} - ${max_cost:.4f}")
    print(f"💰 Base cost: ${cost_breakdown.total_cost:.4f}")

    # Check budget impact
    can_afford, message = tracker.check_budget_before_run(cost_breakdown.total_cost)
    if can_afford:
        print(f"✅ {message}")
    else:
        print(f"❌ {message}")


def reset_budget_tracking() -> None:
    """Reset budget tracking (use with caution)."""
    response = input(
        "⚠️  Are you sure you want to reset budget tracking? This will clear all spending history. [y/N]: "
    )
    if response.lower() != "y":
        print("Budget reset cancelled.")
        return

    tracker = get_budget_tracker()

    # Remove all tracking files
    for file in tracker.budget_dir.glob("*.json"):
        file.unlink()
        print(f"Removed: {file}")

    # Recreate empty tracking files
    tracker._ensure_tracking_files()
    print("✅ Budget tracking reset successfully.")


def export_spending_data(output_file: str = "spending_export.json") -> None:
    """Export all spending data to JSON."""
    tracker = get_budget_tracker()

    export_data = {
        "budget_limits": {
            "daily": tracker.daily_limit,
            "monthly": tracker.monthly_limit,
        },
        "current_status": tracker.get_budget_status().to_dict(),
        "spending_summary": tracker.get_spending_summary(30),  # Last 30 days
        "all_transactions": [],
    }

    # Collect all transaction files
    for file in tracker.budget_dir.glob("*.json"):
        with file.open("r") as f:
            data = json.load(f)
            if "transactions" in data:
                export_data["all_transactions"].extend(data["transactions"])

    output_path = Path(output_file)
    with output_path.open("w") as f:
        json.dump(export_data, f, indent=2)

    print(f"✅ Spending data exported to: {output_path}")
    print(f"📊 Total transactions: {len(export_data['all_transactions'])}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python budget_cli.py <command>")
        print("Commands: status, summary, estimate, reset, export")
        sys.exit(1)

    command = sys.argv[1]

    if command == "status":
        show_budget_status()
    elif command == "summary":
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
        show_spending_summary(days)
    elif command == "estimate":
        model = sys.argv[2] if len(sys.argv) > 2 else "claude-3.5-sonnet"
        estimate_cost(model)
    elif command == "reset":
        reset_budget_tracking()
    elif command == "export":
        output_file = sys.argv[2] if len(sys.argv) > 2 else "spending_export.json"
        export_spending_data(output_file)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
