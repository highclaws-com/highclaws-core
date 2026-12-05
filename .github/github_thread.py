import json
import os
import subprocess
import sys
from pathlib import Path


event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
repo = os.environ['GITHUB_REPOSITORY']
comment = event['comment']
inline = 'pull_request' in event
number = (event.get('issue') or event['pull_request'])['number']
pull_request = inline or 'pull_request' in event['issue']


def api(path, payload):
    subprocess.run(['gh', 'api', f'repos/{repo}/{path}', '--input', '-'],
                   input=json.dumps(payload), text=True, check=True, stdout=subprocess.DEVNULL)


def collect_context():
    kind = 'pr' if pull_request else 'issue'
    commands = [['gh', kind, 'view', str(number), '--repo', repo],
                ['gh', kind, 'view', str(number), '--repo', repo, '--comments']]
    if pull_request:
        commands += [['gh', 'pr', 'diff', str(number), '--repo', repo],
                     ['gh', 'api', '--paginate', f'repos/{repo}/pulls/{number}/comments']]
    Path('context.md').write_text(''.join(subprocess.check_output(command, text=True) for command in commands))


# Input: the comment, e.g. "@gpt-x can you fix that?" on PR #42, and the allowed names.
# Output: mode=mention, models=gpt-x, ref=refs/pull/42/head in $GITHUB_OUTPUT.
def prepare():
    allowed = json.loads(os.environ['MODEL_ALIASES'])
    first_line = comment['body'].split('\n')[0].split()
    if first_line[:1] == ['discuss-until-convergence']:
        mode, models = first_line[0], first_line[1:]
        if not set(models) <= set(allowed):
            raise ValueError('Unknown model name in discussion.')
    else:
        words = comment['body'].split()
        mode, models = 'mention', [model for model in allowed if '@' + model in words][:1]
    if models:
        kind = 'pulls' if inline else 'issues'
        api(f"{kind}/comments/{comment['id']}/reactions", {'content': 'eyes'})
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print('mode=' + mode, file=output)
            print('models=' + ' '.join(models), file=output)
            if pull_request:
                print(f'ref=refs/pull/{number}/head', file=output)


def comment_endpoint():
    if inline:
        root = comment.get('in_reply_to_id') or comment['id']
        endpoint = f'pulls/{number}/comments/{root}/replies'
    else:
        endpoint = f'issues/{number}/comments'
    return endpoint


def post_reply(body):
    limit = 65536
    while len(body) > limit:
        end = body.rfind('\n', 0, limit) + 1 or limit
        if body[:end].strip():
            api(comment_endpoint(), {'body': body[:end]})
        body = body[end:]
    if body.strip():
        api(comment_endpoint(), {'body': body})


if __name__ == '__main__':
    if sys.argv[1:] == ['report-failure']:
        url = f"{os.environ['GITHUB_SERVER_URL']}/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
        post_reply(f'The model request failed. [View the workflow run]({url}) for details.')
    else:
        prepare()
