"""TestHub service manager for macOS and Linux. Run via ./testhub.sh."""
import argparse
import fcntl
import http.client
import json
import math
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

try:
    import psutil
except ImportError:
    sys.exit('缺少 psutil，请在虚拟环境中执行 python -m pip install -r requirements.txt。')

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / '.local' / 'run'
STATE = RUN / 'services.json'
LOGS = ROOT / '.local' / 'logs' / 'full'
HOST = '127.0.0.1'
PORTS = {'backend': 8000, 'frontend': 3000}
PATHS = {'backend': '/api/docs/', 'frontend': '/'}
PYTHON = sys.executable


def environment():
    env = dict(os.environ, DJANGO_SETTINGS_MODULE='backend.settings', PYTHONUNBUFFERED='1',
               TESTHUB_BACKEND_URL=f"http://{HOST}:{PORTS['backend']}")
    # Celery's environment overrides take precedence over the Django REDIS_URL we check.
    for key in ('CELERY_BROKER_URL', 'CELERY_BROKER_READ_URL', 'CELERY_BROKER_WRITE_URL',
                'CELERY_RESULT_BACKEND'):
        env.pop(key, None)
    return env


def commands():
    return {
        'backend': [PYTHON, '-m', 'daphne', '-b', HOST, '-p', str(PORTS['backend']),
                    'backend.asgi:application'],
        'frontend': ['node', 'node_modules/vite/bin/vite.js', '--host', HOST,
                     '--port', str(PORTS['frontend']), '--strictPort'],
        'worker': [PYTHON, '-m', 'celery', '-A', 'backend', 'worker', '--loglevel=info',
                   '--pool=solo', '--concurrency=1'],
        'scheduler': [PYTHON, 'manage.py', 'run_all_scheduled_tasks'],
    }


@contextmanager
def locked(wait=False):
    RUN.mkdir(parents=True, exist_ok=True)
    with (RUN / 'services.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('已有管理命令正在执行，请稍后重试。')
        yield


def load(path=None):
    path = path or STATE
    if not path.exists():
        return {'mode': 'full', 'services': {}}
    try:
        state = json.loads(path.read_text())
        # Upgrade a stopped instance without trusting PIDs from a different service layout.
        if state['mode'] == 'local' and state['services'] == {}:
            return {'mode': 'full', 'services': {}}
        if state['mode'] != 'full':
            raise ValueError
        allowed = commands()
        seen = set()
        for name, info in state['services'].items():
            pid, created = info['pid'], info['created']
            if (name not in allowed or type(pid) is not int or not 1 < pid < 2**31
                    or pid in seen or type(created) not in (int, float)
                    or not math.isfinite(created) or created <= 0):
                raise ValueError
            seen.add(pid)
        return state
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise SystemExit(f'状态文件无效，请人工核实进程和 {path}。')


def save(state, path=None):
    path = path or STATE
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(path)


def service_dir(name):
    return ROOT / 'frontend' if name == 'frontend' else ROOT


def running(state, name):
    # A copied state file can contain valid PID/time pairs from a different checkout.
    info = state['services'].get(name)
    if info:
        try:
            process = psutil.Process(info['pid'])
            if (process.create_time() == info['created'] and os.getsid(process.pid) == process.pid
                    and process.status() != psutil.STATUS_ZOMBIE
                    and Path(process.cwd()).resolve() == service_dir(name).resolve()
                    and process.cmdline()[1:] == commands()[name][1:]):
                return process
        except (psutil.NoSuchProcess, ProcessLookupError):
            pass
    return None


def responds(name):
    conn = http.client.HTTPConnection(HOST, PORTS[name], timeout=2)
    try:
        conn.request('GET', PATHS[name])
        return 200 <= conn.getresponse().status < 400
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def status(state):
    print('TestHub [full]')
    healthy = True
    for name in commands():
        proc = running(state, name)
        message = f'运行中 PID {proc.pid}' if proc else '已停止'
        if name in PATHS:
            if proc and not responds(name):
                healthy = False
                message = f'HTTP 异常 PID {proc.pid}'
            message += f'  http://{HOST}:{PORTS[name]}{PATHS[name]}'
        print(f'{name:10} {message}')
        if not proc:
            healthy = False
    return healthy


def check_runtime(state):
    print('检查 TestHub 环境…', flush=True)
    for name, port in PORTS.items():
        if running(state, name):
            continue
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
            except OSError as exc:
                raise SystemExit(f'{name} 端口 {port} 无法使用 ({exc})，请检查占用。')
    if not shutil.which('node') or not (ROOT / 'frontend/node_modules/vite/bin/vite.js').is_file():
        raise SystemExit('请安装 Node.js 并执行 cd frontend && npm ci。')
    version = subprocess.check_output(['node', '-p', 'process.versions.node'], text=True).strip()
    major, minor, *_ = map(int, version.split('.'))
    if not (major == 20 and minor >= 19 or (major, minor) >= (22, 12)):
        raise SystemExit(f'Node.js {version} 版本过低，请使用 20.19+ (20.x) 或 22.12+。')
    print(f'Python {sys.version.split()[0]} · Node.js {version}', flush=True)


def check_django():
    setup = [PYTHON, '-m', 'scripts.testhub_setup']
    # Skip PerfTestingConfig.ready() recovery during diagnostics and migration checks.
    env = dict(environment(), RUN_MAIN='false')
    subprocess.run(setup, cwd=ROOT, env=env, check=True, timeout=60)
    print('环境检查通过。', flush=True)


def wait_stopped(processes, timeout):
    # A different foreground parent may still need to reap an already exited child.
    deadline = time.monotonic() + timeout
    while processes and time.monotonic() < deadline:
        _, processes = psutil.wait_procs(processes, timeout=0.2)
        live = []
        for proc in processes:
            try:
                if proc.status() != psutil.STATUS_ZOMBIE:
                    live.append(proc)
            except psutil.NoSuchProcess:
                pass
        processes = live
    return processes


def shutdown(leaders):
    processes = []
    helpers = []
    for proc in leaders:
        if proc is None:
            continue
        # Include Vite helpers, but leave deliberately detached test executions alone.
        try:
            for child in proc.children(recursive=True):
                try:
                    if os.getpgid(child.pid) == proc.pid:
                        helpers.append(child)
                except ProcessLookupError:
                    pass
            proc.terminate()
            processes.append(proc)
        except psutil.NoSuchProcess:
            pass
    alive = wait_stopped(processes + helpers, 1)
    for proc in alive:
        if proc in helpers:
            try:
                proc.terminate()
            except psutil.NoSuchProcess:
                pass
    alive = wait_stopped(alive, 9)
    for proc in alive:
        try:
            proc.kill()
        except psutil.NoSuchProcess:
            pass
    if wait_stopped(alive, 3):
        raise SystemExit('部分服务未能停止，请运行 ./testhub.sh status 检查。')


def shutdown_managed(state):
    shutdown([running(state, name) for name in reversed(state['services'])])


def stop(state):
    shutdown_managed(state)
    state['services'].clear()
    save(state)
    print('TestHub 已停止。', flush=True)


def wait_ready(children, offsets, names):
    pending = set(names)
    deadline = time.monotonic() + 60
    while pending:
        for name, child in children.items():
            if child.poll() is not None:
                raise SystemExit(f'{name} 提前退出，请查看 {LOGS}/{name}.log')
        for name in list(pending):
            if name in PATHS:
                if responds(name):
                    pending.remove(name)
            else:
                # Only inspect this launch, never a previous worker's ready line.
                marker = ' ready.' if name == 'worker' else '开始检查任务'
                with (LOGS / f'{name}.log').open('rb') as log:
                    log.seek(offsets[name])
                    if marker.encode() in log.read():
                        pending.remove(name)
        if pending and time.monotonic() > deadline:
            raise SystemExit(f'{", ".join(pending)} 启动超时，请查看 {LOGS}')
        time.sleep(0.25)


def start():
    LOGS.mkdir(parents=True, exist_ok=True)
    state = {'mode': 'full', 'services': {}}
    pending = RUN / 'starting.json'
    children = {}
    offsets = {}
    services = commands()
    # Do not consume jobs or dispatch schedules when the web services fail to boot.
    stages = [('backend', 'frontend'), ('worker',), ('scheduler',)]
    try:
        for names in stages:
            for name in names:
                env = environment()
                if name == 'worker':
                    env['NOSETPS'] = '1'  # Keep Celery's command line available for ownership checks.
                with (LOGS / f'{name}.log').open('ab') as log:
                    offsets[name] = log.tell()
                    proc = psutil.Popen(services[name], cwd=service_dir(name), env=env,
                                        start_new_session=True, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT)
                    children[name] = proc
                state['services'][name] = {'pid': proc.pid, 'created': proc.create_time()}
                save(state, pending)
            wait_ready(children, offsets, names)
        if not status(state):
            raise SystemExit('服务就绪检查失败。')
        pending.replace(STATE)
        return children
    except BaseException:
        shutdown(reversed(children.values()))
        pending.unlink(missing_ok=True)
        raise


def foreground(children):
    print('按 Ctrl+C 停止服务。', flush=True)
    interrupted = False
    try:
        while all(p.poll() is None for p in children.values()):
            time.sleep(0.5)
    except KeyboardInterrupt:
        interrupted = True
    # Another command may already have stopped or replaced the foreground instance.
    with locked(wait=True):
        state = load()
        if any(state['services'].get(name) == {'pid': p.pid, 'created': p.create_time()}
               for name, p in children.items()):
            stop(state)
            if not interrupted:
                raise SystemExit('服务意外退出，请检查日志。')


def parse_args():
    parser = argparse.ArgumentParser(prog='./testhub.sh', description='TestHub 本机服务管理',
                                     epilog='需要 PostgreSQL 和 Redis。')
    actions = parser.add_subparsers(dest='action', required=True)
    for action, description in (
        ('start', '启动前端、后端、Worker 和调度器'),
        ('restart', '检查环境并重启所有服务'),
        ('doctor', '检查依赖、端口和 Django 配置'),
    ):
        sub = actions.add_parser(action, help=description)
        # Keep existing scripts using an explicit 'full' argument working.
        sub.add_argument('mode', nargs='?', choices=('full',), help=argparse.SUPPRESS)
        if action != 'doctor':
            sub.add_argument('--foreground', action='store_true', help='前台运行，Ctrl+C 停止')
    actions.add_parser('status', help='查看服务进程和访问地址')
    actions.add_parser('stop', help='停止当前项目管理的服务')
    logs = actions.add_parser('logs', help='查看日志，可用 -f 跟踪')
    logs.add_argument('service', nargs='?', choices=commands())
    logs.add_argument('-f', '--follow', action='store_true')
    logs.add_argument('-n', '--lines', type=int, default=50)
    logs.add_argument('--mode', choices=('full',), help=argparse.SUPPRESS)
    return parser.parse_args()


def main():
    args = parse_args()
    if args.action == 'logs':
        names = [args.service] if args.service else commands()
        files = [LOGS / f'{name}.log' for name in names]
        files = [str(path) for path in files if path.exists()]
        if args.lines < 0:
            raise SystemExit('日志行数不能为负数。')
        if not files:
            raise SystemExit('没有对应日志。')
        os.execvp('tail', ['tail', '-n', str(args.lines)] + (['-f'] if args.follow else []) + files)

    with locked():
        state = load()
        pending = RUN / 'starting.json'
        if pending.exists():
            if args.action != 'stop':
                raise SystemExit('上次启动异常中断，请先执行 ./testhub.sh stop 清理。')
            shutdown_managed(load(pending))
            pending.unlink()
        if args.action == 'status':
            return 0 if status(state) else 1
        if args.action == 'stop':
            stop(state)
            return 0
        active = any(running(state, name) for name in state['services'])
        if active and args.action == 'start':
            if status(state):
                if args.foreground:
                    raise SystemExit('已有服务运行，如需前台运行请使用 ./testhub.sh restart --foreground。')
                return 0
            raise SystemExit('部分服务异常，请执行 ./testhub.sh restart。')
        check_runtime(state)
        check_django()
        if args.action == 'doctor':
            return 0
        if active:
            stop(state)
        children = start()
    if args.foreground:
        foreground(children)
    return 0


if __name__ == '__main__':
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (OSError, psutil.Error, subprocess.SubprocessError) as exc:
        sys.exit(f'管理命令失败：{exc}')
