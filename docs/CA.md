Firstly, some concepts:
* CA sever is the center of the Public Key Infrastructure (PKI), in our case, it is the `swarm-1_step_ca` service.
The CA server is the only node that has the `ca.json` file.
* CA clients need to "bootstrap" (i.e., save the CA server URL and CA cert to their local config files) with an URL to the CA server, along with a "fingerprint" to verify the CA cert is the correct cert they are requesting (no MITM attacks).
* In our case, both gateway services and VPS sandboxes are CA clients, as they ask the CA server to generate certificates (raw pubkey + metadata + signature from the CA sever) by first verifying themselves to the CA server and then signing their pubkeys, so they can talk to each other securely over HTTPS or mTLS.
* For any two CA clients to talk to each other securely, each of them only needs 3 things: their generated private key and public key pairs where the pubkey is certificated by the CA server, and the CA server's pubkey.

The root certificate defaults to expire in 10 years:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step certificate inspect ./certs/root_ca.crt
```

The CA's URL and root certificate's SHA256 fingerprint are all clients need to "bootstrap".
To get the FINGERPRINT:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step certificate fingerprint certs/root_ca.crt
```

Make sure the DNS names contain the `--ca-url` hostname we are about to query:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    cat config/ca.json | grep -A5 dnsNames
```

The default mean (provisioner) to let CA trust is a JWK password which is obtained from:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    cat secrets/password
```
alternative, it is set by `$STEPCA_INIT_PASSWORD` when initializating the CA.

At the beginning of a sandbox provision, let CA generate a short-lived ONE_TIME_TOKEN:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step ca token sandbox-123
# enter STEPCA_INIT_PASSWORD here and get ONE_TIME_TOKEN
```
or, pass in the password file directly:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step ca token sandbox-123 --password-file secrets/password
```

When the client is up, first connect to the root CA (bootstrap):
```sh
sudo rm -rf mnt/test_step_ca/
docker run -u root -it --rm -v ./mnt/test_step_ca:/home/step smallstep/step-ca \
    step ca bootstrap \
    --ca-url https://${HOSTNAME}:9000 \
    --fingerprint FINGERPRINT
```
which saves CA information to `mnt/test_step_ca/config/defaults.json`.

After bootstrap, we invoke CA (e.g., from remote) to sign its identity:
```sh
docker run -u root -it --rm -v ./mnt/test_step_ca:/home/step smallstep/step-ca \
    step ca certificate \
    sandbox-123 sandbox-123.crt sandbox-123.key --token ONE_TIME_TOKEN
```
after which `mnt/test_step_ca` will contain the private key and a certificate:
`sandbox-123.key` and `./sandbox-123.csr`.

To inspect a local or a remote SNI certificate using `step` and `openssl`:
```sh
# local certificate:
openssl x509 -in $(step path)/certs/root_ca.crt -text -noout
# remote SNI:
ip=$(getent ahostsv4 $STEPCA_CA_SNI | awk '{print $1}' | head -n 1)
openssl s_client -connect $ip:443 -servername $STEPCA_CA_SNI -showcerts </dev/null
# remote SNI via step:
step certificate inspect https://$STEPCA_CA_SNI --bundle \
    --roots $(step path)/certs/root_ca.crt
```
