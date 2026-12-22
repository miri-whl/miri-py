Make the Python package in this project agent-ready under the MIRI Standard, one root cause at a time.

1. Find the wheel. {find_the_wheel}
2. Call {score} on the wheel. It writes nothing and runs no project code. Read `first_move`: the failing MUST checks grouped by root cause, the root that clears the most other checks first, each with its `suggested_fix`, its `steps` and the checks it `clears`. When the report has no `first_move`, no MUST check fails: report the Conformance and Health scores and stop.
3. Plan the fix for the first root cause only. When the fix is agent metadata, call {plan_init} on a project never set up for MIRI, and {plan_generate} otherwise. When the fix is a project file, such as an example, a README section or the packaging configuration, edit it as you would any change to the code.
4. Show the person each plan before acting on it: the files it would write, or the code it would run. Call {init}, {generate} or {build} with the plan's token only after they agree. A token lasts ten minutes and starts one run; when one is refused, plan again and show the person the new plan, even when it matches the last one.
5. Build the wheel again ({plan_build}, then {build} and {run_status}), score it, and check that the root cause and the checks it clears now pass. Then take the next root cause from the new `first_move`.

{score} skips the checks that run the wheel's examples and reports them as unassessed. To assess them, call {plan_score_execute}, show the person what it would run, and call {score_execute} with its token only when they agree.

The last report stays readable at {last_report} without scoring again, and the project's agent-metadata documents are listed at {metadata}.
