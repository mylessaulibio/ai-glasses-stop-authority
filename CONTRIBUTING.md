# Contributing

Thanks for helping.

## Run the tests

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[test]"
python -m pytest -v
ai-glasses-stop demo
```

## Rules for adapters

- One brand per file in `src/ai_glasses_stop_authority/adapters/`.
- Map raw events to `pause_capture`, `resume_capture`, `hard_stop` or `lift`. Return `None` for anything unknown. Never guess.
- Keep `hardware_tested = False` until the adapter has passed repeatable tests on the real device, and say in the pull request what was tested and how.
- Do not claim hardware support, certification or legal compliance.

## Writing

Use plain language. Please do not add em dashes or en dashes.
