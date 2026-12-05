import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from github_thread import api, collect_context, comment, comment_endpoint


THREAD_CONTEXT = (
    'You are running in GitHub Actions for an issue or pull request thread. '
    'Participants see workflow-posted comments. Intermediate assistant text stays in the runner. '
    'Use the write tool to write your report to {report}. The workflow posts the report '
    'followed by your final response in one comment on the originating thread.'
)


def opencode_turn(model_alias, prompt, files):
    model_id = json.loads(os.environ['MODEL_ALIASES'])[model_alias]
    provider = {
        'npm': '@ai-sdk/openai-compatible',
        'options': {'baseURL': os.environ['MODEL_API_BASE_URL'], 'apiKey': '{env:MODEL_API_KEY}'},
        'models': {model_id: {}},
    }
    args = ['opencode', 'run', '--print-logs', '--model', f'endpoint/{model_id}', '--format', 'json']
    for path in files:
        args.extend(['--file', str(path.resolve())])
    with TemporaryDirectory(dir=Path('source/.git').resolve()) as directory:
        report = Path(directory) / 'report.txt'
        permission = {'*': 'deny', 'read': 'allow', 'glob': 'allow', 'grep': 'allow',
                      'edit': {f'*.git/{report.parent.name}/report.txt': 'allow'}}
        if os.environ['MODE'] == 'mention':
            permission.update(edit='allow', bash='allow')
        config = {'provider': {'endpoint': provider}, 'permission': permission}
        env = {**os.environ, 'OPENCODE_DISABLE_PROJECT_CONFIG': '1',
               'OPENCODE_CONFIG_CONTENT': json.dumps(config)}
        prompt = THREAD_CONTEXT.format(report=report) + '\n\n' + prompt
        output = subprocess.check_output([*args, '--', prompt], cwd='source', text=True, env=env)
        text = ''
        for event in map(json.loads, output.splitlines()):
            if event['type'] == 'error':
                raise RuntimeError(f'OpenCode failed for {model_alias}: {event["error"]}')
            if event['type'] == 'text':
                text = event['part']['text']
        body = report.read_text().strip() if report.is_file() and not report.is_symlink() else ''
        reply = '\n\n'.join(part for part in (body, text.strip()) if part)
        if reply:
            api(comment_endpoint(), {'body': reply[:65536]})
        return text


def discuss_until_convergence(models, request):
    files = [Path('AGENTS.md'), Path('context.md')]
    subprocess.run(['opencode', 'db', 'path'], check=True, stdout=subprocess.DEVNULL)
    with ThreadPoolExecutor(max_workers=len(models)) as pool:
        for round_number in count(1):
            reviews = [pool.submit(opencode_turn, model, request + (
                f'You are {model}, an independent reviewer in round {round_number}. '
                'Address the open points in context.md and identify your model and round.'
            ), files) for model in models]
            for review in reviews:
                review.result()
            collect_context()
            summary = opencode_turn(models[0], request + (
                f'Summarize round {round_number} in context.md, titled "Round {round_number} summary". '
                'Carry forward disagreements. '
                'End your final answer with DONE if all points are settled, or CONTINUE otherwise.'
            ), files)
            signal = summary.strip().split('\n')[-1]
            if signal == 'DONE':
                break
            if signal != 'CONTINUE':
                raise ValueError('Expected the summary to end with DONE or CONTINUE.')
            collect_context()


# Input: MODE=mention with MODELS=gpt-x, or MODE=discuss-until-convergence with MODELS=gpt-x claude.
# Reads:
#   GitHub's event file  your comment
#   context.md           the GitHub conversation
#   AGENTS.md            project rules, in discussions only
def main():
    models = os.environ['MODELS'].split()
    if os.environ['MODE'] == 'discuss-until-convergence':
        collect_context()
        request = f"Current request:\n{comment['body']}\n\ncontext.md is the GitHub conversation. "
        discuss_until_convergence(models, request)
    else:
        request = (
            'The attached event contains the comment that mentioned you. '
            'The repository is checked out locally. Git and gh are available. '
            'GH_TOKEN is scoped to this repository. PROJECT_GITHUB_TOKEN, when configured, '
            'provides credentials for the project repositories.'
        )
        opencode_turn(models[0], request, [Path(os.environ['GITHUB_EVENT_PATH'])])


if __name__ == '__main__':
    main()
