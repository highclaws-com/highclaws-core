import json
import os
import subprocess
from itertools import count
from pathlib import Path

from github_thread import api, collect_context, comment, comment_endpoint, git


def opencode_turn(model_alias, prompt, files, editable):
    model_id = json.loads(os.environ['MODEL_ALIASES'])[model_alias]
    provider = {
        'npm': '@ai-sdk/openai-compatible',
        'options': {'baseURL': os.environ['MODEL_API_BASE_URL'], 'apiKey': '{env:MODEL_API_KEY}'},
        'models': {model_id: {}},
    }
    permission = {'*': 'deny', 'read': 'allow', 'glob': 'allow', 'grep': 'allow',
                  'edit': 'allow' if editable else 'deny'}
    config = {'provider': {'endpoint': provider}, 'permission': permission}
    args = ['opencode', 'run', '--dir', 'source', '--model', f'endpoint/{model_id}', '--format', 'json']
    for path in files:
        args.extend(['--file', str(path.resolve())])
    output = subprocess.check_output(
        [*args, '--', prompt], text=True,
        env={**os.environ, 'OPENCODE_DISABLE_PROJECT_CONFIG': '1',
             'OPENCODE_CONFIG_CONTENT': json.dumps(config)},
    )
    text = ''
    for line in output.splitlines():
        event = json.loads(line)
        if event['type'] == 'error':
            raise RuntimeError(f'OpenCode failed for {model_alias}: {event["error"]}')
        elif event['type'] == 'text':
            text = event['part']['text']
    return text


def discuss_until_convergence(models, request):
    summarizer = models[0]
    files = [Path('AGENTS.md'), Path('context.md')]
    request = 'Follow the project instructions in the attached AGENTS.md. ' + request
    for round_number in count(1):
        reviews = [opencode_turn(model, request + (
            f'You are {model}, a reviewer in round {round_number}; say so. Review independently. If '
            'context.md has an earlier round summary, give your opinion on each point it leaves open.'
        ), files, False) for model in models]
        for review in reviews:
            api(comment_endpoint(), {'body': review})
        collect_context()
        summary = opencode_turn(summarizer, request + (
            f'You are {summarizer}, the summarizer of round {round_number}; say so. Summarize the round '
            f'{round_number} reviews in context.md. Carry forward settled points and disagreements. If all '
            'points are settled, end with DONE on its own line. Otherwise list the open points for the '
            'next round and end with CONTINUE on its own line.'
        ), files, False)
        signal = summary.strip().splitlines()[-1]
        if signal == 'DONE':
            return summary
        elif signal == 'CONTINUE':
            api(comment_endpoint(), {'body': summary})
            collect_context()
        else:
            raise ValueError('Expected the summary to end with DONE or CONTINUE.')


# Input: MODE=mention with MODELS=gpt-x, or MODE=discuss-until-convergence with MODELS=gpt-x claude.
# Reads:
#   GitHub's event file  your comment
#   context.md           the GitHub conversation
#   AGENTS.md            project rules, in discussions only
# Writes:
#   result/reply.md        the reply, every run
#   result/changes.patch   the model's code changes, empty when it edited nothing
#   context.md             rewritten after each discussion round
#   source/                the model's edits, in a direct request
def main():
    models = os.environ['MODELS'].split()
    request = f"Current request:\n{comment['body']}\n\ncontext.md is the GitHub conversation. "
    if os.environ['MODE'] == 'discuss-until-convergence':
        reply = discuss_until_convergence(models, request)
    else:
        edit_instr = (
            '\n\nEditing:\n'
            'Just edit the files. After you finish, the workflow saves your edits as a commit.\n'
            'On a PR, it adds that commit to the PR. On an issue, it opens a new PR with it.\n'
            'You do not need to commit or open a PR yourself.'
        )
        reply = opencode_turn(models[0], request + edit_instr, [Path('context.md')], True)
    git('add', '-A')
    git('diff', '--cached', '--binary', 'HEAD', '--output=../result/changes.patch')
    Path('result/reply.md').write_text(reply)


if __name__ == '__main__':
    main()
