import subprocess

#def task_provision_s3_bucket(tier, provider='r2', **job_vars):
#def generate_sandbox_token(sandbox_name="sandbox-123"):
#    cmd = [
#        "step", "ca", "token", sandbox_name,
#    ]
#    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
#    return result.stdout.strip()

#step ca bootstrap --force --ca-url https://yetiarch:9000 --fingerprint 8c013584843ffcdd661fe5922f34271362e1b1bd93a012096e6cb03aa61c5520
#step ca token sandbox-123 --force --password-file /step/secrets/password --output-file sandbox-123.token
#step ca certificate sandbox-123 sandbox-123.crt sandbox-123.key --force --token $(cat sandbox-123.token)
