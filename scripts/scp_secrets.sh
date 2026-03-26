ip=${1}
key=${2:-id_ed25519}
user=${3:-sandbox}
SUDO=${4:-sudo}

ssh-keygen -R $ip
scp -i secrets/provision/${key} -r ./secrets ${user}@${ip}:/home/${user}
ssh -i secrets/provision/${key} ${user}@${ip} $SUDO ln -s {/home,/opt}/${user}/secrets
