"""Send ONE ticket through AI triage and show every step.

Run from the repo root:
    python -m scripts.triage_one "Laptop will not start" "Black screen since this morning"

With LLM_PROVIDER=fake (the default) this is free and offline. With
LLM_PROVIDER=anthropic it makes one real, paid call to the model in TRIAGE_MODEL.
"""

import sys

from backend import llm, triage
from backend.config import load_settings

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Usage: python -m scripts.triage_one "TITLE" ["DESCRIPTION"]')
    title, description = sys.argv[1], " ".join(sys.argv[2:])

    provider = llm.make_provider(load_settings())
    print(f"1. Provider: {provider.name}   Model: {provider.model}")
    print(f"   Prompt:   prompts/triage.md (version {triage.prompt_version()})")
    print("2. What we send:")
    print(triage.build_user_message(title, description))
    try:
        result = triage.suggest(provider, title, description)
    except llm.LLMError as error:
        print("3. No usable answer.")
        sys.exit(f"   {type(error).__name__}: {error}")
    reply, suggestion = result.reply, result.suggestion
    print("3. What came back:")
    print(reply.text)
    print(f"4. After checking: priority={suggestion.priority.value} category={suggestion.category.value}")
    print(f"   summary: {suggestion.summary}")
    print(f"5. Tokens: {reply.input_tokens} in, {reply.output_tokens} out   Cost: ${result.cost_usd:.6f}")
    print(f"   Time:   {reply.seconds:.2f} s")
