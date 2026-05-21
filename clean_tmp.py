"""
cache_cleaner.py
Clears browser caches, thumbnail cache, recent files, prefetch, event logs,
DNS cache, and temp files.

Requirements: Windows, Python 3.8+, run as Administrator
Optional:     pip install pywin32  (for more reliable event log clearing)

Usage:
  python cache_cleaner.py [options]

  --all              Run all operations (default if no flags given)
  --browsers         Clear browser caches and history
  --thumbnails       Clear Windows thumbnail/icon cache
  --recent           Clear recent files and jump lists
  --prefetch         Clear prefetch files
  --eventlogs        Clear Windows event logs
  --dns              Flush DNS cache
  --temp             Clear temp file directories
  --ie               Clear IE/Legacy Edge WebCache
  --no-confirm       Skip confirmation prompts
"""

import os
import sys
import ctypes
import subprocess
import argparse
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# ── Constants ─────────────────────────────────────────────────────────────────

SYSTEM_ROOT = Path(os.environ.get('SystemRoot', 'C:/Windows'))
SYSTEM_DRIVE = os.environ.get('SystemDrive', 'C:')

SKIP_PROFILES = {'Public', 'Default', 'Default User', 'All Users'}

FIREFOX_CACHE_DIRS = {'cache2', 'startupCache', 'thumbnails', 'OfflineCache', 'safebrowsing'}

FIREFOX_DATA_FILES = {
    'places.sqlite',
    'formhistory.sqlite',
    'downloads.sqlite',
    'webappsstore.sqlite',
    'content-prefs.sqlite',
    'storage.sqlite',
    'sessionstore.jsonlz4',
    'sessionstore-backups',
}

CHROMIUM_BROWSERS = {
    'Chrome':   'AppData/Local/Google/Chrome/User Data',
    'Brave':    'AppData/Local/BraveSoftware/Brave-Browser/User Data',
    'Edge':     'AppData/Local/Microsoft/Edge/User Data',
    'Opera':    'AppData/Roaming/Opera Software/Opera Stable',
    'Vivaldi':  'AppData/Local/Vivaldi/User Data',
    'Chromium': 'AppData/Local/Chromium/User Data',
}

CHROMIUM_SUBDIRS = [
    'Cache', 'Code Cache', 'GPUCache', 'Media Cache',
    'ShaderCache', 'Service Worker/CacheStorage',
    'Service Worker/ScriptCache',
]

CHROMIUM_HISTORY_FILES = [
    'History', 'History-journal',
    'Visited Links',
    'Web Data', 'Web Data-journal',
    'Thumbnails', 'Thumbnails-journal',
    'Top Sites', 'Top Sites-journal',
    'Network Action Predictor', 'Network Action Predictor-journal',
    'Shortcuts', 'Shortcuts-journal',
    'Last Session', 'Last Tabs',
    'Current Session', 'Current Tabs',
    'Last Favicons',
]

FIREFOX_PROFILE_ROOTS = [
    'AppData/Local/Mozilla/Firefox/Profiles',
    'AppData/Roaming/Mozilla/Firefox/Profiles',
]

EVENT_LOGS = [
    'Application',
    'Security',
    'System',
    'Setup',
    'Microsoft-Windows-DNS-Client/Operational',
    'Microsoft-Windows-Windows Firewall With Advanced Security/Firewall',
    'Microsoft-Windows-TaskScheduler/Operational',
    'Microsoft-Windows-PowerShell/Operational',
]

# ── Helpers ───────────────────────────────────────────────────────────────────

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate():
    ctypes.windll.shell32.ShellExecuteW(
        None, 'runas', sys.executable, ' '.join(f'"{a}"' for a in sys.argv), None, 1
    )
    sys.exit(0)


def log(tag: str, message: str):
    print("ready")
    # print(f"[{tag}] {message}")


def fmt_size(n: int) -> str:
    if n >= 1024 ** 3:
        return f"{n / 1024**3:.2f}GB"
    if n >= 1024 ** 2:
        return f"{n / 1024**2:.1f}MB"
    if n >= 1024:
        return f"{n / 1024:.1f}KB"
    return f"{n}B"


def get_user_profiles() -> list[Path]:
    users_root = Path(SYSTEM_DRIVE) / 'Users'
    if not users_root.exists():
        return []
    return [p for p in users_root.iterdir() if p.is_dir() and p.name not in SKIP_PROFILES]


def safe_remove_file(path: Path) -> int:
    try:
        size = path.stat().st_size
        path.unlink(missing_ok=True)
        return size
    except Exception:
        return 0


def safe_remove_dir(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    try:
        for item in path.rglob('*'):
            if item.is_file() or item.is_symlink():
                total += safe_remove_file(item)
        for item in sorted(path.rglob('*'), reverse=True):
            if item.is_dir():
                try:
                    item.rmdir()
                except Exception:
                    pass
    except Exception:
        pass
    return total


def safe_remove(path: Path) -> int:
    if not path.exists():
        return 0
    return safe_remove_file(path) if path.is_file() else safe_remove_dir(path)

# ── Cleaners ─────────────────────────────────────────────────────────────────

def clear_chromium_browser(user_profile: Path, browser: str, data_root: str) -> int:
    total = 0
    base = user_profile / data_root
    if not base.exists():
        return 0

    profile_dirs = [base / 'Default']
    profile_dirs += list(base.glob('Profile *'))
    profile_dirs += list(base.glob('Guest Profile'))

    for pdir in profile_dirs:
        if not pdir.is_dir():
            continue
        for subdir in CHROMIUM_SUBDIRS:
            total += safe_remove(pdir / subdir)
        for fname in CHROMIUM_HISTORY_FILES:
            total += safe_remove(pdir / fname)

    return total


def clear_firefox_profiles(root: Path) -> int:
    if not root.exists():
        return 0
    total = 0
    for pdir in root.iterdir():
        if not pdir.is_dir():
            continue
        for name in FIREFOX_CACHE_DIRS:
            total += safe_remove(pdir / name)
        for name in FIREFOX_DATA_FILES:
            total += safe_remove(pdir / name)
        total += safe_remove(pdir / 'sessionstore-backups')
    return total


def clear_browser_caches() -> int:
    log('Start', 'Clearing browser caches...')
    total = 0
    profiles = get_user_profiles()

    for user_profile in profiles:
        for browser, data_root in CHROMIUM_BROWSERS.items():
            cleared = clear_chromium_browser(user_profile, browser, data_root)
            if cleared:
                log('Cleared', f"{browser} ({user_profile.name}): {fmt_size(cleared)}")
                total += cleared

        for ff_root in FIREFOX_PROFILE_ROOTS:
            cleared = clear_firefox_profiles(user_profile / ff_root)
            if cleared:
                log('Cleared', f"Firefox ({user_profile.name}): {fmt_size(cleared)}")
                total += cleared

    log('Done', f"Browser caches total: {fmt_size(total)}")
    return total


def clear_thumbnail_cache() -> int:
    log('Start', 'Clearing Windows thumbnail/icon cache...')
    total = 0
    profiles = get_user_profiles()

    for profile in profiles:
        explorer_dir = profile / 'AppData/Local/Microsoft/Windows/Explorer'
        if not explorer_dir.exists():
            continue
        for f in explorer_dir.glob('thumbcache_*.db'):
            size = safe_remove_file(f)
            if size:
                log('Cleared', f"{profile.name}: {f.name} ({fmt_size(size)})")
                total += size
        for f in explorer_dir.glob('iconcache_*.db'):
            size = safe_remove_file(f)
            if size:
                log('Cleared', f"{profile.name}: {f.name} ({fmt_size(size)})")
                total += size

    log('Done', f"Thumbnail cache total: {fmt_size(total)}")
    return total


def clear_recent_files() -> int:
    log('Start', 'Clearing recent files and jump lists...')
    total = 0
    profiles = get_user_profiles()

    rel_paths = [
        'AppData/Roaming/Microsoft/Windows/Recent/AutomaticDestinations',
        'AppData/Roaming/Microsoft/Windows/Recent/CustomDestinations',
        'AppData/Roaming/Microsoft/Windows/Recent',
    ]

    for profile in profiles:
        for rel in rel_paths:
            total += safe_remove_dir(profile / rel)

    log('Done', f"Recent files total: {fmt_size(total)}")
    return total


def clear_prefetch() -> int:
    log('Start', 'Clearing prefetch...')
    total = safe_remove_dir(SYSTEM_ROOT / 'Prefetch')
    log('Done', f"Prefetch total: {fmt_size(total)}")
    return total


def clear_event_logs():
    log('Start', 'Clearing event logs...')
    for log_name in EVENT_LOGS:
        try:
            r = subprocess.run(
                ['wevtutil', 'cl', log_name],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                log('Cleared', f"Event log: {log_name}")
            else:
                log('Warning', f"Event log [{log_name}]: {(r.stderr or r.stdout).strip()}")
        except subprocess.TimeoutExpired:
            log('Warning', f"Event log [{log_name}]: timeout")
        except Exception as e:
            log('Error', f"Event log [{log_name}]: {e}")
    log('Done', 'Event logs cleared')


def flush_dns_cache():
    log('Start', 'Flushing DNS cache...')
    try:
        r = subprocess.run(['ipconfig', '/flushdns'], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            log('Done', 'DNS cache flushed')
        else:
            log('Warning', f"DNS: {(r.stderr or r.stdout).strip()}")
    except Exception as e:
        log('Error', f"DNS flush: {e}")


def clear_temp_files() -> int:
    log('Start', 'Clearing temp directories...')
    total = 0
    temp_paths = set()

    for var in ('TEMP', 'TMP'):
        val = os.environ.get(var)
        if val:
            temp_paths.add(Path(val))

    temp_paths.add(SYSTEM_ROOT / 'Temp')

    for profile in get_user_profiles():
        temp_paths.add(profile / 'AppData/Local/Temp')

    for path in temp_paths:
        cleared = safe_remove_dir(path)
        if cleared:
            log('Cleared', f"Temp {path}: {fmt_size(cleared)}")
            total += cleared

    log('Done', f"Temp files total: {fmt_size(total)}")
    return total


def clear_ie_legacy_cache() -> int:
    log('Start', 'Clearing IE/Legacy Edge WebCache...')
    total = 0
    ie_paths = [
        'AppData/Local/Microsoft/Windows/INetCache',
        'AppData/Local/Microsoft/Windows/WebCache',
        'AppData/Local/Microsoft/Windows/Temporary Internet Files',
        'AppData/Local/Microsoft/Internet Explorer/DOMStore',
        'AppData/Local/Microsoft/Internet Explorer/Recovery',
    ]
    for profile in get_user_profiles():
        for rel in ie_paths:
            total += safe_remove(profile / rel)
    log('Done', f"IE/Legacy cache total: {fmt_size(total)}")
    return total

# ── Entry Point ───────────────────────────────────────────────────────────────

def build_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='System cache and history cleaner')
    p.add_argument('--all',        action='store_true')
    p.add_argument('--browsers',   action='store_true')
    p.add_argument('--thumbnails', action='store_true')
    p.add_argument('--recent',     action='store_true')
    p.add_argument('--prefetch',   action='store_true')
    p.add_argument('--eventlogs',  action='store_true')
    p.add_argument('--dns',        action='store_true')
    p.add_argument('--temp',       action='store_true')
    p.add_argument('--ie',         action='store_true')
    p.add_argument('--no-confirm', action='store_true', help='Skip confirmation prompts')
    return p.parse_args()


def confirm(prompt: str, no_confirm: bool) -> bool:
    if no_confirm:
        return True
    resp = input(f"{prompt} [y/N]: ").strip().lower()
    return resp == 'y'


def main():
    args = build_args()

    if not is_admin():
        log('Warning', 'Not running as Administrator — re-launching elevated...')
        elevate()
        return

    run_all = args.all or not any([
        args.browsers, args.thumbnails, args.recent, args.prefetch,
        args.eventlogs, args.dns, args.temp, args.ie,
    ])

    # print('=' * 60)
    # print(' Cache and History Cleaner')
    # print('=' * 60)

    if not args.no_confirm:
        # print()
        # print('[Warning] This will permanently delete browser history, caches,')
        # print('          temp files, and other cached data. This cannot be undone.')
        # print()
        if not confirm('Continue?', False):
            # print('[Aborted]')
            sys.exit(0)
    # print()

    start = time.perf_counter()

    # ── Parallel phase (independent operations) ──────────────────────────────
    parallel_tasks = []
    if run_all or args.browsers:
        parallel_tasks.append(('browsers', clear_browser_caches))
    if run_all or args.thumbnails:
        parallel_tasks.append(('thumbnails', clear_thumbnail_cache))
    if run_all or args.recent:
        parallel_tasks.append(('recent', clear_recent_files))
    if run_all or args.temp:
        parallel_tasks.append(('temp', clear_temp_files))
    if run_all or args.ie:
        parallel_tasks.append(('ie', clear_ie_legacy_cache))

    if parallel_tasks:
        with ThreadPoolExecutor(max_workers=min(len(parallel_tasks), 5)) as ex:
            futures = {ex.submit(fn): name for name, fn in parallel_tasks}
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as e:
                    log('Error', f"{futures[fut]}: {e}")

    # ── Sequential phase (system-level ops) ───────────────────────────────────
    if run_all or args.prefetch:
        clear_prefetch()

    if run_all or args.dns:
        flush_dns_cache()

    if run_all or args.eventlogs:
        clear_event_logs()

    elapsed = time.perf_counter() - start
    # print()
    # print('=' * 60)
    log('Complete', f"Finished in {elapsed:.1f}s")
    # print('=' * 60)


if __name__ == '__main__':
    main()