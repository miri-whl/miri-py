Fix the first failing MUST check the MIRI score reports for this project, and only that one.

1. Find the wheel. {find_the_wheel}
2. Call {score} on it, or read {last_report} when this server scored the same wheel and nothing changed since.
3. Take the first group in `first_move`. Its `root` is the check to fix, its `name` says what the check requires, and its `suggested_fix` and `steps` say how. The checks in its `clears` fail only because the root does: do not fix them one by one.
4. Make the change. For agent metadata, call {plan_init} on a project never set up for MIRI and {plan_generate} otherwise, show the person the plan, and call {init} or {generate} with its token only when they agree. For anything else, edit the project's files.
5. Build the wheel again ({plan_build}, then {build} and {run_status}) and call {score}. Check that the root is gone from `must_failures`, along with the checks it clears, and report what changed. Stop there unless the person asks for the next one.
