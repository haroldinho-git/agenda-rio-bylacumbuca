#!/bin/bash
# Copia a pasta _site para a hospedagem, por SFTP. Não apaga nada que já esteja lá.
# Variáveis: SFTP_SERVIDOR, SFTP_USUARIO, SSHPASS (senha), SFTP_PASTA (ex.: chacundum.com/agendalacumbuca)
set -euo pipefail
: "${SFTP_SERVIDOR:?}" "${SFTP_USUARIO:?}" "${SSHPASS:?}" "${SFTP_PASTA:?}"
[[ $SFTP_PASTA =~ ^[A-Za-z0-9._/-]+$ && $SFTP_PASTA != *..* ]] || { echo "Pasta inválida"; exit 1; }
# A pasta do domínio (a de cima) precisa existir: evita publicar no lugar errado.
pai=$(dirname "$SFTP_PASTA"); nome=$(basename "$SFTP_PASTA")
sshpass -e sftp -P "${SFTP_PORTA:-22}" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 \
  -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no \
  -o BatchMode=no -b - "$SFTP_USUARIO@$SFTP_SERVIDOR" <<FIM
cd $pai
-mkdir $nome
cd $nome
put -r _site/*
FIM
echo "Enviado para $SFTP_PASTA"
