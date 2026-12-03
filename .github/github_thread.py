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


def api(path, payload=None):
    args = ['gh', 'api', f'repos/{repo}/{path}']
    if payload is None:
        result = subprocess.check_output(args)
    else:
        result = subprocess.check_output([*args, '--input', '-'], input=json.dumps(payload), text=True)
    return json.loads(result)


def git(*args):
    return subprocess.check_output(['git', '-C', 'source', *args], text=True).strip()


def collect_context():
    kind = 'pr' if pull_request else 'issue'
    commands = [['gh', kind, 'view', str(number), '--repo', repo],
                ['gh', kind, 'view', str(number), '--repo', repo, '--comments']]
    if pull_request:
        commands += [['gh', 'pr', 'diff', str(number), '--repo', repo],
                     ['gh', 'api', '--paginate', f'repos/{repo}/pulls/{number}/comments']]
    Path('context.md').write_text(''.join(subprocess.check_output(command, text=True) for command in commands))


# Input: the comment, e.g. "@gpt-x can you fix that?" on PR #42, and MODEL_IDS="gpt-x claude".
# Output: context.md, plus mode=mention, models=gpt-x, ref=refs/pull/42/head in $GITHUB_OUTPUT.
def prepare():
    allowed = os.environ['MODEL_IDS'].split()
    first_line = comment['body'].split('\n')[0].split()
    if first_line[:1] == ['discuss-until-convergence']:
        mode, models = first_line[0], first_line[1:]
        if not set(models) <= set(allowed):
            raise ValueError(f'Models must be in MODEL_IDS: {allowed}')
    else:
        words = comment['body'].split()
        mode, models = 'mention', [model for model in allowed if '@' + model in words][:1]
    if models:
        kind = 'pulls' if inline else 'issues'
        api(f"{kind}/comments/{comment['id']}/reactions", {'content': 'eyes'})
        collect_context()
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


# Input: result/reply.md, result/changes.patch, and the PR code in source/.
# Output, only if changes.patch is not empty, a commit "Requested in <comment link>":
#   on PR #42     pushed to the PR's branch
#   on issue #17  pushed to a new branch issue-17, with a new PR "Closes #17"
# Then reply.md is posted as a comment where you asked.
def push_and_reply():
    patch = Path('result/changes.patch')
    if patch.stat().st_size:
        if pull_request:
            head = api(f'pulls/{number}')['head']
            if not head['repo'] or head['repo']['full_name'] != repo:
                raise ValueError('Cannot push changes to a fork PR.')
            branch = head['ref']
            if branch == 'deploy':
                raise ValueError('Cannot push model changes to deploy.')
            expected = git('rev-parse', 'HEAD')
        else:
            branch = f'issue-{number}'
            expected = ''
        git('apply', '--index', str(patch.resolve()))
        git('-c', 'user.name=github-actions[bot]', '-c',
            'user.email=41898282+github-actions[bot]@users.noreply.github.com',
            'commit', '-m', f"Requested in {comment['html_url']}")
        git('push', f'--force-with-lease=refs/heads/{branch}:{expected}', 'origin', f'HEAD:refs/heads/{branch}')
        if not pull_request:
            api('pulls', {'title': event['issue']['title'], 'head': branch,
                          'base': event['repository']['default_branch'], 'body': f'Closes #{number}'})
    api(comment_endpoint(), {'body': Path('result/reply.md').read_text()})


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    elif sys.argv[1] == 'push_and_reply':
        push_and_reply()
    else:
        raise ValueError(f'Unknown command: {sys.argv[1]}')
