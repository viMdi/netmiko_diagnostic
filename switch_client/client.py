from netmiko import ConnectHandler
import re
import time
import os


class NetmikoSwitch:
    def __init__(self, host, username=None, password=None):
        self.host = host
        self.username = username or os.getenv("SWITCH_USERNAME")
        self.password = password or os.getenv("SWITCH_PASSWORD")
        self.connection = None
        self.gateway_ip = None

        if not self.username or not self.password:
            raise ValueError("SWITCH_USERNAME and SWITCH_PASSWORD must be set in environment or passed as arguments")

    def connect(self, quiet=False):
        device = {
            "device_type": "dlink_ds_telnet",
            "host": self.host,
            "username": self.username,
            "password": self.password,
            "timeout": 40,
            "conn_timeout": 40,
            "global_delay_factor": 1.5,
        }
        try:
            self.connection = ConnectHandler(**device)
            if not quiet:
                print(f"  Connected to {self.host}...\n")
            return True
        except Exception as e:
            if not quiet:
                print(f"  Connection failed: {e}")
            return False

    def disconnect(self, quiet=False):
        if self.connection:
            self.connection.disconnect()
            if not quiet:
                print("\n  Disconnected")

    def send_command(self, command, read_timeout=5):
        if not self.connection:
            return None
        return self.connection.send_command(command, read_timeout=read_timeout)

    def _send_arp_command(self, session, user_ip):
        output = session.send_command(f"show arpentry ipaddress {user_ip}")
        if "Invalid" in output or not output.strip():
            output = session.send_command(f"sh arp {user_ip}")
        return output

    def _parse_arp_output(self, output, user_ip):
        for line in output.split("\n"):
            if "show arpentry" in line or "sh arp" in line or "Command:" in line:
                continue
            if user_ip in line:
                mac_match = re.search(
                    r"((?:[A-F0-9]{2}[-]){5}[A-F0-9]{2})", line, re.IGNORECASE
                )
                if mac_match:
                    return mac_match.group(1).upper(), True
        return None, False

    def _check_arp_on_device(self, device_ip, user_ip, mac_from_l2, depth):
        gw = NetmikoSwitch(device_ip, self.username, self.password)
        if not gw.connect(quiet=True):
            return None, False

        output = self._send_arp_command(gw.connection, user_ip)
        arp_mac, ip_found = self._parse_arp_output(output, user_ip)
        gw.disconnect(quiet=True)

        if ip_found and arp_mac and arp_mac in mac_from_l2:
            if depth == 0:
                print(f"  ARP: OK (found at default gateway {device_ip})")
            else:
                print(f"  ARP: OK (found after {depth} hops at {device_ip})")
        return arp_mac, ip_found

    def _find_next_hop(self, device_ip, user_ip):
        gw = NetmikoSwitch(device_ip, self.username, self.password)
        if not gw.connect(quiet=True):
            return None
        route_output = gw.connection.send_command(f"show iproute {user_ip}")
        gw.disconnect(quiet=True)
        match = re.search(
            r"\d+\.\d+\.\d+\.\d+/\d+\s+(\d+\.\d+\.\d+\.\d+)", route_output
        )
        return match.group(1) if match else None

    def _check_arp_with_route(self, start_ip, user_ip, mac_from_l2, depth=0):
        if depth > 5:
            print("  ARP: not found (max hops exceeded)")
            return

        arp_mac, ip_found = self._check_arp_on_device(
            start_ip, user_ip, mac_from_l2, depth
        )

        if not ip_found and not arp_mac:
            next_hop = self._find_next_hop(start_ip, user_ip)
            if next_hop:
                self._check_arp_with_route(next_hop, user_ip, mac_from_l2, depth + 1)

    def check_arp(
        self,
        user_ip,
        mac_from_l2,
        switch_ip_from_db=None,
        gateway_from_db=None,
        add_ip=None,
    ):
        print("  searching arpentry...")

        if add_ip and add_ip == user_ip:
            self.check_gateway_l3()
            if self.gateway_ip:
                self._check_arp_with_route(self.gateway_ip, user_ip, mac_from_l2)
            else:
                print("  ARP: not found (no gateway)")
            return

        if (
            switch_ip_from_db
            and gateway_from_db
            and switch_ip_from_db == gateway_from_db
        ):
            output = self._send_arp_command(self.connection, user_ip)
            arp_mac, ip_found = self._parse_arp_output(output, user_ip)

            if arp_mac and arp_mac in mac_from_l2 and ip_found:
                print(f"  ARP: OK (found at {self.host})")
            elif arp_mac:
                print(
                    f"  ARP: NOT MATCH (L2: {', '.join(mac_from_l2)} | local: {arp_mac})"
                )
            else:
                print("  ARP: not found on local switch")
            return

        self.check_gateway_l3()
        if self.gateway_ip:
            self._check_arp_with_route(self.gateway_ip, user_ip, mac_from_l2)
        else:
            print("  ARP: not found (no gateway)")

    def check_port_status(self, port):
        output = self.send_command(f"show ports {port}")
        res = re.search(r"\b\d+[M]\S+|(Li\S+.\S+)", output)
        print(f"  LINK STATUS: {res.group() if res else 'not defined'}")

    def check_mac_addresses(self, port):
        output = self.send_command(f"show fdb port {port}")
        res_mac = re.findall(
            r"^\s*\d+\s+\S+\s+((?:[A-F0-9]{2}[-]){5}[A-F0-9]{2})",
            output,
            re.MULTILINE | re.IGNORECASE,
        )
        if res_mac:
            mac_list = [mac.upper() for mac in res_mac]
            total = len(mac_list)
            type_match = re.search(r"(Dynamic|Permanent|Static)", output, re.IGNORECASE)
            mac_type = type_match.group(1) if type_match else "no result"
            if total > 4:
                first_four = mac_list[:4]
                print(f"  MAC: {', '.join(first_four)} (+{total - 4})")
            else:
                print(f"  MAC: {', '.join(mac_list)}")
            print(f"  PORT_SECURITY: {mac_type}")
            return mac_list
        else:
            print("  MAC: not found")
            return []

    def check_vlan_on_port(self, port):
        output = self.send_command(f"show vlan ports {port}")
        vlan_matches = re.findall(r"^\s*(\d+)\s+([X-])\s+([X-])", output, re.MULTILINE)
        if not vlan_matches:
            vlan_matches = re.findall(
                r"^\s*\d+(?::\d+)?\s+(\d+)\s+([X-])\s+([X-])",
                output,
                re.MULTILINE,
            )
        if vlan_matches:
            for vlan_id, untagged_col, tagged_col in vlan_matches:
                if untagged_col == "X" and tagged_col == "-":
                    print(f"  VLAN {vlan_id}: Untagged")
                elif untagged_col == "-" and tagged_col == "X":
                    print(f"  VLAN {vlan_id}: Tagged")
                elif untagged_col == "X" and tagged_col == "X":
                    print(f"  VLAN {vlan_id}: Both (Untagged & Tagged)")
                else:
                    print(f"  VLAN {vlan_id}: Not participating")
        else:
            print("  VLAN: no result")

    def check_dhcp_relay(self):
        output = self.send_command("show dhcp_relay")
        res_dhcp = re.search(r"R\S+\s\S+\s+[:].(\S+)", output)
        print(f"  DHCP_RELAY: {res_dhcp.group(1) if res_dhcp else 'not defined'}")

    def check_gateway_l3(self):
        output = self.send_command("show switch")
        res_def_gate = re.search(r"Default Gateway\s*:\s*(\S+)", output, re.IGNORECASE)
        if res_def_gate:
            self.gateway_ip = res_def_gate.group(1)
            print(f"  DEF_GATEWAY: {res_def_gate.group(1)}")
        else:
            print("  DEF_GATEWAY: not defined")

    def check_cpu(self):
        output = self.send_command("show utilization cpu")
        res_util_cpu = re.search(r"Five.*?(\d+\s*%)", output)
        print(f"  UTIL_CPU: {res_util_cpu.group(1) if res_util_cpu else 'not defined'}")

    def check_errors_port(self, port):
        output = self.send_command(f"show error ports {port}")
        res_error_ports = re.search(r"CRC Error\s+(\d+)", output)
        print(
            f"  ERRORS PORT: {res_error_ports.group(1) if res_error_ports else 'not defined'}"
        )

    def check_packet_port(self, port):
        output = self.send_command(f"show packet ports {port}")
        matches = re.findall(r"(?:RX|TX) Bytes.*?\d+\s+(\d+)", output, re.IGNORECASE)
        rx_bytes = int(matches[0]) if len(matches) > 0 else 0
        tx_bytes = int(matches[1]) if len(matches) > 1 else 0
        rx_mbps = round(rx_bytes * 8 / 1000000, 1)
        tx_mbps = round(tx_bytes * 8 / 1000000, 1)
        print(
            f"  PACKETS PORT: RX {rx_bytes} bytes ({rx_mbps} Mbs) | TX {tx_bytes} bytes ({tx_mbps} Mbs)"
        )

    def check_cable_diagnostic(self, port):
        prompt = self.connection.find_prompt()
        if "DGS-1210" in prompt or "1210" in prompt:
            cmd = f"cable diagnostic port {port}"
        else:
            cmd = f"cable_diag ports {port}"
        output = self.send_command(cmd, read_timeout=3)

        cab_diag_port = re.search(
            r"Link (?:Up|Down)\s+([^\n]+(?:\s+Pair\s?\d+.?(?:OK|OPEN|SHORT|CROSSTALK|SHUTDOWN)(?:\s+at\s+\d+\s+М)?[^\n]*)*)",
            output,
            re.DOTALL | re.IGNORECASE,
        )

        if cab_diag_port:
            result = cab_diag_port.group(1)
            result = re.sub(r'\s+\d+(?=\s+Pair|\s*$)', '', result)
            result = re.sub(r'\s+', ' ', result)
            print(f"  CABLE DIAG: {result}")
        else:
            print("  CABLE DIAG: no result")

    def check_len_log(self, port):
        self.connection.write_channel("show log\n")
        time.sleep(0.5)
        output = self.connection.read_channel()
        self.connection.write_channel("\x03")
        self.connection.write_channel("\n")
        pattern = rf"[Pp]ort\s+{port}\b.*?(?:link up|link down)"
        res_log = re.findall(pattern, output, re.IGNORECASE)
        if res_log:
            print(f"  LOGS: port {port} found {len(res_log)} times")
        else:
            print(f"  LOGS: port {port} not found in logs")

    def get_model(self):
        output = self.send_command("show switch")
        if "DGS-1210" in output:
            return "1210"
        elif "DGS-3120" in output:
            return "3120"
        elif "DGS-3000" in output:
            return "3000"
        return "unknown"

    def check_access_profile(self, port):
        output = self.send_command("show access_profile", read_timeout=10)
        model = self.get_model()
        payload = None
        source_mac = None

        if model == "3120" or model == "3000":
            blocks = re.split(r"(?=Rule ID\s*:)", output)
            for block in blocks:
                if re.search(rf"Ports:\s*{port}\b", block):
                    if "Deny" in block:
                        mac_match = re.search(
                            r"Source MAC\s*:\s*((?:[0-9A-F]{2}[-]){5}[0-9A-F]{2})",
                            block,
                            re.IGNORECASE,
                        )
                        if mac_match and mac_match.group(1) != "00-00-00-00-00-00":
                            source_mac = mac_match.group(1)
                    elif "Permit" in block and "offset_chunk_2" not in block:
                        match = re.search(
                            r"offset_chunk_1.*?value\s*:\s*(0x[0-9A-F]+)",
                            block,
                            re.IGNORECASE,
                        )
                        if match:
                            payload = match.group(1)
                            break
        elif model == "1210":
            blocks = re.split(r"(?=Access ID:)", output)
            for block in blocks:
                if re.search(rf"Ports:\s*{port}\b", block):
                    if "Deny" in block:
                        mac_match = re.search(
                            r"Source MAC\s*:\s*((?:[0-9A-F]{2}[-]){5}[0-9A-F]{2})",
                            block,
                            re.IGNORECASE,
                        )
                        if mac_match and mac_match.group(1) != "00-00-00-00-00-00":
                            source_mac = mac_match.group(1)
                    elif "Permit" in block and "UDF 2" not in block:
                        match = re.search(
                            r"UDF 1\s+Filter Value = (0x[0-9A-F]+)",
                            block,
                            re.IGNORECASE,
                        )
                        if match:
                            payload = match.group(1)
                            break

        if payload:
            clean = payload.replace("0x", "")
            if len(clean) == 8:
                ip = ".".join(str(int(clean[i : i + 2], 16)) for i in range(0, 8, 2))
                print(f"  ACL PAYLOAD (port {port}): {payload} -> {ip}")
            else:
                print(f"  ACL PAYLOAD (port {port}): {payload}")
        else:
            print(f"  ACL PAYLOAD (port {port}): not found")

        if source_mac:
            print(f"  ACL SOURCE MAC (port {port}): {source_mac}")
