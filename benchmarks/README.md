# VoiceLab

The two synthetic prompts under `datasets/adversarial/` are seed cases for numeral fidelity and code-switching. `datasets/voicelab.json` holds the 16 Hindi and Hinglish lines, and `datasets/voicelab-languages.json` four lines in each of seven more languages. Both are used by `runners/voicelab.py`, which writes private outputs to the ignored `results/` folder and labelled clips to the ignored `cache/` folder. Commit only approved aggregate findings under `reports/`.
