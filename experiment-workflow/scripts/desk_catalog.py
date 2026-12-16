"""Build independent release assets and match installed trees against trusted catalogs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
from zipfile import ZipFile, ZIP_DEFLATED

import _common as C
import skill_store

TRIO = ('exp', 'experiment-workflow', 'expmodel')
SOURCE = 'https://github.com/kkkkkkunl/exp_helper/releases/download/'
SCOPES = {'desktop': 'program', 'workflow': 'project-or-user', 'skill': 'project'}


def number(version):
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,9}(?:.[0-9]{1,9}){1,3}', version):
        raise ValueError('需要稳定版数字版本号')
    parts = tuple(map(int, version.split('.')))
    return parts + (0,) * (4 - len(parts))


def files(base, members):
    for name in members:
        folder = base / name
        if not (folder / 'SKILL.md').is_file():
            raise ValueError('成员缺失 ' + name)
        for path in [folder, *sorted(folder.rglob('*'))]:
            if path.is_symlink() or getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('拒绝重定向目录或文件')
            if path.is_file() and not set(path.relative_to(base).parts) & {'.git', '__pycache__'} and path.suffix != '.pyc':
                yield path.relative_to(base).as_posix(), path


def fingerprint(base, members):
    rows = [(name, C.sha256_file(path)) for name, path in files(base, members)]
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def catalog(data, tag):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag) or data['schema'] != 1:
        raise ValueError('发行来源无效')
    result = []
    for row in data['components']:
        if row.get('draft') or row.get('prerelease') or '-' in row['version']:
            continue
        number(row['version'])
        key = row['id']
        kind = 'skill' if key.startswith('skill-') else key
        if (kind not in SCOPES or row['scope'] != SCOPES[kind]
                or not re.fullmatch(r'desktop|workflow|skill-[a-z0-9]+(?:-[a-z0-9]+)*', key)
                or row['url'] != SOURCE + tag + '/' + key + '.zip'
                or not all(re.fullmatch('[a-f0-9]{64}', row[k]) for k in ('sha256', 'fingerprint'))
                or not isinstance(row['summary'], str) or not row['summary'].strip()):
            raise ValueError('发行项无法核验')
        number(row['minimumWorkflow'])
        if kind=='desktop' and (type(row['stateVersion']) is not int or type(row['planningVersion']) is not int):
            raise ValueError('软件兼容条件不完整')
        result.append(row)
    return result


def identify(rows, key, digest):
    sources = [r for r in rows if r['id'] == key]
    if not sources:
        raise ValueError('缺少可信发行来源')
    matches = {r['version'] for r in sources if r['fingerprint'] == digest}
    if len(matches) != 1:
        raise ValueError('本地内容有修改或版本无法唯一识别')
    return matches.pop(), max(sources, key=lambda r: number(r['version']))


def build(root, output, tag, workflow_version, notes):
    number(workflow_version)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    def add(key, version, digest, package):
        note = notes[key]
        rows.append(dict(id=key, version=version, fingerprint=digest, summary=note['summary'],
                         minimumWorkflow=note.get('minimumWorkflow', '0.0'),
                         scope=SCOPES['skill' if key.startswith('skill-') else key],
                         url=SOURCE + tag + '/' + key + '.zip', sha256=C.sha256_file(package)))

    import desk_update
    package = output / 'desktop.zip'
    report = desk_update.preview(package, [])
    with ZipFile(package) as archive:
        add('desktop', report['candidate'], hashlib.sha256(archive.read('program.sha256')).hexdigest(), package)

        info=json.loads(archive.read('release.json'))
        rows[-1].update(stateVersion=info['state_version'],planningVersion=info.get('planning_version',0))

    def pack(key, base, members, version):
        for name in members:
            meta = skill_store.metadata(base / name, base)
            if meta['name'] != name:
                raise ValueError('技能身份不匹配')
        package = output / (key + '.zip')
        digest = fingerprint(base, members)
        with ZipFile(package, 'w', ZIP_DEFLATED) as archive:
            for relative, path in files(base, members):
                archive.write(path, relative)
        if digest != fingerprint(base, members):
            raise ValueError('打包期间源文件发生变化')
        add(key, version, digest, package)

    pack('workflow', root, TRIO, workflow_version)
    base = root / 'sub_skill'
    for folder in sorted(base.iterdir()):
        if folder.is_dir() and not folder.name.startswith('.'):
            meta = skill_store.metadata(folder, base)
            number(meta['version'])
            pack('skill-' + folder.name, base, (folder.name,), meta['version'])
    data = dict(schema=1, components=rows)
    if catalog(data, tag) != rows:
        raise ValueError('不发布预发行项')
    C.atomic_write_text(output / 'components.json', C.json_text(data))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='将便携包复制为输出目录下的 desktop.zip 后生成分项发行包')
    parser.add_argument('output', type=Path)
    parser.add_argument('tag')
    parser.add_argument('workflow_version')
    parser.add_argument('notes', type=Path)
    args = parser.parse_args()
    build(Path(__file__).resolve().parents[2], args.output, args.tag, args.workflow_version,
          json.loads(args.notes.read_text(encoding='utf-8-sig')))
