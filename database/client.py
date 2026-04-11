import os
import pymysql.cursors

class DatabaseClient:
    def __init__(self, cfg=None):
        if cfg is None:
            self.cfg = {
                "host": os.getenv("DB_HOST"),
                "database": os.getenv("DB_NAME"),
                "user": os.getenv("DB_USER"),
                "password": os.getenv("DB_PASSWORD"),
                "charset": os.getenv("DB_CHARSET", "cp1251"),
            }
        else:
            self.cfg = cfg
        self.connection = None

    def connect(self):
        try:
            self.connection = pymysql.connect(
                host=self.cfg["host"],
                user=self.cfg["user"],
                password=self.cfg["password"],
                db=self.cfg["database"],
                charset=self.cfg["charset"],
                cursorclass=pymysql.cursors.DictCursor,
            )
            return True
        except pymysql.Error as e:
            print(f"Database connection error: {e}")
            return False

    def close(self):
        if self.connection:
            self.connection.close()

    def get_user_by_number(self, number):
        results = []
        try:
            with self.connection.cursor() as cursor:
                sql = "SELECT PortP, SwitchP, IP, Masck, gate, Add_IP, dhcp_type FROM users WHERE number = %s"
                cursor.execute(sql, (number,))
                rows = cursor.fetchall()

                for row in rows:
                    user_data = {
                        "switch_name": None,
                        "port": row.get("PortP") or "",
                        "switch": row.get("SwitchP") or "",
                        "masck": row.get("Masck") or "",
                        "ip": row.get("IP") or "",
                        "gate": row.get("gate") or "",
                        "add_ip": row.get("Add_IP") or "",
                        "dhcp_type": row.get("dhcp_type") or "",
                    }
                    results.append(user_data)
        except pymysql.Error as e:
            print(f"Query error: {e}")
        return results

    def get_switch_name_by_ip(self, ip_address):
        try:
            with self.connection.cursor() as cursor:
                sql = "SELECT name FROM switches WHERE IP LIKE %s"
                cursor.execute(sql, (f"{ip_address}%",))
                row = cursor.fetchone()
                return row.get("name") if row else None
        except pymysql.Error as e:
            print(f"Switch name query error: {e}")
            return None
