"""One isolated D3 request using the verified live model environment."""

import json
from pathlib import Path
import sys

from live_app.worker import retrieval_runtime


def main(task_path, output_path):
    from .policy import Retrieval

    task = json.loads(task_path.read_text(encoding='utf-8'))
    question, domain = task['question'], task['domain']
    support = {}
    with retrieval_runtime(domain, lambda stage: print(stage, flush=True), graph_support=support) as tokenizer:
        result = Retrieval(support).retrieve(question, domain, graph_name=task['graph'])
        messages = result.pop('messages')
        if task['generate']:
            result['prompt'] = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:3]))
