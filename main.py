from netmiko import ConnectHandler
import cfg

# params for connect to sw
device = {
    "device_type": "dlink_ds_telnet",
    "host": "10.134.128.180",  # ip sw
    "username": cfg.SWITCH_USERNAME,
    "password": cfg.SWITCH_PASSWORD,
}

print(f"Connect to {device['host']}...")

try:
    with ConnectHandler(**device) as conn:
        output = conn.send_command("show switch")
        print("\n=== show switch ===")
        print(output)
        print("\nSuccessfull!")
except Exception as e:
    print(f"Error: {e}")
