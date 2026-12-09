"""Local TCP -> Neon WebSocket bridge.

Some hosts (e.g. Hugging Face Spaces) only allow outbound connections on ports 80/443/8080,
so the Postgres port 5432 of Neon is unreachable. Neon also speaks the Postgres wire protocol
over a WebSocket at wss://<host>/v2 (this is what its serverless driver uses). This script listens
on a local TCP port and forwards every connection there, so that libpq/psycopg2 can connect to
127.0.0.1:<port> with sslmode=disable (the WebSocket itself is TLS-protected).

usage: python wsbridge.py <neon-host> <local-port>
"""
import socket
import sys
import threading

import websocket


def pump(conn, host):
    try:
        ws = websocket.create_connection('wss://%s/v2' % host, timeout=60)
    except Exception as e:  # pragma: no cover
        print('wsbridge: websocket connect failed: %s' % e, flush=True)
        conn.close()
        return
    ws.settimeout(None)

    def up():
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    break
                ws.send_binary(data)
        except Exception:
            pass
        try:
            ws.close()
        except Exception:
            pass

    threading.Thread(target=up, daemon=True).start()
    try:
        while True:
            msg = ws.recv()
            if msg is None or msg == '':
                break
            conn.sendall(msg if isinstance(msg, bytes) else msg.encode())
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass


def main(host, port):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', port))
    s.listen(32)
    print('wsbridge: 127.0.0.1:%s -> wss://%s/v2' % (port, host), flush=True)
    while True:
        c, _ = s.accept()
        threading.Thread(target=pump, args=(c, host), daemon=True).start()


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
