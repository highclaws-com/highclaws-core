#!/usr/bin/env python3
# /// script
# dependencies = ["apache-libcloud", "cryptography"]
# ///
import os
import json
import argparse
from libcloud.compute.types import Provider
from libcloud.compute.providers import get_driver

def list_images(gcp_json_path, datacenter, filter_str):
    if not os.path.exists(gcp_json_path):
        print(f"Error: GCP JSON credentials not found at {gcp_json_path}")
        return

    with open(gcp_json_path, 'r') as f:
        data = json.load(f)
        service_account_config = {
            'user_id': data['client_email'],
            'key': gcp_json_path,
            'project': data['project_id']
        }

    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(datacenter=datacenter, **service_account_config)

    for img in driver.list_images():
        if not filter_str or filter_str in img.name:
            print(img.name)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="List available GCE images.")
    parser.add_argument('--gcp-json', '-j',
                        default=os.getenv('GCP_JSON', './secrets/provision/gce_service_account.json'),
                        help="Path to GCP service account JSON")
    parser.add_argument('--datacenter', '-d',
                        default='us-east5-a',
                        help="GCE datacenter zone")
    parser.add_argument('--filter', '-f',
                        default='ubuntu',
                        help="String to filter image names")

    args = parser.parse_args()
    list_images(args.gcp_json, args.datacenter, args.filter)
