# Delegating to the local model (qwen3.5 9b on the RTX 3060)

The local model costs no Claude tokens, so give it the work that doesn't need judgement. This
is how to get correct code out of it.

## What went wrong before (December 2026)
| Ticket | Brief | Outcome |
|---|---|---|
| #3 validation | Large and open-ended: "write the tests and the code" | Failed: output cut off twice; 22 of its own tests failing; its tests built invalid fixtures and checked the wrong error |
| #6 scorer | One new file, with a worked example | Passed its own tests; had two real bugs the example didn't catch (Stop keying, Python 3.9 annotations) |
| #7 generator | One new file, with exact steps | Passed its own tests; tied times sorted wrongly (`R10` vs `R9`) |
| #11 MicroPython check | One new test file | Passed; its runtime check would have crashed (undefined names, hidden by a skip) |

**The pattern:** it follows the examples it's given faithfully and misses anything left
unsaid. Tests it writes itself are as wrong as its code, so they prove nothing. It also fails
on large single writes.

## The workflow: Claude writes red, qwen makes it green
1. **Claude writes the failing tests:** the whole test file, with every edge case that matters
   spelled out (ties, empty input, Python 3.8 syntax, error messages). Commit them on the work
   branch, so the delegate's worktree starts from them. This is the part that needs judgement,
   and it's cheap: a test file is shorter than the code it specifies.
2. **Claude writes a short brief** using the template below. `AGENTS.md` carries the standing
   rules, so the brief doesn't repeat them.
3. **qwen implements** until those tests pass, in small edits, without touching the tests.
4. **Claude reviews cheaply:**
   - `git diff --stat main..HEAD` touches only the named files.
   - The named tests and the full suite pass.
   - Read the diff once.
   - Break two or three key lines on purpose (mutations) to check the tests catch it.
5. **Fixes:** fix small findings directly. If the second attempt also fails, take the ticket
   back.

## Good tickets for it
- A new, self-contained module behind an interface the tests pin down: a parser, a formatter,
  a scorer, a transport loop.
- Mechanical changes across files once the tests define the target: renames, adding a field
  everywhere.
- Documentation drafts that Claude edits afterwards.

**Not good for it:** anything that needs a design decision, cross-module reasoning, physics or
timing, or fixing a subtle bug.

## Brief template
```
Make the tests in <tests/test_x.py> pass. Follow AGENTS.md.

Files you may change: <elevator/x.py> (new) <and ...>.
Do not change: the tests, or any other file.

What the code does, in one paragraph: <...>
Interface (already fixed by the tests): <function signatures>
Hints: <the one or two non-obvious facts: helper names, an algorithm step>

When `python3 -m unittest discover -s tests -t .` passes, commit with:
    <message>
Reply with the last line of the test output.
```

## Operating notes
- **Delegate in a worktree** so its edits never mix with Claude's:
  `delegate_task` with `isolation: "worktree"`, target `opencode` /
  `ollama/qwen3.5-9b-oc:latest`.
- **One ticket at a time.** Two models loaded at once spill out of 12 GB of VRAM.
- **Expect 5–20 minutes per ticket.** The first call loads the model, which takes 20–70 s.
- **Find its commit** in the worktree it reports, cherry-pick it onto the branch, then review.
