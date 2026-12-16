"""Build self-contained Labfolio macOS previews without executing target binaries."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import plistlib
import tarfile
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import conversation_skill
from desk_update import VERSION

SOURCE = Path(__file__).resolve().parents[1]
DIST = SOURCE.parent / 'dist'
RUNTIMES = {
    'arm64': ('aarch64', '608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255'),
    'x86_64': ('x86_64', 'c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995'),
}
WHEELS = {
    'pyobjc_core': '765b97dea6b87ec4612b3212258024d8496ea23517c95a1c5f0735f96b7fd529',
    'pyobjc_framework_cocoa': '806de56f06dfba8f301a244cce289d54877c36b4b19818e3b53150eb7c2424d0',
    'pyobjc_framework_webkit': '1a6e6f64ca53c4953f17e808ecac11da288d9a6ade738156ba161732a5e0c96a',
    'pyobjc_framework_quartz': '9ac806067541917d6119b98d90390a6944e7d9bd737f5c0a79884202327c9204',
    'pyobjc_framework_security': '2eb4ba6d8b221b9ad5d010e026247e8aa26ee43dcaf327e848340ed227d22d7e',
}
LAUNCHER = """#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/../Resources"
export TCL_LIBRARY="$PWD/python/lib/tcl9.0" TK_LIBRARY="$PWD/python/lib/tk9.0"
exec "$PWD/python/bin/python3.12" -E -s -B "$PWD/app/scripts/desktop.py"
"""


def dependency(cache, filename, digest, url, fetch):
    path = cache / filename
    if fetch and not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with urlopen(url(), timeout=120) as source:
            data = source.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError('下载文件校验失败 ' + filename)
        path.write_bytes(data)
    if not path.exists() or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('依赖缺失或校验失败，请核对缓存或使用 --fetch 获取缺少的文件 ' + filename)
    return path


def dependencies(arch, cache, fetch):
    cpu, digest = RUNTIMES[arch]
    base = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/'
    url = base + 'cpython-3.12.16%2B20261215-' + cpu + '-apple-darwin-install_only_stripped.tar.gz'
    runtime = dependency(cache, cpu + '.tar.gz', digest, lambda: url, fetch)
    with tarfile.open(runtime) as tar:
        for member in tar:
            name = member.name
            if not member.isfile() or not (name == 'python/bin/python3.12' or name.startswith('python/lib/')):
                continue
            if '/site-packages/' in name or '/__pycache__/' in name or name.endswith(('.pyc', '.a', '.ps1')):
                continue
            yield name, tar.extractfile(member).read(), bool(member.mode & 0o111)
    for package, digest in WHEELS.items():
        filename = package + '-11.1-cp312-cp312-macosx_10_13_universal2.whl'

        def wheel_url():
            with urlopen('https://pypi.org/pypi/' + package + '/11.1/json', timeout=30) as source:
                return next(x['url'] for x in json.load(source)['urls'] if x['filename'] == filename)

        with ZipFile(dependency(cache, filename, digest, wheel_url, fetch)) as wheel:
            for item in wheel.infolist():
                if not item.is_dir():
                    yield 'python/lib/python3.12/site-packages/' + item.filename, wheel.read(item), item.filename.endswith('.so')


def application():
    conversation_skill.bundle([*conversation_skill.MODULES, *conversation_skill.DOMAINS])
    files = [SOURCE/'SKILL.md', *sorted((SOURCE/'scripts').glob('*.py'))]
    for tree in ('references', 'assets'):
        files += sorted((SOURCE/tree).rglob('*'))
    for path in files:
        if path.is_symlink():
            raise ValueError('不打包符号链接 ' + str(path))
        if path.is_file() and path.name not in ('build_desktop.py', 'build_macos.py', '.DS_Store'):
            yield 'app/' + path.relative_to(SOURCE).as_posix(), path.read_bytes(), False


def build(output, arch, browser, payload):
    name = 'Labfolio HTML' if browser else 'Labfolio'
    mode = 'html' if browser else 'desktop'
    target = output / f'Labfolio-{VERSION}-macOS-{arch}-{mode}.zip'
    manifest = dict(CFBundleExecutable='Labfolio', CFBundlePackageType='APPL',
        CFBundleName=name, CFBundleDisplayName=name, CFBundleDevelopmentRegion='zh_CN',
        CFBundleIdentifier='org.labfolio.'+mode, CFBundleShortVersionString=VERSION,
        CFBundleVersion=VERSION, LSMinimumSystemVersion='13.0', NSHighResolutionCapable=True,
        NSDesktopFolderUsageDescription='在桌面生成和更新实验工作台.html。',
        NSDocumentsFolderUsageDescription='打开您选择的实验项目和附件。')
    launcher = LAUNCHER.rstrip() + (' --browser\n' if browser else '\n')
    with ZipFile(target.with_suffix('.tmp'), 'w', ZIP_DEFLATED) as z:
        def add(path, data, executable=False):
            parts = PurePosixPath(path)
            if parts.is_absolute() or '..' in parts.parts or '\\' in path or path in z.NameToInfo:
                raise ValueError('压缩包路径冲突 ' + path)
            entry = ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = (0o100755 if executable else 0o100644) << 16
            entry.compress_type = ZIP_DEFLATED
            z.writestr(entry, data)

        root = name + '.app/Contents/'
        add(root+'Info.plist', plistlib.dumps(manifest))
        add(root+'MacOS/Labfolio', launcher.encode(), True)
        for path, data, executable in payload:
            add(root+'Resources/'+path, data, executable)
        add('使用说明.md', (SOURCE/'references/macos-guide.md').read_bytes())
    target.with_suffix('.tmp').replace(target)
    return sha256(target.read_bytes()).hexdigest() + '  ' + target.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true', help='下载缺少的固定版本依赖')
    parser.add_argument('--cache', type=Path, default=DIST/'macos-deps')
    parser.add_argument('--output', type=Path, default=DIST/'macos')
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=True)
    app = list(application())
    checksums = []
    for arch in RUNTIMES:
        payload = [*app, *dependencies(arch, options.cache, options.fetch)]
        for browser in (False, True):
            line = build(options.output, arch, browser, payload)
            checksums.append(line)
            print(line, flush=True)
    (options.output/'SHA256SUMS.txt').write_bytes(('\n'.join(checksums)+'\n').encode('ascii'))


if __name__ == '__main__':
    main()
