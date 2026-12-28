"""The network: what this machine can reach, and how well."""

from __future__ import annotations

import asyncio
import re
import socket

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _sh(argv: list[str], timeout: float = 45.0) -> tuple[int, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode or 0, (out or b"").decode("utf-8", "replace")
    except asyncio.TimeoutError:
        return 124, f"timed out after {timeout:.0f}s"
    except FileNotFoundError:
        return 127, f"{argv[0]} is not available"
    except Exception as e:
        return 1, str(e)


def register_net(reg: Registry, ctx) -> None:

    # ---- 14 ------------------------------------------------------------
    @reg.tool("ping",
              "Check a host is reachable and how long it takes to answer. Use it before "
              "blaming an app for what is really the network.",
              _obj({"host": STR, "count": INT}, ["host"]), Tier.SAFE)
    async def ping(host: str, count: int = 4) -> ToolResult:
        n = max(1, min(int(count), 20))
        code, out = await _sh(["ping", "-n", str(n), host], timeout=40)
        times = [int(m) for m in re.findall(r"time[=<](\d+)ms", out)]
        loss = re.search(r"\((\d+)% loss\)", out)
        if not times and code != 0:
            return ToolResult(False, f"{host} did not answer.\n"
                              + "\n".join(f"  {l}" for l in out.splitlines()[:6]))
        body = [f"{host}: {len(times)}/{n} replies"]
        if times:
            body.append(f"  {min(times)}-{max(times)} ms "
                        f"(average {sum(times) / len(times):.0f} ms)")
        if loss:
            body.append(f"  {loss.group(1)}% packet loss")
            if int(loss.group(1)) > 0:
                body.append("  Packet loss means a flaky link, not a slow one.")
        return ToolResult(bool(times), "\n".join(body))

    # ---- 15 ------------------------------------------------------------
    @reg.tool("dns_lookup",
              "What a name resolves to, both ways. For checking a site points where it "
              "should -- including the owner's own domains.",
              _obj({"name": STR}, ["name"]), Tier.SAFE)
    async def dns_lookup(name: str) -> ToolResult:
        host = name.strip().replace("https://", "").replace("http://", "").split("/")[0]

        def _resolve():
            out = []
            try:
                _h, _a, ips = socket.gethostbyname_ex(host)
                out.append(("A records", ips))
            except Exception as e:
                out.append(("error", [str(e)]))
            try:
                infos = socket.getaddrinfo(host, None)
                v6 = sorted({i[4][0] for i in infos if ":" in str(i[4][0])})
                if v6:
                    out.append(("IPv6", v6))
            except Exception:
                pass
            return out

        rows = await asyncio.to_thread(_resolve)
        body = [f"{host}:"]
        ok = True
        for label, values in rows:
            if label == "error":
                ok = False
                body.append(f"  does not resolve: {values[0]}")
            else:
                body.append(f"  {label}: {', '.join(values)}")
        if ok and rows and rows[0][1]:
            rev = await asyncio.to_thread(
                lambda: socket.getfqdn(rows[0][1][0]))
            if rev and rev != rows[0][1][0]:
                body.append(f"  reverse: {rev}")
        return ToolResult(ok, "\n".join(body))

    # ---- 16 ------------------------------------------------------------
    @reg.tool("my_network",
              "This machine's own addresses: local IP on the LAN, public IP, gateway, and "
              "which adapter is carrying traffic.",
              _obj({}), Tier.SAFE)
    async def my_network() -> ToolResult:
        def _local():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
            except Exception:
                return ""
            finally:
                s.close()

        local = await asyncio.to_thread(_local)
        body = [f"hostname: {socket.gethostname()}"]
        if local:
            body.append(f"local IP: {local}")
        _c, route = await _sh(["ipconfig"], timeout=30)
        gw = re.search(r"Default Gateway[ .]*:\s*([\d.]+)", route)
        if gw:
            body.append(f"gateway:  {gw.group(1)}")
        try:
            import httpx
            async with _client(timeout=12.0) as c:
                r = await c.get("https://api.ipify.org")
            if r.status_code == 200:
                body.append(f"public IP: {r.text.strip()}")
        except Exception:
            body.append("public IP: could not be reached")
        return ToolResult(True, "\n".join(body))

    # ---- 17 ------------------------------------------------------------
    @reg.tool("listening_ports",
              "Every port this machine is listening on, and which program holds each. Use "
              "it to see what is exposed, or to find a server that is already running.",
              _obj({"local_only": BOOL}), Tier.SAFE)
    async def listening_ports(local_only: bool = False) -> ToolResult:
        code, out = await _sh(["netstat", "-ano", "-p", "TCP"], timeout=40)
        rows = {}
        for line in out.splitlines():
            if "LISTEN" not in line.upper():
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            addr, pid = parts[1], parts[-1]
            if local_only and not addr.startswith(("127.", "[::1]")):
                continue
            port = addr.rsplit(":", 1)[-1]
            rows.setdefault((port, pid), addr)
        if not rows:
            return ToolResult(True, "nothing is listening.")
        names: dict[str, str] = {}
        _c, tl = await _sh(["tasklist", "/FO", "CSV", "/NH"], timeout=40)
        for line in tl.splitlines():
            bits = [b.strip('"') for b in line.split('","')]
            if len(bits) >= 2:
                names[bits[1].strip('"')] = bits[0].strip('"')
        body = [f"{len(rows)} listening port(s):"]
        for (port, pid), addr in sorted(rows.items(), key=lambda kv: int(kv[0][0])):
            exposed = "" if addr.startswith(("127.", "[::1]")) else "  [reachable from the network]"
            body.append(f"  {port:>6}  {names.get(pid, '?')} (pid {pid}){exposed}")
        return ToolResult(True, "\n".join(body))

    # ---- 18 ------------------------------------------------------------
    @reg.tool("speed_test",
              "Roughly how fast this connection is, by timing a real download. Not a "
              "laboratory figure, but enough to tell slow from broken.",
              _obj({"mb": INT}), Tier.SAFE)
    async def speed_test(mb: int = 10) -> ToolResult:
        import time as _t
        import httpx
        size = max(1, min(int(mb), 100))
        url = f"https://speed.cloudflare.com/__down?bytes={size * 1024 * 1024}"
        try:
            t0 = _t.time()
            got = 0
            async with _client(timeout=90.0) as c:
                async with c.stream("GET", url) as r:
                    if r.status_code != 200:
                        return ToolResult(False, f"the test server answered "
                                                 f"HTTP {r.status_code}.")
                    async for chunk in r.aiter_bytes(64 * 1024):
                        got += len(chunk)
            secs = _t.time() - t0
        except Exception as e:
            return ToolResult(False, f"the test could not run: {e}")
        if secs <= 0 or got == 0:
            return ToolResult(False, "nothing was downloaded.")
        mbps = (got * 8) / secs / 1_000_000
        verdict = ("fast" if mbps > 50 else "usable" if mbps > 10 else
                   "slow -- video will struggle")
        return ToolResult(True, f"downloaded {got / 1024**2:.1f} MB in {secs:.1f}s\n"
                                f"  about {mbps:.1f} Mbps down ({verdict})\n"
                                f"  (one stream from Cloudflare; a real test "
                                f"uses several)")

    # ---- 19 ------------------------------------------------------------
    @reg.tool("trace_route",
              "The path packets take to a host, hop by hop -- for finding where a "
              "connection is being lost.",
              _obj({"host": STR, "max_hops": INT}, ["host"]), Tier.SAFE)
    async def trace_route(host: str, max_hops: int = 15) -> ToolResult:
        n = max(3, min(int(max_hops), 30))
        code, out = await _sh(["tracert", "-d", "-h", str(n), "-w", "900", host],
                              timeout=120)
        hops = [l.strip() for l in out.splitlines()
                if re.match(r"^\s*\d+\s", l)]
        if not hops:
            return ToolResult(False, f"could not trace to {host}.\n{out[:300]}")
        body = [f"route to {host} ({len(hops)} hops):"]
        body += [f"  {h[:90]}" for h in hops]
        lost = sum(1 for h in hops if h.count("*") >= 3)
        if lost:
            body.append(f"  {lost} hop(s) did not answer -- often just a router "
                        f"that ignores pings, not a fault.")
        return ToolResult(True, "\n".join(body))

    # ---- 20 ------------------------------------------------------------
    @reg.tool("wifi_password",
              "Show the saved password for a wireless network this machine has joined. "
              "Only works for networks already stored here.",
              _obj({"network": STR}, ["network"]), Tier.SAFE)
    async def wifi_password(network: str) -> ToolResult:
        # netsh takes this as one argv element, so there is no shell to
        # inject into -- but a name with a line break or null would still be
        # nonsense, and a wildly long one is not a network.
        if len(network) > 128 or any(c in network for c in "\r\n\x00"):
            return ToolResult(False, "that is not a valid network name.")
        code, out = await _sh(["netsh", "wlan", "show", "profile",
                               f"name={network}", "key=clear"], timeout=30)
        if "not found" in out.lower() or code != 0:
            _c, lst = await _sh(["netsh", "wlan", "show", "profiles"], timeout=30)
            known = re.findall(r"All User Profile\s*:\s*(.+)", lst)
            return ToolResult(False, f"{network!r} is not saved on this machine.\n"
                              + ("saved networks: "
                                 + ", ".join(k.strip() for k in known[:15])
                                 if known else "no saved networks."))
        key = re.search(r"Key Content\s*:\s*(.+)", out)
        auth = re.search(r"Authentication\s*:\s*(.+)", out)
        if not key:
            return ToolResult(False, f"{network!r} is saved but has no stored password "
                                     f"(it may be an open or enterprise network).")
        return ToolResult(True, f"{network}\n  password: {key.group(1).strip()}\n"
                                f"  security: {auth.group(1).strip() if auth else '?'}")

    # ---- 21 ------------------------------------------------------------
    @reg.tool("scan_lan",
              "Find other devices on this network -- phones, servers, anything with an "
              "address. Reads the machine's own ARP table, so nothing is probed.",
              _obj({}), Tier.SAFE)
    async def scan_lan() -> ToolResult:
        code, out = await _sh(["arp", "-a"], timeout=40)
        rows = []
        for line in out.splitlines():
            m = re.match(r"\s*([\d.]+)\s+([0-9a-f-]{11,})\s+(\w+)", line, re.I)
            if m and not m.group(1).endswith(".255"):
                rows.append((m.group(1), m.group(2), m.group(3)))
        if not rows:
            return ToolResult(True, "no other devices in the address table yet. "
                                    "Ping something on the network first.")
        rows.sort(key=lambda r: [int(x) for x in r[0].split(".")])
        # One reverse lookup can block for seconds, and doing them in turn made
        # this take over a minute on a busy network. Run them together, and
        # treat the whole batch as optional -- a name is nice, not the answer.
        async def _name(ip: str) -> str:
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(socket.getfqdn, ip), timeout=2.0)
            except Exception:
                return ""
        names = await asyncio.gather(*(_name(ip) for ip, _m, _k in rows[:60]))
        body = [f"{len(rows)} device(s) known on this network:"]
        for (ip, mac, kind), name in zip(rows, list(names) + [""] * len(rows)):
            label = f"  {ip:<16} {mac}"
            if name and name != ip:
                label += f"  {name}"
            if kind.lower() == "static":
                label += "  (static)"
            body.append(label)
        return ToolResult(True, "\n".join(body))
