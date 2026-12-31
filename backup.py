"""Create a local SQLite snapshot without active login sessions."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3


def backup(source: Path, folder: Path) -> Path:
    source = source.resolve(strict=True)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / (datetime.now().strftime('studio-%Y%m%d-%H%M%S-%f') + '.db')
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src, \
            closing(sqlite3.connect(str(path))) as dest:
        src.backup(dest)
        dest.execute('PRAGMA journal_mode=DELETE')
        dest.execute('PRAGMA secure_delete=ON')
        with dest:
            dest.execute('DELETE FROM sessions')
        if dest.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('备份未通过一致性检查，请保留原数据库。')
    return path


if __name__ == '__main__':
    data = Path(__file__).resolve().parent / 'data'
    print(backup(data / 'studio.db', data / 'backups'))
