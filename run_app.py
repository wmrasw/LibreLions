"""Convenience launcher: python run_app.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from app.main import main  # noqa: E402
except ModuleNotFoundError as exc:  # noqa: F841
    print('缺少依赖：' + str(exc), file=sys.stderr)
    print('请先双击 install.bat 安装依赖，或执行：pip install -r requirements.txt', file=sys.stderr)
    input('按回车退出...')
    sys.exit(1)

if __name__ == '__main__':
    sys.exit(main())
