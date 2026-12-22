# Rules for coding agents in this repo

Read these before you change anything. They apply to every task.

## Your job
- **Make the given tests pass.** Your task names one or more test files written for you,
  and they are the specification.
- **Never edit, delete, skip or weaken a test you were given.** If a test looks wrong, stop
  and say which test and why. Don't change it.
- **Touch only the files your task names.** If you think another file needs changing, stop
  and say so.

## How to work
1. **Run the named tests first** and read every failure:
   `python3 -m unittest tests.<module> -v`
2. **Change one small thing at a time:**
   - Each edit adds or changes **at most about 40 lines**.
   - Never write a whole file of more than about 60 lines in one go. Create it short, then
     add to it.
   - Large single writes get cut off and fail the task.
3. **Re-run the tests after every edit.**
4. **When they pass, run the whole suite** and make sure nothing else broke:
   `python3 -m unittest discover -s tests -t .`
5. **Commit** with the message your task gives, then reply with the final test output line.

## Code rules
- **Python 3.8.**
  - No type annotations anywhere: no `x: int`, no `-> str`, no `list[int]`.
  - No walrus operator (`:=`), no `match`, and no `str.removeprefix`.
- **Standard library only.** Never `pip install` anything.
- **`elevator/core/` must also run on MicroPython.** In that folder:
  - import only `math`, `json`, `random` and `elevator.core.*`
  - no f-strings with `=`, no dataclasses, no typing
- **Never edit anything in `contract/`.** It is the class standard, and its checksums are
  tested.
- **Use the words in `GLOSSARY.md`:** Elevator (not car or lift), Passenger, Request,
  Re-request, Journey, Stop, Allocator.
- **Keep functions short and plain.** No new classes unless the task asks for one.

## Useful facts
- **Run everything from the repo root.**
- **Test helpers:** `tests/helpers.py` has `config(...)`, `elevator(...)`, `request(...)` and
  `events(rows, request_id)`.
- **Errors in contract files** raise `elevator.contract_io.ContractError(problems)`, where
  `problems` is a list of strings.
