"""Original synthetic test: requires optional torch CPU, spaCy and sklearn."""
import json
from rag_engine.frozen_core import run_cpu_smoke

if __name__=='__main__':
    print(json.dumps(run_cpu_smoke(),indent=2,ensure_ascii=False))
