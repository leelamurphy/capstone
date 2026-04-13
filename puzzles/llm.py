import json
import openai
import os
import anthropic
#from mistralai.client import MistralClient
#from mistralai.models.chat_completion import ChatMessage
#from mistralai import Mistral
from mistralai.client import Mistral

MISTRAL_API_KEY = os.environ.get("MISTRAL_API_KEY")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")

def call_llm(prompt, model="mistral-small-latest", temperature=0.0):
    try:
        is_o_series = model.startswith("o")
        is_mistral = "mistral" in model.lower() or "mixtral" in model.lower()
        is_claude = model.startswith("claude")
        is_deepseek = "deepseek" in model.lower()

        if is_claude:
            client = anthropic.Anthropic()
            response = client.messages.create(
                model=model,
                max_tokens=4096,
                system="You are a helpful puzzle solver.",
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            )
            text = response.content[0].text.strip()
            usage = response.usage

        elif is_deepseek:
            client = openai.OpenAI(
                api_key=DEEPSEEK_API_KEY,
                base_url="https://api.deepseek.com"
            )
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a helpful puzzle solver."},
                    {"role": "user", "content": prompt}
                ],
            )
            text = response.choices[0].message.content.strip()
            usage = getattr(response, "usage", None)

        #elif is_mistral:
        #    client = MistralClient(api_key=MISTRAL_API_KEY)
        #    response = client.chat(
        #        model=model,
        #        messages=[
        #            ChatMessage(role="system", content="You are a helpful puzzle solver."),
        #            ChatMessage(role="user", content=prompt)
        #        ],
        #        temperature=temperature,
        #    )
        #    text = response.choices[0].message.content.strip()
        #    usage = response.usage

        elif is_mistral:
            client = Mistral(api_key=MISTRAL_API_KEY)
            #used to be client.chat.complete()
            response = client.chat.complete(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a helpful puzzle solver."},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
            )
            text = response.choices[0].message.content.strip()
            usage = getattr(response, "usage", None)

        elif is_o_series:
            client = openai.OpenAI()

            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}]
            )
            text = response.choices[0].message.content.strip()
            usage = getattr(response, "usage", None)

        else:
            client = openai.OpenAI()

            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a helpful puzzle solver."},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
            )
            text = response.choices[0].message.content.strip()
            usage = getattr(response, "usage", None)

        if text.startswith("```"):
            text = text.split("```")[1]
            text = text.replace("json", "", 1).strip()

        try:
            output = json.loads(text)
            if not isinstance(output, list):
                output = [output]
        except json.JSONDecodeError:
            print("LLM output could not be parsed as JSON. Raw text returned.")
            output = [{"raw_text": text}]

        return {
            "parsed": output,
            "usage": usage
        }

    except Exception as e:
        print(f"Error calling LLM: {e}")
        return {
            "parsed": [{"raw_text": str(e)}],
            "usage": None
        }

def flatten_assignment(assign):

    if not assign:
        return {}
    first_val = next(iter(assign.values()))
    if isinstance(first_val, int):
        return assign
    flat = {}
    for cat, values in assign.items():
        for val, house in values.items():
            flat[val] = house
    return flat

def evaluate_llm_output(llm_output, ground_truth_solutions):

    def to_frozenset(sol):
        return frozenset(flatten_assignment(sol).items())

    if not llm_output or any("raw_text" in entry for entry in llm_output):
        return {"valid": False, "error": "Malformed LLM output"}

    gt_set = {to_frozenset(sol) for sol in ground_truth_solutions}
    llm_set = {to_frozenset(sol) for sol in llm_output}

    correct = llm_set & gt_set
    extra = llm_set - gt_set
    missing = gt_set - llm_set

    return {
        "valid": len(extra) == 0 and len(missing) == 0,
        "total_ground_truth": len(gt_set),
        "total_llm_output": len(llm_set),
        "matched": len(correct),
        "extra": [dict(e) for e in extra],
        "missing": [dict(m) for m in missing]
    }

def validate_solution_with_llm(puzzle_text, solution):
    prompt = f"""
You are checking whether a proposed solution satisfies the puzzle.

Puzzle:
{puzzle_text}

Proposed solution:
{json.dumps(solution)}

Answer ONLY in JSON:
{{ "valid": true }} or {{ "valid": false }}
"""
    result = call_llm(prompt)

    if isinstance(result, dict) and "valid" in result:
        return result["valid"]

    if isinstance(result, list) and result and "valid" in result[0]:
        return result[0]["valid"]

    return False
