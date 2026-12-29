#!/bin/bash
# Runs inside the dedicated registry instance.
set -euo pipefail
umask 077
install -d -m 700 /etc/supply-chain
cd /etc/supply-chain
if [[ ! -s registry.crt ]]; then
 openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj '/CN=oci-registry' \
   -addext 'subjectAltName=IP:10.171.72.91,DNS:oci-registry' -keyout registry.key -out registry.crt 2>/dev/null
fi
for user in reader publisher signer; do
 if [[ ! -s "$user.json" ]]; then
  pass=$(openssl rand -hex 32)
  printf '{"auths":{"10.171.72.91:5050":{"auth":"%s"}}}\n' "$(printf '%s:%s' "$user" "$pass"|base64 -w0)" > "$user.json"
  printf '%s:%s\n' "$user" "$(printf '%s\n' "$pass"|openssl passwd -apr1 -stdin)" > "$user.hash"
 fi
done
cat reader.hash publisher.hash signer.hash >/etc/nginx/registry-users
cat publisher.hash signer.hash >/etc/nginx/registry-writers
chown root:www-data /etc/nginx/registry-{users,writers}
chmod 640 /etc/nginx/registry-{users,writers}
cat > /etc/docker/registry/config.yml <<'YAML'
version: 0.1
log:
  level: warn
storage:
  filesystem:
    rootdirectory: /var/lib/docker-registry
http:
  addr: 127.0.0.1:5000
  relativeurls: true
YAML
cat >/etc/nginx/sites-available/registry <<'NGINX'
server {
 listen 10.171.72.91:5050 ssl;
 ssl_certificate /etc/supply-chain/registry.crt;
 ssl_certificate_key /etc/supply-chain/registry.key;
 ssl_protocols TLSv1.2 TLSv1.3;
 client_max_body_size 512m;
 location /v2/ {
  auth_basic "registry";
  auth_basic_user_file /etc/nginx/registry-users;
  limit_except GET HEAD {
   auth_basic_user_file /etc/nginx/registry-writers;
  }
  proxy_set_header Host $http_host;
  proxy_set_header X-Forwarded-Proto https;
  proxy_set_header Authorization "";
  proxy_http_version 1.1;
  proxy_request_buffering off;
  proxy_pass http://127.0.0.1:5000;
 }
 location / {return 404;}
}
NGINX
chmod 644 /etc/docker/registry/config.yml /etc/nginx/sites-available/registry
ln -sfn /etc/nginx/sites-available/registry /etc/nginx/sites-enabled/default
nginx -t
systemctl restart docker-registry nginx
