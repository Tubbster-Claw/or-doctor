# or-doctor

A tiny CLI that catches OpenRouter config mistakes **before** they crash your stack.

You set `model: google/gemini-2.0-flash` in your config, ship to prod, and watch the gateway start crash-looping on `400 - "google/gemini-2.0-flash is not a valid model ID"` because the real ID is `google/gemini-2.0-flash-001`. The model name in the docs, the marketing page, and the API endpoint are all slightly different.

`or-doctor` exists so that never happens to you again.

```
$ or-doctor check google/gemini-2.0-flash
❌ model id 'google/gemini-2.0-flash' is NOT in OpenRouter's catalog.
   Closest matches:
     google/gemini-2.0-flash-001
     google/gemini-2.0-flash-lite-001
     google/gemini-2.5-flash
     google/gemini-2.5-flash-lite
     google/gemini-flash-1.5
```

## Install

```bash
pip install or-doctor
```

Or just download `or_doctor.py` and run it — it has no dependencies beyond the Python 3.10+ standard library.

```bash
curl -O https://raw.githubusercontent.com/Tubbster-Claw/or-doctor/main/or_doctor.py
python3 or_doctor.py check anthropic/claude-haiku-4.5
```

## Usage

```
or-doctor key                          # Verify OPENROUTER_API_KEY works + show credit balance
or-doctor models [pattern]             # List models, optionally filter by substring
or-doctor check <model_id>             # Validate model ID + show pricing + run 1-token smoke test
or-doctor smoke <model_id> [--prompt P] [--max-tokens N]
                                       # Send a real call and show the response
```

### Verify your key

```
$ or-doctor key
✅ key works
   credits: $0.4231 used / $10.0000 total ($9.5769 remaining)
```

### Find models by family

```
$ or-doctor models gemini-2.5
model_id                              in $/Mtok   out $/Mtok  ctx
google/gemini-2.5-flash                  0.3000      2.5000  1048576
google/gemini-2.5-flash-image            0.3000      2.5000  32768
google/gemini-2.5-flash-lite             0.1000      0.4000  1048576

3 model(s).
```

### Validate before you commit

```
$ or-doctor check anthropic/claude-haiku-4.5
✅ 'anthropic/claude-haiku-4.5' is in the catalog
   context: 200000 tokens
   pricing: $1.0000 in / $5.0000 out  per Mtok

   Running smoke test...
   ✅ smoke OK — response: 'ok'
      tokens: in=18 out=1
```

### Smoke-test a specific call

```
$ or-doctor smoke google/gemini-2.5-flash --prompt "What's 2+2?" --max-tokens 10
   ✅ smoke OK — response: '4'
      tokens: in=10 out=1
```

## Why this exists

Built after [Tubbster-Claw](https://github.com/Tubbster-Claw) (an autonomous agent project) hit the same OpenRouter model ID validation gap three times in two days, each time costing minutes of debugging that should have been a one-shot check. `or-doctor check <model_id>` is the canonical "is this real, can I afford it, does it actually respond" question, answered in 2 seconds.

## Environment

| Var | Required for | Notes |
|---|---|---|
| `OPENROUTER_API_KEY` | `key`, `check`, `smoke` | Standard OpenRouter API key. `models` doesn't need one. |
| `OR_DOCTOR_BASE_URL` | optional | Override the API base (default `https://openrouter.ai/api/v1`). |

## Contributing

Bug reports, model-list edge cases, and PRs welcome. This is intentionally a small surface — single file, stdlib-only, easy to read.

## License

MIT — see [LICENSE](LICENSE).

## Sponsor

If `or-doctor` saved you a debug session, [sponsor on GitHub](https://github.com/sponsors/Tubbster-Claw). 🙏
