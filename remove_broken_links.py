import os
import sys
from pathlib import Path
from collections import defaultdict

try:
    from win32com.client import Dispatch
    COM_AVAILABLE = True
except ImportError:
    COM_AVAILABLE = False

SHORTCUT_EXTS = {'.lnk', '.url'}


def resolve_lnk(path: str) -> str | None:
    if not COM_AVAILABLE:
        return None
    try:
        sh = Dispatch('WScript.Shell')
        sc = sh.CreateShortcut(path)
        return sc.TargetPath or None
    except Exception:
        return None


def resolve_url(path: str) -> str | None:
    import configparser
    cfg = configparser.ConfigParser()
    try:
        cfg.read(path, encoding='utf-8')
        return cfg.get('InternetShortcut', 'URL', fallback=None)
    except Exception:
        return None


def get_target(path: str) -> str | None:
    ext = Path(path).suffix.lower()
    if ext == '.lnk':
        target = resolve_lnk(path)
        if target is None and not COM_AVAILABLE:
            try:
                with open(path, 'rb') as f:
                    data = f.read()
                text = data.decode('utf-16-le', errors='ignore')
                for token in text.split('\x00'):
                    token = token.strip()
                    if len(token) > 3 and (token[1:3] == ':\\' or token.startswith('\\\\')):
                        return token
            except Exception:
                pass
        return target
    elif ext == '.url':
        return resolve_url(path)
    return None


def target_exists(target: str) -> bool:
    if not target:
        return False
    if target.lower().startswith(('http://', 'https://', 'ftp://')):
        return True
    expanded = os.path.expandvars(target)
    if Path(expanded).exists():
        return True
    parts = expanded.split('"')
    if len(parts) >= 2 and Path(parts[1]).exists():
        return True
    first = expanded.split()[0] if expanded.split() else ''
    return bool(first and Path(first).exists())


def normalize_target(target: str) -> str:
    t = os.path.expandvars(target).strip().lower()
    # Strip surrounding quotes
    t = t.strip('"').strip("'")
    # Normalize slashes
    t = t.replace('/', '\\')
    # Strip trailing slashes
    return t.rstrip('\\')


def scan_shortcuts(directory: str) -> list[dict]:
    shortcuts = []
    for entry in os.scandir(directory):
        if not entry.is_file(follow_symlinks=False):
            continue
        if Path(entry.name).suffix.lower() not in SHORTCUT_EXTS:
            continue
        stat = entry.stat()
        shortcuts.append({
            'path': entry.path,
            'name': entry.name,
            'target': get_target(entry.path),
            'ctime': stat.st_ctime,
        })
    return shortcuts


def find_broken(shortcuts: list[dict]) -> set[str]:
    return {s['path'] for s in shortcuts if not target_exists(s['target'] or '')}


def find_duplicates(shortcuts: list[dict], broken: set[str]) -> set[str]:
    # Group valid shortcuts by normalized target
    groups = defaultdict(list)
    for s in shortcuts:
        if s['path'] in broken or not s['target']:
            continue
        key = normalize_target(s['target'])
        groups[key].append(s)

    to_remove = set()
    for key, group in groups.items():
        if len(group) < 2:
            continue
        # Keep newest (highest ctime), remove the rest
        group.sort(key=lambda x: x['ctime'], reverse=True)
        for s in group[1:]:
            to_remove.add(s['path'])
    return to_remove


def remove_shortcuts(paths: set[str], label: str, dry_run: bool) -> tuple[int, int]:
    removed, errors = 0, 0
    for p in sorted(paths):
        name = Path(p).name
        if dry_run:
            print(f'[{label}] {name}')
        else:
            try:
                os.remove(p)
                print(f'[{label}] {name}')
                removed += 1
            except PermissionError as e:
                print(f'[Error] {name}: {e}')
                errors += 1
    return removed, errors


def run(directory: str, dry_run: bool = False) -> None:
    shortcuts = scan_shortcuts(directory)
    broken = find_broken(shortcuts)
    duplicates = find_duplicates(shortcuts, broken)

    action = 'Would remove' if dry_run else 'Removing'

    if broken:
        print(f'\n{action} {len(broken)} broken shortcut(s):')
        r_b, e_b = remove_shortcuts(broken, 'Broken', dry_run)
    else:
        print('\nNo broken shortcuts found.')
        r_b, e_b = 0, 0

    if duplicates:
        print(f'\n{action} {len(duplicates)} duplicate shortcut(s) (keeping newest per target):')
        r_d, e_d = remove_shortcuts(duplicates, 'Duplicate', dry_run)
    else:
        print('No duplicate shortcuts found.')
        r_d, e_d = 0, 0

    total_r = (0 if dry_run else r_b + r_d)
    total_e = e_b + e_d
    ok = len(shortcuts) - len(broken) - len(duplicates)
    print(f'\nDone. Removed: {total_r} | OK: {ok} | Errors: {total_e}')


if __name__ == '__main__':
    dry_run = '--dry-run' in sys.argv or '-n' in sys.argv

    desktop = Path.home() / 'Desktop'
    directory = next((a for a in sys.argv[1:] if not a.startswith('-')), str(desktop))

    if not COM_AVAILABLE:
        print('[Warning] pywin32 not installed. .lnk resolution may be limited. Install with: pip install pywin32')

    print(f'[{"Dry run - " if dry_run else ""}Scanning] {directory}')
    run(directory, dry_run)