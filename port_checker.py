from dotenv import load_dotenv
from switch_client.client import NetmikoSwitch
from database.client import DatabaseClient
import os
import sys

load_dotenv()

def main():
    switch_ip = os.getenv("SWITCH_IP")
    port = os.getenv("PORT")
    user_ip = os.getenv("USER_IP")
    gateway_from_db = os.getenv("GATEWAY")
    add_ip = os.getenv("ADD_IP")
    user_number = os.getenv("USER_NUMBER")

    if not switch_ip or not port:
        print("Error: SWITCH_IP and PORT must be set")
        sys.exit(1)

    db = DatabaseClient()
    if not db.connect():
        print("Database connection error")
        sys.exit(1)

    switch_name = db.get_switch_name_by_ip(switch_ip)
    db.close()

    switch = NetmikoSwitch(
        host=switch_ip,
        username=os.getenv("SWITCH_USERNAME"),
        password=os.getenv("SWITCH_PASSWORD"),
    )

    if switch.connect():
        switch.check_port_status(port)
        mac_list = switch.check_mac_addresses(port)
        switch.check_vlan_on_port(port)
        switch.check_len_log(port)
        switch.check_dhcp_relay()
        switch.check_gateway_l3()
        switch.check_cpu()
        switch.check_errors_port(port)
        switch.check_packet_port(port)
        switch.check_cable_diagnostic(port)
        switch.check_access_profile(port)
        switch.check_arp(user_ip, mac_list, switch_ip, gateway_from_db, add_ip)
        switch.disconnect()
    else:
        print("Failed to connect to switch")
        sys.exit(1)

if __name__ == "__main__":
    main()
