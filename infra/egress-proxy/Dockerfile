# The only container with a route to the internet: an allowlisting forward proxy (tinyproxy).
FROM alpine:3.21
RUN apk add --no-cache tinyproxy && adduser -S -D -H -u 10002 proxy
COPY tinyproxy.conf /etc/tinyproxy/tinyproxy.conf
COPY allowlist /etc/tinyproxy/allowlist
USER proxy
EXPOSE 8888
CMD ["tinyproxy", "-d", "-c", "/etc/tinyproxy/tinyproxy.conf"]
