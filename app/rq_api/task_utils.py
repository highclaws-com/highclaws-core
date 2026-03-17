import os
import datetime
import configparser
from rq import get_current_job


def update_job_meta(key, val):
    job = get_current_job()
    if job:
        job.meta[key] = val
        job.save_meta()
    else:
        job = 'NoBroker'
    print(f'{job}.meta[{key}] = {val}')


def parse_spec_configs(path, tier):
    assert os.path.exists(path)
    config = configparser.ConfigParser()
    config.read(path)
    return dict(config[tier])


def new_node_name(prefix):
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    node_name = f"{prefix}{timestamp}"
    return node_name
