This project investigates how different LLMs and LRMs handle solving increasingly complex Zebra puzzles.
It compares multiple models and solving approaches to evaluate their formal and functional linguistic capability.

The goal is to analyse how model performance varies across:
- Puzzle size (scalability)
- Model type (e.g., GPT-4o, GPT-5.2 Pro, Claude, Mistral, DeepSeek)
- Solving approach (brute-force enumeration vs constraint conversion)

-------

## How to Run the Project


1. Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate

2. export the required API key depending on the model used
    export OPENAI_API_KEY="your-key-here"
    export ANTHROPIC_API_KEY="your-key-here"
    export MISTRAL_API_KEY="your-key-here"

3. change model name in runExperiment.py and llm.py
    MODEL_NAME = "gpt-4o"

4. run the experiment: python runExperiment.py

5. results will be saved to json files
