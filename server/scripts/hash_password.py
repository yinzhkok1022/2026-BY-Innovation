"""生成管理口令哈希,填入 server/.env 的 ADMIN_PASSWORD_HASH。

用法(在 server/ 目录下):
    python scripts/hash_password.py [口令]
不带参数时交互式输入(不回显)。

示例输出:
    pbkdf2_sha256$600000$9f2c...$a1b2...
"""

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import hash_password  # noqa: E402


def main() -> None:
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = getpass.getpass("请输入要哈希的管理口令: ")
        confirm = getpass.getpass("再输入一次确认: ")
        if password != confirm:
            print("两次输入不一致,已退出")
            raise SystemExit(1)
    if not password:
        print("口令不能为空")
        raise SystemExit(1)
    print()
    print("把下面这行填入 server/.env(配置后可删除明文 ADMIN_PASSWORD):")
    print(f"ADMIN_PASSWORD_HASH={hash_password(password)}")


if __name__ == "__main__":
    main()
