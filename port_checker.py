from dotenv import load_dotenv
from switch_client.client import NetmikoSwitch
from database.client import DatabaseClient
import os

load_dotenv()


def print_user_info(user):
    print(f"  IP_us:      {user['ip']}")
    print(f"  MASCK:      {user['masck']}")
    print(f"  GATEWAY:    {user['gate']}")
    print(f"  IP_switch:  {user['switch']}")
    print(f"  PORT:       {user['port']}")
    print(f"  ADD_ip:     {user['add_ip']}")
    print(f"  DHCP_type:  {user['dhcp_type']}")
    print()


def main():
    db = DatabaseClient()
    if not db.connect():
        print("Database connection error")
        return

    try:
        while True:
            number = input("\nuser number: ").strip()
            if number.lower() in ["exit", "quit", "q"]:
                print("Exit")
                break

            if not number:
                print("Enter number")
                continue

            users = db.get_user_by_number(number)
            if not users:
                print("User not found")
                continue

            user = users[0]
            switch_ip = user["switch"]
            port = user["port"]
            user_ip = user["ip"]
            gateway_from_db = user["gate"]
            add_ip = user["add_ip"]

            if not switch_ip or not port:
                print("No switch IP or port number")
                continue

            # ДОБАВЛЕНО: получение имени свитча
            switch_name = db.get_switch_name_by_ip(switch_ip)

            print()
            print_user_info(user)
            if switch_name:
                print(
                    f"  DIAGNOSTIC | switch: {switch_name} ({switch_ip}) | port: {port}"
                )
            else:
                print(f"  DIAGNOSTIC | switch: {switch_ip} | port: {port}")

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

    except KeyboardInterrupt:
        print("\nExit")
    finally:
        db.close()


if __name__ == "__port_cheker__":
    main()
