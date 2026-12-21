FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends postfix restic && rm -rf /var/lib/apt/lists/* \
 && postconf -e 'myhostname=mailer.yont-io.invalid' 'mydestination=' 'inet_interfaces=loopback-only' 'inet_protocols=ipv4' 'relayhost=[host.docker.internal]:59125' 'smtp_host_lookup=native' 'smtp_tls_security_level=none' 'smtp_tls_wrappermode=no' 'maillog_file=/dev/stdout'
ENTRYPOINT ["postfix","start-fg"]
