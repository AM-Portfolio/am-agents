# Langfuse "LLM-as-a-Judge" evaluator for Fin AI (dev) — UI setup

Langfuse v3.100 has no public API for evaluator templates/evaluators, so this is created in the UI
(Evaluation -> LLM-as-a-Judge). The code judge (`evals/llm_judge.py`) keeps running from the eval runner;
this evaluator additionally scores real chats continuously inside Langfuse. Scores are named differently
so the two never mix: code judge = `llm_judge_semantic_fit`, Langfuse evaluator = `lf_judge_semantic_fit`.

## 1. LLM connection (Settings -> LLM Connections)
- Provider: OpenAI-compatible (adapter "openai"), base URL = the dev LiteLLM `/v1` URL, model `fin-llm`.
- API key: the restricted Fin-only dev LiteLLM virtual key. Stored inside Langfuse (credential change: needs owner approval).
- Custom model name: `fin-llm`; it is a reasoning model, so leave "max tokens" unset or >= 4000.

## 2. Evaluator template (LLM-as-a-Judge -> Create Evaluator -> Custom)
- Name: `fin-semantic-fit`
- Score name: `lf_judge_semantic_fit` (numeric 0-1)
- Prompt (variables are mapped in step 3):

```
You are a strict evaluator of a finance assistant's reply for an Indian retail investor.
You get the user's request and the assistant's answer. Ignore all numbers: never reward or penalise figures.
Score ONLY semantic fit:
- 1.0: directly does or answers what was asked; on-topic, clear, concise, plain language.
- 0.7: answers the request but is vague, partly off-topic, or padded.
- 0.4: only partially addresses it, or asks the user for information they should not need to give
  (for example their user id, or an optional amount).
- 0.0: ignores the request, refuses without a reason, is an error message, or says data is unavailable without helping.
Do not reward length. Do not judge facts, numbers, tools, latency or trade safety (checked in code).

User request: {{input}}
Assistant answer: {{output}}
```

- Score reasoning prompt: "One short sentence explaining the score."
- Score range prompt: "Return a number between 0 and 1."

## 3. Evaluator (same screen) — what it runs on
- Target: Live tracing data (Traces)
- Variable mapping: `input` -> Trace input, `output` -> Trace output
- Filter: name = `fin-agent.chat` AND tag `dev`
- Sampling: 10-25% (each judged trace = 1 LLM call of ~2,000 reasoning tokens)
- Delay: 30 s (lets the trace finish)

Privacy note: unlike the code judge this one sees the real text (numbers, account values), because Langfuse
runs it server-side. Use on dev/test accounts only.

## 4. How to read it
- Scores -> name `lf_judge_semantic_fit`; compare with `llm_judge_semantic_fit` (code judge) and the
  deterministic `e2e_*` scores. Deterministic checks stay the source of truth for pass/fail.
- A judge is itself a model: re-calibrate with `python -m evals.live_runner --calibrate-judge` when the
  rubric or judge model changes.
