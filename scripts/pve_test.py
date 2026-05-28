import json
import argparse
import sys
from proxmoxer import ProxmoxAPI


class CustomArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(usage)
        self.print_help()
        sys.exit(1)


if __name__ == "__main__":
    usage = '''
    uv run --with requests --with proxmoxer -- scripts/pve_test.py --pve-ip x.x.x.x
    '''
    parser = CustomArgumentParser(usage=usage)
    parser.add_argument("--pve-ip", type=str, required=True)
    args = parser.parse_args()

    with open(f"./secrets/pve/{args.pve_ip}.token") as fh:
        token = json.load(fh)

    prox = ProxmoxAPI(
        args.pve_ip,
        user="sandboxer@pve",
        token_name="sandboxer_token",
        token_value=token["value"],
        verify_ssl=False,
        timeout=12
    )

    node = prox.nodes.get()[0]["node"]
    print("node:", node)
