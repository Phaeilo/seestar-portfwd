# seestar-portfwd

Connect to your ZWO Seestar telescope over the Internet from a computer -
the same **Telescope Network** path the phone app uses - and forward its service
ports to `localhost` so you can drive it with any software.

It runs the Seestar app's own ThroughTek Kalay libraries under `qemu-arm` in a
container, authenticates with your ZWO account, opens the P2P tunnel, and
publishes the device ports. Tested on Arch Linux with podman and a S30 Pro
(firmware 8.46); but should work on any OS that supports Docker.

## Usage

```bash
cp .env.example .env          # optional: preset credentials
docker compose build
docker compose run --service-ports --rm seestar
```

You're prompted for anything not already configured in `.env`. If the account has
one telescope it's used automatically. A **TUNNEL UP** banner lists the published
ports; Ctrl-C disconnects and releases the session.

`docker compose up` runs headless but can't prompt, so use it only with all
credentials in `.env`.

## Talking to the telescope

Point any tool at `127.0.0.1`. For example, list the ASCOM Alpaca devices
(cameras, focusers, mount, filter wheel):

```bash
curl -s http://127.0.0.1:32323/management/v1/configureddevices | jq .
```

ASCOM Alpaca clients (e.g. `pip install alpyca`) can then drive it via
`http://127.0.0.1:32323/api/v1/...`.

Two small utility scripts (stdlib Python 3):

```bash
# list the telescopes on your account (no tunnel needed)
SEESTAR_USER=... SEESTAR_PASSWORD=... ./seestar_status.py

# call any JSON-RPC method against a running tunnel
./seestar_rpc.py get_device_state
./seestar_rpc.py scope_goto_target '{"ra":5.6,"dec":-1.2}'
./seestar_rpc.py popen '{"cmd": "id"}'
```

## Ports

All known device services are forwarded and published on `127.0.0.1`:

| Host | Device | Service |
|------|--------|---------|
| 4700 | 4700 | JSON-RPC control |
| 4350 | 4350 | firmware control |
| 8080 | 80 | file/image server |
| 4801 | 4801 | file API |
| 4800 / 4804 | 4800 / 4804 | image / wide stream |
| 1935 | 1935 | RTMP video |
| 4361 | 4361 | firmware upload |
| 4445 | 445 | SMB (eMMC images share) |
| 2222 | 22 | SSH |
| 32323 | 32323 | ASCOM Alpaca |

The privileged ports (80/22/445) are remapped to high host ports so they don't
clash with a local web server / sshd / Samba; edit `compose.yaml` to change this.
To forward a port not listed, add it to the `PORTS` table in `src/tunnel.c` and
`compose.yaml`.

Published on loopback only: the telescope's interfaces are unauthenticated, so
don't expose them on an untrusted network. Only one remote session per telescope
is active at a time; connecting here supersedes the app's.

## License

GPLv3 (see LICENSE). The libraries under `tunnel_libs/` are ThroughTek
binaries extracted from the Seestar app, bundled so the tunnel can run.

## Disclaimer

Not affiliated with, endorsed, or supported by ZWO. All product and company
names are the property of their respective owners and may be trademarks.
Developed with Claude and Anthropic models. Use at your own risk.
