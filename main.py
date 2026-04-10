from netmiko import ConnectHandler
import cfg

# Параметры подключения к свитчу
device = {
    "device_type": "dlink_ds_telnet",
    "host": "10.139.64.89",  # IP твоего свитча
    "username": cfg.SWITCH_USERNAME,
    "password": cfg.SWITCH_PASSWORD,
}

print(f"Подключаюсь к {device['host']}...")

try:
    with ConnectHandler(**device) as conn:
        output = conn.send_command("show switch")
        print("\n=== show switch ===")
        print(output)
        print("\nУспешно!")
except Exception as e:
    print(f"Ошибка: {e}")
